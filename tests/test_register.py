from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import psycopg
import pytest

from app import db, register
from app.register import Refused
from tests.conftest import TEST_URL


def at(hour, minute=0, day=6):
    return datetime(2026, 3, day, hour, minute)


def book(conn, student="S1", tutor="T1", room="R1", when=None, minutes=60):
    return register.book(conn, student_id=student, tutor_id=tutor, room_id=room,
                         starts_at=when or at(10), minutes=minutes)


def refusal(action, *args, **kwargs) -> Refused:
    with pytest.raises(Refused) as caught:
        action(*args, **kwargs)
    return caught.value


@pytest.mark.parametrize("second, rule", [
    (dict(tutor="T2", room="R2"), "student_clash"),
    (dict(student="S2", room="R2"), "tutor_clash"),
    (dict(student="S2", tutor="T2"), "room_clash"),
])
def test_nobody_is_in_two_places(conn, second, rule):
    first = book(conn, minutes=90)
    no = refusal(book, conn, when=at(11), **second)
    assert no.rule == rule
    assert [c["id"] for c in no.clashes_with] == [first["id"]]


def test_back_to_back_lessons_are_fine(conn):
    book(conn)
    book(conn, when=at(11))


def test_seventh_booking_is_refused_until_one_is_cancelled(conn):
    first = [book(conn, when=at(9 + h)) for h in range(6)][0]
    assert refusal(book, conn, when=at(18)).rule == "tutor_day_full"
    register.cancel(conn, first["id"], by="family")
    book(conn, when=at(18))


@pytest.mark.parametrize("when, minutes, rule", [
    (at(10, day=9), 60, "closed_on_monday"),
    (at(8, 30), 60, "outside_hours"),
    (at(20, 30), 90, "outside_hours"),
    (at(10, day=4), 60, "in_the_past"),
    (at(10), 45, "lesson_length"),
])
def test_other_refusals(conn, when, minutes, rule):
    assert refusal(book, conn, when=when, minutes=minutes).rule == rule


def test_a_pair_is_deliberate_and_stops_at_two(conn):
    lead = book(conn)
    assert refusal(book, conn, student="S2").rule == "tutor_clash"
    partner = register.add_partner(conn, lead["id"], student_id="S2")
    assert refusal(register.add_partner, conn, lead["id"], student_id="S3").rule == "pair_full"
    assert refusal(register.add_partner, conn, partner["id"], student_id="S3").rule == "pair_full"


def test_partner_keeps_the_slot_when_the_first_student_cancels(conn):
    lead = book(conn)
    register.add_partner(conn, lead["id"], student_id="S2")
    register.cancel(conn, lead["id"], by="family")
    assert refusal(book, conn, student="S3", room="R2").rule == "tutor_clash"
    assert refusal(book, conn, student="S3", tutor="T2").rule == "room_clash"


def test_move_keeps_the_old_booking_and_links_the_new_one(conn):
    old = book(conn)
    new = register.move(conn, old["id"], by="family", starts_at=at(10, 30))
    before, after = register.day(conn, date(2026, 3, 6))["bookings"]
    assert (before["status"], before["starts_at"], before["moved_to"]) == ("moved", at(10), new["id"])
    assert (after["status"], after["starts_at"], after["moved_from"]) == ("booked", at(10, 30), old["id"])


def test_refused_move_changes_nothing(conn):
    old = book(conn)
    book(conn, student="S2", when=at(14))
    assert refusal(register.move, conn, old["id"], by="family", starts_at=at(14)).rule == "tutor_clash"
    assert conn.execute("SELECT status FROM bookings WHERE id = %s", [old["id"]]).fetchone()["status"] == "booked"


def test_only_changes_after_1600_the_day_before_are_marked(conn, monkeypatch):
    monkeypatch.setenv("BRIGHTPATH_NOW", "2026-03-05T15:59")
    told = book(conn)
    monkeypatch.setenv("BRIGHTPATH_NOW", "2026-03-05T16:00")
    late = book(conn, student="S2", when=at(12))
    marks = {b["id"]: b["changed_after_final"] for b in register.day(conn, date(2026, 3, 6))["bookings"]}
    assert marks == {told["id"]: False, late["id"]: True}
    register.cancel(conn, told["id"], by="family")
    cancelled = register.day(conn, date(2026, 3, 6))["bookings"][0]
    assert (cancelled["status"], cancelled["changed_after_final"]) == ("cancelled", True)


@pytest.mark.parametrize("by, notice, charged", [
    ("family", at(6), False),       # exactly 4 hours
    ("family", at(6, 1), True),
    ("centre", at(9), False),
])
def test_late_cancellation_uses_when_the_family_wrote(conn, monkeypatch, by, notice, charged):
    booking = book(conn)
    monkeypatch.setenv("BRIGHTPATH_NOW", "2026-03-06T10:30")  # Mai types it in afterwards
    row = register.cancel(conn, booking["id"], by=by, notice_at=notice)
    assert register.is_late_cancellation(row) is charged


def test_notice_cannot_come_before_the_booking(conn):
    """Otherwise a same-day booking could be cancelled for free by backdating the notice."""
    booking = book(conn, when=at(19, day=5))
    no = refusal(register.cancel, conn, booking["id"], by="family", notice_at=at(15, day=5))
    assert no.rule == "notice_before_booking"


def test_a_move_must_change_something(conn):
    booking = book(conn)
    assert refusal(register.move, conn, booking["id"], by="family").rule == "nothing_to_move"
    assert refusal(register.move, conn, booking["id"], by="family", room_id="").rule == "unknown_room"


def test_a_no_show_still_holds_the_slot(conn):
    booking = book(conn)
    conn.execute("UPDATE bookings SET status = 'no_show' WHERE id = %s", [booking["id"]])
    assert refusal(book, conn, student="S2").rule == "tutor_clash"
    assert refusal(register.cancel, conn, booking["id"], by="family").rule == "not_open"


@pytest.mark.parametrize("sql", [
    "UPDATE bookings SET starts_at = starts_at + interval '1 day'",
    "UPDATE bookings SET tutor_id = 'T2'",
    "DELETE FROM bookings",
])
def test_history_cannot_be_rewritten_even_in_sql(conn, sql):
    book(conn)
    with pytest.raises(psycopg.errors.IntegrityError):
        conn.execute(sql)


def test_a_cancelled_booking_cannot_be_reopened(conn):
    register.cancel(conn, book(conn)["id"], by="family")
    with pytest.raises(psycopg.errors.IntegrityError):
        conn.execute("""UPDATE bookings SET status = 'booked', closed_at = NULL,
                               notice_at = NULL, closed_by = NULL""")


def test_cancellation_details_cannot_be_rewritten(conn):
    """notice_at decides whether the family pays."""
    register.cancel(conn, book(conn)["id"], by="family")
    with pytest.raises(psycopg.errors.IntegrityError):
        conn.execute("UPDATE bookings SET notice_at = notice_at - interval '1 day'")


def test_database_refuses_to_strand_a_partner(conn):
    lead = book(conn)
    register.add_partner(conn, lead["id"], student_id="S2")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        conn.execute("""UPDATE bookings SET status = 'cancelled', closed_at = now(), notice_at = now(),
                               closed_by = 'family' WHERE id = %s""", [lead["id"]])


def in_parallel(jobs):
    def run(job):
        with db.connect(TEST_URL) as c:
            try:
                job(c)
                return "saved"
            except Refused as no:
                return no.rule
    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(run, jobs))


def test_six_people_booking_one_student_at_once(conn):
    conn.execute("INSERT INTO tutors SELECT 'X' || n, 'x', 'x', '-' FROM generate_series(1, 6) n")
    results = in_parallel([lambda c, n=n: book(c, tutor=f"X{n}", room=f"R{n}") for n in range(1, 7)])
    assert results.count("saved") == 1
    assert set(results) <= {"saved", "student_clash", "busy"}


def test_racing_for_the_last_place_in_a_tutors_day(conn):
    for h in range(5):
        book(conn, when=at(9 + h))
    results = in_parallel([lambda c, h=h: book(c, student=f"S{h}", when=at(12 + h)) for h in range(2, 8)])
    assert sorted(results) == ["saved"] + ["tutor_day_full"] * 5


def test_sql_cannot_mark_move_without_replacement(conn):
    first = book(conn)
    with pytest.raises(psycopg.IntegrityError) as caught:
        conn.execute("""UPDATE bookings SET status='moved', closed_at=%s, notice_at=%s, closed_by='family'
                         WHERE id=%s""", [at(9), at(9), first["id"]])
    assert caught.value.diag.constraint_name == "move_link"
    assert conn.execute("SELECT status FROM bookings WHERE id=%s", [first["id"]]).fetchone()["status"] == "booked"


def test_pair_handover_after_cutoff_retains_history(conn, monkeypatch):
    monkeypatch.setenv("BRIGHTPATH_NOW", "2026-03-05T15:59")
    lead = book(conn)
    partner = register.add_partner(conn, lead["id"], student_id="S2")
    monkeypatch.setenv("BRIGHTPATH_NOW", "2026-03-05T16:00")
    register.cancel(conn, lead["id"], by="family")
    rows = {row["id"]: row for row in register.day(conn, date(2026, 3, 6))["bookings"]}
    promoted = rows[partner["id"]]
    assert promoted["pair_of"] is None
    assert promoted["former_pair_of"] == lead["id"]
    assert promoted["changed_after_final"] and rows[lead["id"]]["changed_after_final"]
