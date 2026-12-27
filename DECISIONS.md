# Decisions

I built one thing: a booking register that refuses an impossible schedule, and keeps the old booking when a
lesson is moved or cancelled. It does not message tutors, so **a tutor can still drive in for a cancelled
lesson**. That is what I would build next.

## 1. Read the situation

**What hurts.** The spreadsheet accepts anything and forgets what it replaced, and only Mai knows the rules. In
eight days of data the rules were broken four times: a student in two places, a tutor in two rooms, a seventh
booking in a day, and a lesson on a Monday.

**Questions for the owner**

1. **Are exam pairs allowed?** You sell one-to-one. *If no,* I remove them.
2. **Is a pair one or two of a tutor's 6 bookings?** I count two. *If one,* partners take no place.
3. **If a family cancels in time but the tutor was never told, who pays for the trip?** *If the centre,* I must
   record when each tutor was told.
4. **Is a late move charged like a late cancellation?** *If no,* families can move first, then cancel.

**Where the brief argues with itself**

- **One-to-one, but Mai puts two students in one slot.** A pair is one lesson with two students, and must be asked for.
- **"If the system allows it, the system is broken", but Mai doubles up.** The owner means one *student* in two
  places. Mai means two students in one.
- **Final at 16:00, but changes still happen.** Final means "what the tutor was told". Later changes are marked.
- **4 hours' notice, but Mai reads night messages in the morning.** Notice counts from when the family wrote.

**Assumptions I invented**

- Today is **Thursday 5 March 2026, 17:00**, just after Friday's schedule became final.
- Lessons run from 09:00 to 21:30, the hours in the export.
- The same name means the same student.
- If the tutor is sick, the family does not pay.

**Conclusion.** What hurts every day is a change that reaches the tutor too late. Under it is a spreadsheet that
accepts anything and forgets what it replaced, so I start there.

## 2. Choose what to build

| Priority | Feature | Mostly helps | When | Estimate |
|---|---|---|---|---|
| **1** | **A register that refuses impossible schedules and keeps every change** | Owner, Mai, students | **Now** | **Built** |
| 2 | One current message per tutor, showing who has seen it | Tutors | Next week | 2 days |
| 3 | The nearest free slot when a booking is refused | Mai | Next week | Half a day |
| 4 | Logins | Whoever covers for Mai | Next week | 1 day |
| 5 | Six rooms side by side on one screen | Owner | Next week | Half a day |
| 6 | Offer a freed slot to the next family | Mai, families | After the owner answers | 1–2 days |
| 7 | Late charges and tutor pay | Owner, tutors | After the owner answers | 2 days |

**The case against me:** cancellations hurt every day, and a double-booked student was noticed twice last term.
I still chose the register because:

- **A message is only as right as the schedule behind it.** Send that week automatically and two tutors are told to
  teach the same child.
- **A change can only be announced if the old booking still exists.** Today it is typed over.
- **Mai can still send messages by hand.** Nobody can do her checking by hand once she leaves in eight weeks.

**What I leave broken.** Tutors are not told about changes, Mai still messages everyone herself, and the owner has to
scroll on a busy day.

**Conclusion.** Build the register now and messaging next. Tutors pay for that order, because the wasted trips
continue until messaging exists.

## 3. Design and build

**Data model.** `bookings` has one row per student per lesson. In an exam pair, the second student's row points at the
first. `held_rows` keeps the export rows that broke a rule.

**A booking changed after the tutor was told.** What was agreed is never edited. A cancellation closes the row. A move
closes it and adds a new row pointing back, in one transaction. Anything after 16:00 the day before is marked.

**Where each rule lives**

| Rule | Where | Why |
|---|---|---|
| No student, tutor or room in two places; 6 bookings a day; pairs match | Database | Must hold when two people click at once |
| Closed on Mondays; 60 or 90 minutes; nothing agreed is overwritten | Database | Must hold even for typed SQL |
| Opening hours; not in the past | Code | The hours are my assumption, and the past needs a clock |
| The 4-hour charge; the 16:00 cut-off | Code | They mark a booking. They never block one |

**API shape.** `POST /bookings` books. `/partner`, `/move`, `/cancel` and `/no-show` under a booking change it, and
`GET /days/{date}` shows a day. A refusal is a `409` with the rule and any booking in the way.

**Rejected: `PATCH /bookings/{id}`.** It does what the spreadsheet does today: the old time disappears.

**Conclusion.** The database refuses a clash or a seventh booking, whoever writes it. A change after 16:00 adds to
the record instead of replacing it.

## 4. Reflect

**With another week,** I would build features 2 to 5 in that order, then watch Mai use them. It is done when no tutor
drives in for a cancelled lesson.

**What I know is weak**

- "The tutor was told" is assumed from the 16:00 cut-off. Nothing records a message being sent.
- Moving a lesson to another tutor does not check the subject. Maths can become Physics with no warning.
- Moving a pair takes three steps. Forget to cancel the second student and they keep both lessons.
- A held row cannot be settled in the tool, and it does not hold its slot.

**Where the AI assistant helped.** I used Claude Code for most of the code, the tests and the first draft of these
notes. I set up the skills, folders and Git repository, then ran several sessions, each with its own task:

```mermaid
flowchart TD
    V["Me<br/>set up, choose, approve"] <--> M["Main session<br/>builds, coordinates, merges"]
    M <--> R["Requirements<br/>reads the brief alone"]
    M <--> D["Data<br/>checks every row alone"]
    M <--> C["Code and UI<br/>tries to break it, builds the screen"]
    M --> T["Tests and a fresh clone"]
    T -->|"fix and repeat"| M
```

The checkers formed their own view before reading mine. One found that a family could avoid the charge by backdating
the notice to before the booking existed. That is now fixed and tested.

**A suggestion I threw away.** An early design had a `sessions` table for tutor, room and time, with student bookings
under it. A session must be released when its last student cancels. Forget that once and an empty room stays blocked.
With one table, cancelling the booking *is* freeing the slot.

**Conclusion.** The schedule can now be trusted, but it does not yet reach anyone by itself. This version stops
wrong bookings, not wasted trips.

## Appendix

The four sections above are complete without this.

**The four rule breaks.** Thirty rows load. The last one in each case is held with its reason.

| Rows | What happened |
|---|---|
| L007, L008 | Le Minh Chau is with two tutors at once, Wed 4 March 09:00 |
| L033, L034 | Ngoc Anh is in two rooms at once, Tue 10 March 09:00. L034 repeats L002 with only the tutor changed, so it may be a typing slip |
| L018, L021, L022, L024–L027 | Ngoc Anh has 7 bookings on Fri 6 March |
| L032 | A lesson on Mon 9 March, "moved from Sunday". The Sunday booking is gone |

L009 and L010 look like a clash but are Mai's exam pair.

**The trade-off for each person**

| Person | Gains | Gives up |
|---|---|---|
| Owner | Clashes and a seventh booking cannot be saved | Exceptions, even for a good reason |
| Mai | Everything in one place, with history | Squeezing one more in on a desperate day |
| Whoever covers for Mai | The rules are in the tool, not in Mai's head | The freedom of a spreadsheet |
| Tutors | Mai can check one tutor's day before messaging | They wait longest for help |
| Families | A clash is refused before they travel | A place with a tutor who is already full |

**What the register already gives the next features**

- **Messages:** which bookings changed after 16:00.
- **Nearest free slot:** which booking is in the way.
- **Logins:** whether the family or the centre asked, but not who typed it.
- **Charges:** when notice was given, and which cancellations were late. It does not yet say that the tutor is still paid.

**Smaller notes**

- The estimates are rough guesses in working days, for me with an AI assistant. Messaging is the least certain, because
  the centre may need WhatsApp's approval.
- The limit counts bookings, not hours. Six 90-minute lessons are 9 hours and allowed. I would ask whether that is meant.
- There is no screen to change the rules. A limit that Mai can raise on a desperate day is the spreadsheet again.
  Changing the 6 means editing the schema, `register.py`, two messages and the tests.
- Students and tutors can only be added through the import.
- I split the first commits after the code worked, and the schema went in last. The project runs from `d5d3e4d` onwards.
