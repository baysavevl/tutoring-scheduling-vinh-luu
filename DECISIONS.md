# Decisions

I built one thing: a booking register that refuses an impossible schedule, and keeps the old booking when a
lesson is moved or cancelled. It does not message tutors, so **a tutor can still drive in for a cancelled
lesson**. That is what I would build next.

## 1. Read the situation

**What hurts.** The spreadsheet accepts anything and forgets what it replaced, and only Mai knows the rules.
In eight days of data the rules were broken four times:

| Rows | What happened |
|---|---|
| L007, L008 | Le Minh Chau is with two tutors at once, Wed 4 March 09:00. The owner's "never again" |
| L033, L034 | Ngoc Anh is in two rooms at once, Tue 10 March 09:00. L034 repeats L002 with only the tutor changed, so it may be a typing slip |
| L018, L021, L022, L024–L027 | Ngoc Anh has 7 bookings on Fri 6 March. The limit is 6 |
| L032 | A lesson on Mon 9 March, "moved from Sunday". The Sunday booking is gone |

L009 and L010 look like a clash but are Mai's exam pair.

**Questions for the owner**

1. **Are exam pairs allowed?** You sell one-to-one. *If no,* I remove them.
2. **Is a pair one or two of a tutor's 6 bookings?** I count two. *If one,* partners take no place.
3. **Is the limit about bookings or hours?** Six 90-minute lessons are 9 hours and allowed. *If hours,* I add up
   minutes instead.
4. **If a family cancels in time but the tutor was never told, who pays for the trip?** *If the centre,* I must
   record when each tutor was told.
5. **Is a late move charged like a late cancellation?** *If no,* families can move first, then cancel.

**Where the brief argues with itself**

| Tension | The reading I chose |
|---|---|
| Lessons are one-to-one, but Mai puts two students in one slot | A pair is one lesson with two students, and must be asked for |
| "If the system allows it, the system is broken", but Mai doubles up | The owner means one *student* in two places. Mai means two students in one |
| Final at 16:00, but changes still happen | Final means "what the tutor was told". Later changes are allowed and marked |
| 4 hours' notice, but Mai reads night messages in the morning | Notice counts from when the family wrote. I store both times |

**Assumptions I invented**

- Today is **Thursday 5 March 2026, 17:00**, just after Friday's schedule became final.
- Lessons run from 09:00 to 21:30, the hours in the export.
- The same name means the same student. With nearly 200 families, that will eventually be wrong.
- If the tutor is sick, the family does not pay.
- Cancelled and moved bookings do not count towards the 6. No-shows do.

**Conclusion.** What hurts every day is a change that reaches the tutor too late. Under it is a spreadsheet that
accepts anything and forgets what it replaced, so I start there.

## 2. Choose what to build

In priority order. I built only the first.

| | Feature | Mostly helps | What the register already covers | When | Estimate |
|---|---|---|---|---|---|
| **1** | **A register that refuses impossible schedules and keeps every change** | Owner, Mai, students | All of it | **Now** | **Built** |
| 2 | One current message per tutor, showing who has seen it | Tutors | Knows what changed after 16:00 | Next week | 2 days |
| 3 | The nearest free slot when a booking is refused | Mai | Names the booking in the way | Next week | Half a day |
| 4 | Logins | Whoever covers for Mai | Records "family" or "centre", not who | Next week | 1 day |
| 5 | Six rooms side by side on one screen | Owner | Lists one day. A busy day scrolls | Next week | Half a day |
| 6 | Offer a freed slot to the next family | Mai, families | Frees the slot at once | After the owner answers | 1–2 days |
| 7 | Late charges and tutor pay | Owner, tutors | Marks late cancellations | After the owner answers | 2 days |

The estimates are rough guesses in working days, for me with an AI assistant. Messaging is the least certain,
because the centre may need WhatsApp's approval.

**The case against me:** cancellations hurt every day, and a double-booked student was noticed twice last term.
I still chose the register because:

- **A message is only as right as the schedule behind it.** Send that Wednesday automatically and two tutors are
  told to teach the same child.
- **A change can only be announced if the old booking still exists.** Today it is typed over.
- **Mai can still send messages by hand.** Nobody can do her checking by hand once she leaves in eight weeks.

**The trade-off for each person**

| Person | Gains | Gives up | Still broken |
|---|---|---|---|
| Owner | Clashes and a seventh booking cannot be saved | Exceptions, even for a good reason | A busy day scrolls |
| Mai | Everything in one place, with history | Squeezing one more in on a desperate day | She still messages everyone herself |
| Whoever covers for Mai | The rules are in the tool, not in Mai's head | The freedom of a spreadsheet | No record of who changed what |
| Tutors | Mai can check one tutor's day before messaging | **They wait longest for help** | **They are not told, and cannot look** |
| Families | A clash is refused before they travel | A place with a tutor who is already full | Nobody tells them about a change |

**Conclusion.** Build the register now and messaging next. Tutors pay for that order, because the wasted trips
continue until messaging exists.

## 3. Design and build

**Data model.** `bookings` has one row per student per lesson. `held_rows` keeps export rows that broke a rule.
In an exam pair, the second student's row points at the first. If the first cancels, the second takes over the slot.

**A booking changed after the tutor was told.** Its student, tutor, room and time are never edited. A cancellation
closes the row. A move closes it and adds a new row pointing back, in one transaction. Anything added or closed
after 16:00 the day before is marked.

**Where each rule lives.** Rules that must hold when two people click at once are in the database. Rules that need
a clock, or that the owner may still correct, are in code.

| Rule | Where | How |
|---|---|---|
| One place at a time for a student, tutor or room | Database | Exclusion constraints. No-shows still hold the slot |
| At most 6 bookings per tutor per day | Database | Each booking takes a numbered place, 1 to 6 |
| Closed on Mondays; 60 or 90 minutes | Database | Check constraints |
| A pair shares tutor, room and time | Database | Foreign key and unique index |
| Nothing agreed is overwritten | Database | Triggers refuse edits and deletes |
| Opening hours, and not in the past | Code | The hours are my assumption, and the past needs a clock |
| The 4-hour charge and the 16:00 cut-off | Code | They mark a booking. They never block one |

There is no screen to change these rules. A limit that Mai can raise on a desperate day is the spreadsheet again.

**API shape.** `POST /bookings` books. `/partner`, `/move`, `/cancel` and `/no-show` under a booking change it, and
`GET /days/{date}` shows a day. A refusal is a `409` with the rule and any booking in the way. The rest is in `/docs`.

**Rejected: `PATCH /bookings/{id}`.** It does what the spreadsheet does today: the old time disappears.

**The export.** Thirty rows load. L008, L027, L032 and L034 are held with the reason. I did not pick winners: L008
is held only because it comes after L007 in the file.

**Conclusion.** The database refuses a clash or a seventh booking, whoever writes it. A change after 16:00 adds to
the record instead of replacing it.

## 4. Reflect

**With another week,** I would build features 2 to 5 in that order, then watch Mai use them. Messages come first
because tutors lose the most today. It is done when no tutor drives in for a cancelled lesson.

**What I know is weak**

- "The tutor was told" is assumed from the 16:00 cut-off. Nothing records a message being sent.
- Moving a lesson to another tutor does not check the subject. Maths can become Physics with no warning.
- Moving a pair takes three steps. Forget to cancel the second student and they keep both lessons.
- A held row cannot be settled in the tool, and it does not hold its slot.
- Changing the limit of 6 means editing the schema, `register.py`, two messages and the tests.
- Students and tutors can only be added through the import.

**Where the AI assistant helped.** I used Claude Code for most of the code, the tests and the first draft of these
notes. Separate sessions then checked my reading and tried to break the code. One found that a family could avoid
the charge by backdating the notice to before the booking existed. That is now fixed and tested.

**A suggestion I threw away.** An early design had a `sessions` table for tutor, room and time, with student
bookings under it. A session must be released when its last student cancels. Forget that once and an empty room
stays blocked. With one table, cancelling the booking *is* freeing the slot.

**Conclusion.** The schedule can now be trusted, but it does not yet reach anyone by itself. This version stops
wrong bookings, not wasted trips.
