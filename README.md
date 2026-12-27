# Bright Path booking register

An internal scheduling register with an English front-desk interface and a FastAPI API. It
refuses double-bookings for students, tutors and rooms, and keeps previous bookings when lessons
move or are cancelled.

Why this and not something else is in [DECISIONS.md](DECISIONS.md).

## Run it

You need Python 3.11 or newer and Postgres 16.

```bash
docker compose up -d --wait            # Postgres on port 54329
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python -m app.seed                     # rebuild the database from data/
python -m pytest                       # run the tests
uvicorn app.main:app                   # open http://127.0.0.1:8000/
```

No Docker? Point both variables at your own Postgres. **The seed and the tests erase these
databases**, so use empty ones:

```bash
createdb brightpath && createdb brightpath_test
export DATABASE_URL=postgresql://localhost/brightpath
export TEST_DATABASE_URL=postgresql://localhost/brightpath_test
```

**Today is pinned to Thursday 5 March 2026, 17:00**, one hour after Friday's schedule became final.
Set `BRIGHTPATH_NOW=2026-03-06T08:00` to change it. Use `/docs` for the interactive API.

### Use the front desk

- Open today's schedule, switch dates, and filter by tutor, student or status. Rows changed at or
  after the 16:00 cutoff are labelled, including cancellations and previous slots.
- Book a lesson, or open **Details** to add a partner, move, cancel or record a no-show. For changes,
  enter when notice was received if it arrived earlier. Cancellation shows whether a charge applies.
- Export rows that broke a rule are listed under their own day with the reason. They are read-only.
- The app does not send messages or collect payment. There is no login, so do not put real family
  data on a public server.

### Hosted demo

https://tutoring-scheduling-vinh-luu.vercel.app runs on Vercel with its own free Neon Postgres. It
holds only the synthetic data from the brief. There is no login, so anyone with the link can change
it. Every push to `main` deploys a new version, and an older one can be promoted in the Vercel
dashboard. All versions share one database.

To set up another copy, connect an **empty** Postgres to the Vercel project as `DATABASE_URL`, then
load it once from your machine:

```bash
DATABASE_URL="<direct connection string>" python -m app.seed   # erases that database first
```

## What I saw

Loading the export:

```
Loaded 30 bookings. Held 4 rows that break a rule:
  L008  2026-03-04 09:00  Le Minh Chau   T2 R2  This student already has a lesson at that time.
  L027  2026-03-06 20:30  Bui An Nhien   T1 R1  This tutor already has 6 bookings that day.
  L032  2026-03-09 10:00  Vu Ha My       T3 R3  The centre is closed on Mondays.
  L034  2026-03-10 09:00  Tran Bao Long  T1 R2  This tutor is already teaching at that time.
```

The exam pair (L009 and L010) loads, because it was marked as a pair.

Booking Le Minh Chau into a second place on Friday:

```bash
curl -X POST localhost:8000/bookings -H 'content-type: application/json' -d '{"student_id":"S1",
  "tutor_id":"T3", "room_id":"R4", "starts_at":"2026-03-06T09:30", "minutes":60}'
```
```
409 {"rule":"student_clash","message":"This student already has a lesson at that time.",
     "clashes_with":[{"id":19,"source_id":"L019","student":"Le Minh Chau","tutor_id":"T2", ...}]}
```

Moving Nguyen Thi Ha's Friday lesson (booking 23) after the tutor was told:

```bash
curl -X POST localhost:8000/bookings/23/move -H 'content-type: application/json' -d '{"by":"family",
  "starts_at":"2026-03-06T16:00", "reason":"school ran late"}'
curl localhost:8000/days/2026-03-06
```

The day now shows both: booking 23 at 14:30 as `moved`, and booking 36 at 16:00 as `booked`. Both
have `changed_after_final: true`.

Student ids follow the order of first appearance in the export: S1 Le Minh Chau, S2 Tran Bao Long,
S3 Nguyen Thi Ha, S4 Do Van Kien, S5 Vu Ha My, S6 Bui An Nhien.

Running the tests: `62 passed`, against real Postgres. They include six people booking one student at
once, and random weeks checked against a second copy of the rules.

## Where things are

| File | Holds |
|---|---|
| `app/schema.sql` | The tables, and the rules that can never be broken |
| `app/static/` | English front-desk interface |
| `app/register.py` | Every write, and the rules that need a clock |
| `app/main.py` | The HTTP layer |
| `app/seed.py` | Loading the export |
| `tests/` | Runs against real Postgres, including people booking at the same moment |
