import pytest
from fastapi.testclient import TestClient

from app import seed
from app.main import app, connection

LESSON = {"student_id": "S1", "tutor_id": "T1", "room_id": "R1",
          "starts_at": "2026-03-06T10:00", "minutes": 60}


@pytest.fixture
def api(conn):
    app.dependency_overrides[connection] = lambda: conn
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_book_move_cancel_and_read_the_day(api):
    first = api.post("/bookings", json=LESSON)
    assert first.status_code == 201
    moved = api.post(f"/bookings/{first.json()['id']}/move",
                     json={"by": "family", "starts_at": "2026-03-06T14:00"})
    assert moved.status_code == 201
    gone = api.post(f"/bookings/{moved.json()['id']}/cancel", json={"by": "family"})
    assert gone.status_code == 200 and gone.json()["charged_as_late"] is False
    assert [b["status"] for b in api.get("/days/2026-03-06").json()["bookings"]] == ["moved", "cancelled"]


def test_a_clash_says_which_rule_and_which_booking(api):
    first = api.post("/bookings", json=LESSON).json()
    no = api.post("/bookings", json=LESSON | {"tutor_id": "T2", "room_id": "R2"})
    assert no.status_code == 409
    assert no.json()["rule"] == "student_clash"
    assert no.json()["clashes_with"][0]["id"] == first["id"]


def test_bad_requests(api):
    assert api.post("/bookings/999/cancel", json={"by": "family"}).status_code == 404
    assert api.post("/bookings", json=LESSON | {"starts_at": "2026-03-06T10:00+07:00"}).status_code == 422
    assert api.post("/bookings", json=LESSON | {"force": True}).status_code == 422
    assert api.post("/bookings", json=LESSON | {"minutes": 10**13}).status_code == 422


def test_front_desk_and_catalog(api):
    page = api.get("/")
    assert page.status_code == 200
    assert "<title>Lesson Schedule | Bright Path</title>" in page.text
    for asset in ("styles.css", "schedule.js"):
        assert api.get(f"/assets/{asset}").status_code == 200
    catalog = api.get("/catalog").json()
    assert catalog["now"] == "2026-03-05T17:00:00"
    assert {row["id"] for row in catalog["tutors"]} == {"T1", "T2"}
    assert len(catalog["rooms"]) == 6
    assert len(catalog["students"]) == 9


def test_invalid_text_and_calendar_edges_do_not_return_500(api):
    assert api.post("/bookings", json=LESSON | {"note": "\x00"}).status_code == 422
    assert api.post("/bookings", json=LESSON | {"starts_at": "9999-12-31T23:30"}).json()["rule"] == "outside_hours"
    assert api.get("/days/0001-01-01").json()["rule"] == "day_out_of_range"


def test_a_held_row_is_shown_on_its_own_day_with_the_reason(api, conn):
    seed.load(conn)
    held = api.get("/days/2026-03-04").json()["held_from_import"]
    assert [(h["source_id"], h["rule"]) for h in held] == [("L008", "student_clash")]
    assert held[0]["message"] == "This student already has a lesson at that time."
    assert held[0]["row"]["note"] == "added by phone; family confirmed"
    assert api.get("/days/2026-03-05").json()["held_from_import"] == []


def test_mark_no_show_keeps_slot(api, monkeypatch):
    lesson = api.post("/bookings", json=LESSON).json()
    path = f"/bookings/{lesson['id']}/no-show"
    assert api.post(path).json()["rule"] == "lesson_not_started"
    monkeypatch.setenv("BRIGHTPATH_NOW", "2026-03-06T10:00")
    assert api.post(path).json()["status"] == "no_show"
    assert api.post("/bookings", json=LESSON | {"student_id": "S2"}).json()["rule"] == "tutor_clash"
    row = api.get("/days/2026-03-06").json()["bookings"][0]
    assert row["no_show_at"] == "2026-03-06T10:00:00"
    assert row["changed_after_final"]


def test_an_unreachable_database_is_a_503(monkeypatch):
    monkeypatch.setattr("app.db.DATABASE_URL", "postgresql://postgres@127.0.0.1:1/none")
    response = TestClient(app).get("/catalog")
    assert response.status_code == 503
    assert response.json()["detail"] == "The schedule database is temporarily unavailable."
