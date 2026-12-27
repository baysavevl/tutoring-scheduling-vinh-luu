"""Rebuild the database from the centre's export: python -m app.seed

Every row goes through the same rules as a new booking. A row the rules refuse is
kept in held_rows, never dropped and never quietly corrected.
"""
import csv
from datetime import datetime
from pathlib import Path

from psycopg.types.json import Jsonb

from app import db, register

DATA = Path(__file__).parent.parent / "data"


def load(conn) -> None:
    lessons = read("lessons_export.csv")
    with conn.transaction():
        db.recreate(conn)
        for t in read("tutors.csv"):
            conn.execute("INSERT INTO tutors VALUES (%s, %s, %s, %s)",
                         [t["tutor_id"], t["tutor_name"], t["subject"], t["phone"]])
        students = {}
        for row in lessons:
            if row["student"] not in students:
                students[row["student"]] = f"S{len(students) + 1}"
                conn.execute("INSERT INTO students VALUES (%s, %s)",
                             [students[row["student"]], row["student"]])

        # Cancelled rows first: they hold no slot, so they must not block a live one.
        for row in sorted(lessons, key=lambda r: r["status"] != "cancelled"):
            try:
                with conn.transaction():
                    load_row(conn, row, students[row["student"]])
            except register.Refused as no:
                conn.execute("INSERT INTO held_rows (source_id, day, rule, message, row) "
                             "VALUES (%s, %s, %s, %s, %s)",
                             [row["lesson_id"], row["date"], no.rule, no.message, Jsonb(row)])


def load_row(conn, row: dict, student_id: str) -> None:
    starts_at = datetime.fromisoformat(f"{row['date']}T{row['start_time']}")
    register.check_opening_hours(starts_at, int(row["duration_min"]))
    cancelled = row["status"] == "cancelled"
    booking = register.insert(
        conn, student_id=student_id, tutor_id=row["tutor_id"], room_id=row["room"],
        starts_at=starts_at, minutes=int(row["duration_min"]), note=row["note"],
        created_at=None, source_id=row["lesson_id"],
        status="booked" if cancelled else row["status"],
        pair_of=find_pair_lead(conn, row, starts_at))
    if cancelled:
        # The export has one time for a cancellation, so it stands for both.
        # +07:00 is dropped because the register keeps Da Nang wall-clock time.
        at = datetime.fromisoformat(row["cancelled_at"]).replace(tzinfo=None)
        conn.execute("""UPDATE bookings SET status = 'cancelled', closed_at = %s, notice_at = %s,
                               closed_by = %s, close_reason = %s WHERE id = %s""",
                     [at, at, "centre" if row["note"] == "tutor sick" else "family",
                      row["note"], booking["id"]])


def find_pair_lead(conn, row: dict, starts_at: datetime) -> int | None:
    """Only rows Mai marked as an exam pair may share a slot."""
    if not row["note"].startswith("exam pair"):
        return None
    lead = conn.execute(
        """SELECT id FROM bookings WHERE tutor_id = %s AND room_id = %s AND starts_at = %s
              AND minutes = %s AND is_live_lead AND note LIKE 'exam pair%%'""",
        [row["tutor_id"], row["room"], starts_at, int(row["duration_min"])]).fetchone()
    return lead["id"] if lead else None


def read(name: str) -> list[dict]:
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main() -> None:
    with db.connect() as conn:
        load(conn)
        loaded = conn.execute("SELECT count(*) AS n FROM bookings").fetchone()["n"]
        held = conn.execute("SELECT * FROM held_rows ORDER BY source_id").fetchall()
    print(f"Loaded {loaded} bookings. Held {len(held)} rows that break a rule:")
    for h in held:
        r = h["row"]
        print(f"  {h['source_id']}  {r['date']} {r['start_time']}  {r['student']:<14} "
              f"{r['tutor_id']} {r['room']}  {h['message']}")


if __name__ == "__main__":
    main()
