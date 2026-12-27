import pytest

from app import seed
from app.register import Refused


def test_the_export_loads_and_only_real_mistakes_are_held(conn):
    seed.load(conn)
    held = {h["source_id"]: h["rule"] for h in conn.execute("SELECT * FROM held_rows")}
    assert held == {"L008": "student_clash", "L027": "tutor_day_full",
                    "L032": "closed_on_monday", "L034": "tutor_clash"}
    # Nothing is lost: every row is either a booking or held.
    assert conn.execute("SELECT count(*) AS n FROM bookings").fetchone()["n"] == 34 - 4


def test_the_exam_pair_is_one_lesson_with_two_students(conn):
    seed.load(conn)
    rows = {r["source_id"]: r for r in conn.execute(
        "SELECT * FROM bookings WHERE source_id IN ('L009', 'L010')")}
    assert rows["L009"]["pair_of"] is None
    assert rows["L010"]["pair_of"] == rows["L009"]["id"]


def test_the_import_checks_opening_hours_too(conn):
    seed.load(conn)
    early = seed.read("lessons_export.csv")[0] | {"lesson_id": "X1", "start_time": "08:00"}
    with pytest.raises(Refused) as caught:
        seed.load_row(conn, early, "S1")
    assert caught.value.rule == "outside_hours"
