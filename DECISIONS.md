# Decisions

I built one thing: a booking register that refuses an impossible schedule and keeps the old booking after every change.
It does not message tutors, so **a tutor can still drive in for a cancelled lesson**. That comes next.

Details are in [DECISIONS_APPENDIX.md](DECISIONS_APPENDIX.md).

## 1. Read the situation

**What hurts**

- **A student booked in two places.** The owner's "never again". It is in the export too.
- **Cancellations reach tutors too late.** They drive in for nothing.
- **The sheet forgets.** An edit replaces what the tutor was already told.
- **Only Mai knows the rules,** and she leaves in eight weeks.

**Less obvious**

- For a 09:00 lesson, free cancellation ends at 05:00. Mai opens the sheet at 07:00.
- The limit did not break because the week was full. Ngoc Anh had seven bookings on Friday and one on Saturday.

**Questions for the owner**

| Question | What the answer changes |
|---|---|
| Are exam pairs allowed? | If no, I remove them |
| Is a pair one or two of a tutor's 6 bookings? | I count two. If one, partners take no place |
| Cancelled in time, but nobody told the tutor: who pays for the trip? | If the centre, I record when each tutor was told |
| Is a late move charged like a late cancellation? | If yes, I mark late moves too |

**Where the brief argues with itself**

| It says | But also | I read it as |
|---|---|---|
| Lessons are one-to-one | Mai pairs students | One lesson, two students, only on purpose |
| Never two places at once | Mai doubles up | One *student* in two places is the error |
| Final at 16:00 | Changes still happen | Allowed, but marked |

**Assumptions:** today is **Thursday 5 March 2026, 17:00**. Lessons run 09:00 to 21:30. The same name is the same student.
A sick tutor costs the family nothing.

**Conclusion.** The daily pain is late news. Its cause is a sheet that forgets, so I start there.

## 2. Choose what to build

| | Feature | Helps | When | Estimate |
|---|---|---|---|---|
| **1** | **Register that refuses clashes and keeps history** | Owner, Mai | **Now** | **Built** |
| 2 | One current message per tutor | Tutors | Next week | 2 days |
| 3 | Suggest free slots | Mai, families | Next week | 1 day |
| 4 | Logins | Mai's cover | Next week | 1 day |
| 5 | Six rooms on one screen | Owner | Next week | Half a day |
| 6 | Late charges and tutor pay | Owner, tutors | After the owner answers | 2 days |

**Why not messages first?** They would ease more pain sooner. But:

- A message is only as right as the schedule behind it.
- A change can only be announced if the old booking still exists.
- Mai can message by hand. Nobody can check by hand once she leaves.

**What I leave broken:** tutors are not told about changes, and the owner still scrolls on a busy day.

**Conclusion.** Register now, messages next. Tutors pay for that order.

## 3. Design and build

**Data model.** `bookings` has one row per student per lesson. In a pair, the second row points at the first.

**A booking changed after the tutor was told.** The old row is closed, never edited. A move adds a new row pointing back
to it. Anything after 16:00 the day before is marked.

| Rule | Where | Why |
|---|---|---|
| No clashes; 6 bookings a day | Database | Must hold when two people click at once |
| Closed on Mondays; 60 or 90 minutes; no overwriting | Database | Must hold even for typed SQL |
| Opening hours; not in the past | Code | My assumption, and it needs a clock |
| 4-hour charge; 16:00 cut-off | Code | They mark a booking, never block one |

**API shape.** `POST /bookings`, then `/partner`, `/move`, `/cancel` or `/no-show` on a booking. `GET /days/{date}` shows a
day. A refusal is a `409` naming the rule and the booking in the way.

**Rejected: `PATCH /bookings/{id}`.** It is the spreadsheet again: the old time disappears.

**Conclusion.** The database refuses the clash, whoever writes it. A change adds to the record.

## 4. Reflect

**With another week:** features 2 to 5, in that order. Done when no tutor drives in for a cancelled lesson.

**What I know is weak**

- "The tutor was told" is assumed from 16:00. Nothing records a message.
- A lesson can move from a Maths tutor to a Physics tutor with no warning.
- Moving a pair takes three steps.
- A held export row cannot be settled in the tool.

**Where the AI assistant helped.** Claude Code wrote most of the code, the tests and the first draft of these notes. I set
up the skills, folders and Git repository, then ran several sessions:

```mermaid
flowchart TD
    V["Me<br/>set up, choose, approve"] <--> M["Main session<br/>builds, coordinates, merges"]
    M <--> R["Requirements<br/>reads the brief alone"]
    M <--> D["Data<br/>checks every row alone"]
    M <--> C["Code and UI<br/>tries to break it, builds the screen"]
    M --> T["Tests and a fresh clone"]
    T -->|"fix and repeat"| M
```

One session found that a family could avoid the charge by backdating its notice. That is now fixed and tested.

**A suggestion I threw away:** a separate `sessions` table for each lesson. Forget to release it once, and an empty room
stays blocked. With one table, cancelling the booking *is* freeing the slot.

**Conclusion.** The schedule can now be trusted, but it does not reach anyone by itself yet.
