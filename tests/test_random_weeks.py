"""Random weeks, checked against the rules written a second time in plain Python.

The other tests cover cases somebody thought of. These cover combinations nobody did.
A failure names its seed, so it can be repeated exactly.
"""
import random
from datetime import datetime, timedelta

import pytest

from app import register, seed

STARTS = [datetime(2026, 3, 6, 9) + timedelta(minutes=30 * n) for n in range(24)]  # 09:00 to 20:30


def random_slot(rng) -> dict:
    # Mostly one day, so days fill up. Now and then the closed Monday.
    day = rng.choices([0, 1, 3], [6, 2, 1])[0]
    return dict(tutor_id=rng.choice(["T1", "T2"]), room_id=rng.choice(["R1", "R2", "R3"]),
                starts_at=rng.choice(STARTS) + timedelta(days=day), minutes=rng.choice([60, 60, 90]))


def broken_rules(live, student_id, slot, lead=None) -> set[str]:
    """Every rule this booking would break. `lead` is the lesson it joins as a partner."""
    start, end = slot["starts_at"], slot["starts_at"] + timedelta(minutes=slot["minutes"])
    overlapping = [b for b in live if b["starts_at"] < end
                   and start < b["starts_at"] + timedelta(minutes=b["minutes"])]
    others = [b for b in overlapping if b is not lead]
    same_day = [b for b in live if b["tutor_id"] == slot["tutor_id"]
                and b["starts_at"].date() == start.date()]
    checks = {
        "closed_on_monday": start.weekday() == 0,
        "outside_hours": end > start.replace(hour=21, minute=30),
        "student_clash": any(b["student_id"] == student_id for b in overlapping),
        "tutor_clash": lead is None and any(b["tutor_id"] == slot["tutor_id"] for b in others),
        "room_clash": lead is None and any(b["room_id"] == slot["room_id"] for b in others),
        "tutor_day_full": len(same_day) >= 6,
        "pair_full": lead is not None and any(
            b is lead and b["lead"] or b["lead"] == lead["id"] for b in live),
    }
    return {rule for rule, broken in checks.items() if broken}


def attempt(expected: set[str], action) -> dict | None:
    """The register must refuse exactly when a rule is broken, and name one that is."""
    try:
        saved = action()
    except register.Refused as no:
        assert no.rule in expected, f"refused for {no.rule}, expected {expected or 'no refusal'}"
        return None
    assert not expected, f"saved, but it breaks {expected}"
    return saved


def forget(live, booking) -> None:
    live.remove(booking)
    for b in live:
        if b["lead"] == booking["id"]:
            b["lead"] = None


@pytest.mark.parametrize("number", range(10))
def test_random_changes_follow_the_rules(conn, number):
    rng, live = random.Random(number), []
    for _ in range(120):
        action = rng.choices(["book", "partner", "move", "cancel"], [6, 2, 2, 1])[0]
        student, slot = f"S{rng.randint(1, 9)}", random_slot(rng)
        target = rng.choice(live) if live else None
        if action == "book" or target is None:
            saved = attempt(broken_rules(live, student, slot),
                            lambda: register.book(conn, student_id=student, **slot))
            lead = None
        elif action == "partner":
            slot, lead = {k: target[k] for k in slot}, target["id"]
            saved = attempt(broken_rules(live, student, slot, lead=target),
                            lambda: register.add_partner(conn, target["id"], student_id=student))
        elif action == "move":
            student, lead = target["student_id"], None
            rest = [b for b in live if b is not target]
            expected = broken_rules(rest, student, slot)
            if all(target[k] == slot[k] for k in slot):
                expected = {"nothing_to_move", "outside_hours"}
            saved = attempt(expected, lambda: register.move(conn, target["id"], by="family", **slot))
            if saved:
                forget(live, target)
        else:
            register.cancel(conn, target["id"], by="family")
            forget(live, target)
            continue
        if saved:
            live.append(dict(id=saved["id"], student_id=student, lead=lead, **slot))

    in_database = conn.execute("""SELECT id, student_id, pair_of AS lead, tutor_id, room_id, starts_at, minutes
                                    FROM bookings WHERE status = 'booked' ORDER BY id""").fetchall()
    assert in_database == sorted(live, key=lambda b: b["id"])


@pytest.mark.parametrize("number", range(10))
def test_random_exports_hold_only_rows_that_break_a_rule(conn, monkeypatch, number):
    rng, rows, live, expected = random.Random(number), [], [], {}
    for n in range(1, 61):
        slot = random_slot(rng)
        status = rng.choices(["booked", "no_show", "cancelled"], [8, 1, 1])[0]
        note, student = "", f"Student {rng.randint(1, 9)}"
        if rows and rng.random() < 0.25:   # copy an earlier slot, usually as an exam pair
            slot, note = rng.choice(rows)[0], rng.choice(["exam pair - half price"] * 3 + [""])
            if note:
                status = "booked"
        rows.append((slot, {
            "lesson_id": f"X{n:03}", "date": f"{slot['starts_at']:%Y-%m-%d}",
            "start_time": f"{slot['starts_at']:%H:%M}", "duration_min": str(slot["minutes"]),
            "student": student, "tutor_id": slot["tutor_id"], "room": slot["room_id"], "status": status,
            "cancelled_at": "2026-03-05T12:00:00+07:00" if status == "cancelled" else "", "note": note}))

    for slot, row in rows:
        paired = row["note"].startswith("exam pair")
        lead = next((b for b in live if paired and b["paired"] and not b["lead"]
                     and all(b[k] == slot[k] for k in slot)), None)
        # A cancelled row holds no slot, so only the calendar can refuse it.
        broken = broken_rules([] if row["status"] == "cancelled" else live, row["student"], slot, lead)
        if broken:
            expected[row["lesson_id"]] = broken
        elif row["status"] != "cancelled":
            live.append(dict(id=row["lesson_id"], student_id=row["student"], paired=paired,
                             lead=lead and lead["id"], **slot))

    tutors = [{"tutor_id": t, "tutor_name": t, "subject": "-", "phone": "-"} for t in ("T1", "T2")]
    monkeypatch.setattr(seed, "read", lambda name: tutors if name == "tutors.csv" else [r for _, r in rows])
    seed.load(conn)

    held = {h["source_id"]: h["rule"] for h in conn.execute("SELECT * FROM held_rows")}
    assert held.keys() == expected.keys()
    assert all(rule in expected[source_id] for source_id, rule in held.items())
    assert conn.execute("SELECT count(*) AS n FROM bookings").fetchone()["n"] == len(rows) - len(held)
