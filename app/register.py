"""The only code that writes bookings.

The database refuses impossible schedules. This module does the steps in the right
order, applies the few rules that need a clock or are still vague, and turns a
refusal into a sentence Mai can act on.
"""
from datetime import date, datetime, time, timedelta

import psycopg

from app.db import now

FIRST_START = time(9, 0)    # "mid-morning to mid-evening", read from the export
LAST_END = time(21, 30)
FREE_CANCELLATION = timedelta(hours=4)
CUT_OFF = time(16, 0)       # the day before

MESSAGES = {
    "student_clash": "This student already has a lesson at that time.",
    "tutor_clash": "This tutor is already teaching at that time.",
    "room_clash": "This room is already in use at that time.",
    "tutor_day_full": "This tutor already has 6 bookings that day.",
    "closed_on_monday": "The centre is closed on Mondays.",
    "lesson_length": "A lesson is 60 or 90 minutes.",
    "pair_full": "This lesson already has two students.",
    "unknown_student": "No student has that id.",
    "unknown_tutor": "No tutor has that id.",
    "unknown_room": "No room has that id.",
}


class NotFound(Exception):
    pass


class Refused(Exception):
    """A rule said no. Nothing was saved."""

    def __init__(self, rule: str, message: str, clashes_with: list[dict] | None = None):
        super().__init__(message)
        self.rule, self.message, self.clashes_with = rule, message, clashes_with or []


def book(conn, *, student_id, tutor_id, room_id, starts_at, minutes, note="") -> dict:
    check_bookable_time(starts_at, minutes)
    return insert(conn, student_id=student_id, tutor_id=tutor_id, room_id=room_id,
                  starts_at=starts_at, minutes=minutes, note=note, created_at=now())


def add_partner(conn, booking_id: int, *, student_id, note="") -> dict:
    """Put a second student in an existing lesson, on purpose."""
    with conn.transaction():
        lead = lock_open_booking(conn, booking_id)
        if lead["pair_of"]:
            raise Refused("pair_full", MESSAGES["pair_full"])
        check_bookable_time(lead["starts_at"], lead["minutes"])
        return insert(conn, student_id=student_id, tutor_id=lead["tutor_id"],
                      room_id=lead["room_id"], starts_at=lead["starts_at"],
                      minutes=lead["minutes"], note=note, created_at=now(), pair_of=lead["id"])


def cancel(conn, booking_id: int, *, by, notice_at=None, reason="") -> dict:
    with conn.transaction():
        booking = lock_open_booking(conn, booking_id)
        return close(conn, booking, "cancelled", by, notice_at or now(), reason)


def move(conn, booking_id: int, *, by, starts_at=None, minutes=None, tutor_id=None,
         room_id=None, notice_at=None, reason="") -> dict:
    """Close the old booking and add its replacement. If the new slot is refused, neither happens."""
    with conn.transaction():
        old = lock_open_booking(conn, booking_id)
        asked = {"starts_at": starts_at, "minutes": minutes, "tutor_id": tutor_id, "room_id": room_id}
        slot = {field: old[field] if value is None else value for field, value in asked.items()}
        if all(slot[field] == old[field] for field in slot):
            raise Refused("nothing_to_move", "The lesson is already at that time, tutor and room.")
        check_bookable_time(slot["starts_at"], slot["minutes"])
        close(conn, old, "moved", by, notice_at or now(), reason)
        return insert(conn, student_id=old["student_id"], note=old["note"], created_at=now(),
                      moved_from=old["id"], **slot)


def catalog(conn) -> dict:
    return {"now": now(),
            "students": conn.execute("SELECT id, name FROM students ORDER BY name, id").fetchall(),
            "tutors": conn.execute("SELECT id, name, subject FROM tutors ORDER BY name, id").fetchall(),
            "rooms": conn.execute("SELECT id FROM rooms ORDER BY id").fetchall()}


def mark_no_show(conn, booking_id: int) -> dict:
    with conn.transaction():
        booking = lock_open_booking(conn, booking_id)
        recorded_at = now()
        if recorded_at < booking["starts_at"]:
            raise Refused("lesson_not_started", "The lesson has not started yet.")
        return conn.execute(
            "UPDATE bookings SET status = 'no_show', no_show_at = %s WHERE id = %s RETURNING *",
            [recorded_at, booking_id]).fetchone()


def day(conn, on: date) -> dict:
    """Everything known about one day, including what changed after tutors were told."""
    if on == date.min:
        raise Refused("day_out_of_range", "This day has no previous day for the schedule cut-off.")
    cut_off = datetime.combine(on - timedelta(days=1), CUT_OFF)
    rows = conn.execute(
        """SELECT b.*, s.name AS student, t.name AS tutor, r.id AS moved_to
             FROM bookings b
             JOIN students s ON s.id = b.student_id
             JOIN tutors t ON t.id = b.tutor_id
             LEFT JOIN bookings r ON r.moved_from = b.id
            WHERE b.day = %s ORDER BY b.starts_at, b.tutor_id, b.id""", [on]).fetchall()
    held = conn.execute(
        "SELECT source_id, day, rule, message, row FROM held_rows WHERE day = %s ORDER BY source_id",
        [on]).fetchall()
    return {"day": on, "final_at": cut_off,
            "bookings": [describe(r, cut_off) for r in rows], "held_from_import": held}


def describe(row: dict, cut_off: datetime) -> dict:
    keep = ("id", "source_id", "student_id", "student", "tutor_id", "tutor", "room_id", "starts_at",
            "minutes", "status", "pair_of", "former_pair_of", "pair_changed_at", "moved_from",
            "moved_to", "closed_by", "notice_at", "closed_at", "close_reason", "note", "no_show_at")
    return {k: row[k] for k in keep} | {
        "changed_after_final": any(t is not None and t >= cut_off
                                   for t in (row["created_at"], row["closed_at"],
                                             row["pair_changed_at"], row["no_show_at"])),
        "charged_as_late": is_late_cancellation(row)}


def is_late_cancellation(row: dict) -> bool:
    """Exactly 4 hours' notice is still free. The centre's own cancellations never count."""
    return (row["status"] == "cancelled" and row["closed_by"] == "family"
            and row["starts_at"] - row["notice_at"] < FREE_CANCELLATION)


# --- steps shared with the import ---

def insert(conn, *, student_id, tutor_id, room_id, starts_at, minutes, note, created_at,
           pair_of=None, moved_from=None, status="booked", source_id=None) -> dict:
    values = dict(student_id=student_id, tutor_id=tutor_id, room_id=room_id, starts_at=starts_at,
                  minutes=minutes, note=note, created_at=created_at, pair_of=pair_of,
                  moved_from=moved_from, status=status, source_id=source_id)
    try:
        with conn.transaction():
            # One writer per tutor at a time, so two requests cannot pick the same place.
            conn.execute("SELECT 1 FROM tutors WHERE id = %s FOR UPDATE", [tutor_id])
            return conn.execute(
                """INSERT INTO bookings (student_id, tutor_id, room_id, starts_at, minutes, note,
                                         created_at, pair_of, moved_from, status, source_id, day_place)
                   VALUES (%(student_id)s, %(tutor_id)s, %(room_id)s, %(starts_at)s, %(minutes)s,
                           %(note)s, %(created_at)s, %(pair_of)s, %(moved_from)s, %(status)s,
                           %(source_id)s,
                           -- lowest free place; 7 when the day is full, which the table refuses
                           (SELECT min(p) FROM generate_series(1, 7) p WHERE p NOT IN (
                               SELECT day_place FROM bookings
                                WHERE tutor_id = %(tutor_id)s AND day = %(starts_at)s::date
                                  AND status IN ('booked', 'no_show'))))
                   RETURNING *""", values).fetchone()
    except psycopg.errors.DeadlockDetected:
        raise Refused("busy", "Someone else was changing the same slot. Try again.")
    except psycopg.errors.IntegrityError as error:
        rule = error.diag.constraint_name
        if rule not in MESSAGES:
            raise
        raise Refused(rule, MESSAGES[rule],
                      find_clashes(conn, rule, student_id, tutor_id, room_id, starts_at, minutes))


def close(conn, booking, status, by, notice_at, reason) -> dict:
    recorded_at = now()
    if notice_at > recorded_at:
        raise Refused("notice_in_future", "Notice cannot be in the future.")
    if booking["created_at"] and notice_at < booking["created_at"]:
        raise Refused("notice_before_booking", "Notice cannot be earlier than the booking itself.")
    # Mai may record a night-time message after the lesson's start, so compare the notice.
    if notice_at >= booking["starts_at"]:
        raise Refused("lesson_started", "The lesson had already started. That is a no-show.")
    closed = conn.execute(
        """UPDATE bookings SET status = %s, closed_at = %s, closed_by = %s, notice_at = %s,
                  close_reason = %s WHERE id = %s RETURNING *""",
        [status, recorded_at, by, notice_at, reason, booking["id"]]).fetchone()
    # If a partner remains, they now hold the tutor and the room.
    conn.execute("""UPDATE bookings SET former_pair_of = pair_of, pair_of = NULL, pair_changed_at = %s
                     WHERE pair_of = %s AND status IN ('booked', 'no_show')""",
                 [recorded_at, booking["id"]])
    return closed


def lock_open_booking(conn, booking_id: int) -> dict:
    row = conn.execute("SELECT * FROM bookings WHERE id = %s FOR UPDATE", [booking_id]).fetchone()
    if row is None:
        raise NotFound(f"No booking {booking_id}.")
    if row["status"] != "booked":
        raise Refused("not_open", f"This booking is already {row['status'].replace('_', '-')}.")
    return row


def check_bookable_time(starts_at: datetime, minutes: int) -> None:
    if starts_at < now():
        raise Refused("in_the_past", "That time has already passed.")
    check_opening_hours(starts_at, minutes)


def check_opening_hours(starts_at: datetime, minutes: int) -> None:
    if minutes not in (60, 90):
        raise Refused("lesson_length", MESSAGES["lesson_length"])
    # Compare times within one day so even a year-9999 start cannot overflow.
    latest_start = (datetime.combine(date.min, LAST_END) - timedelta(minutes=minutes)).time()
    if not FIRST_START <= starts_at.time() <= latest_start:
        raise Refused("outside_hours", "Lessons run between 09:00 and 21:30.")


def find_clashes(conn, rule, student_id, tutor_id, room_id, starts_at, minutes) -> list[dict]:
    """The bookings in the way, so Mai knows whom to call."""
    column, value = {"student_clash": ("student_id", student_id),
                     "tutor_clash": ("tutor_id", tutor_id),
                     "room_clash": ("room_id", room_id)}.get(rule, (None, None))
    if column is None:
        return []
    return conn.execute(
        f"""SELECT b.id, b.source_id, s.name AS student, b.tutor_id, b.room_id, b.starts_at, b.minutes
              FROM bookings b JOIN students s ON s.id = b.student_id
             WHERE b.{column} = %s AND b.status IN ('booked', 'no_show')
               AND b.during && tsrange(%s, %s) ORDER BY b.id""",
        [value, starts_at, starts_at + timedelta(minutes=minutes)]).fetchall()
