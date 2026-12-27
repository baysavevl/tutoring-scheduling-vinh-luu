# Decisions

I built one thing: a booking register that refuses to save an impossible schedule, and keeps the
old booking when a lesson is moved or cancelled. The front-desk screen is part of it. It does not
message tutors, so **a tutor can still drive in for a cancelled lesson**. That is what I would build next.

## 1. Read the situation

**What hurts.** The spreadsheet accepts anything and forgets what it replaced, and only Mai knows the
rules. In eight days of data the rules were broken four times:

| Rows | What happened |
|---|---|
| L007, L008 | Le Minh Chau is with two tutors at once, Wed 4 March 09:00. The owner's "never again" |
| L033, L034 | Ngoc Anh is in two rooms at once, Tue 10 March 09:00 |
| L018, L021, L022, L024–L027 | Ngoc Anh has 7 bookings on Fri 6 March. The limit is 6 |
| L032 | A lesson on Mon 9 March, "moved from Sunday". The Sunday booking is not in the export |

L034 looks like a typing slip. It repeats L002 from the week before, with only the tutor changed, and that
tutor was free. I still hold it for Mai to confirm.

L009 and L010 look like a clash but are Mai's exam pair. L005 and L017 were cancelled on the day, after
the tutor had been told.

**Questions for the owner, and what each answer changes**

1. **Are exam pairs allowed?** You sell one-to-one. *If no,* I remove the pair endpoint and column.
2. **Is a pair one or two of a tutor's 6 bookings?** I count two. *If one,* partners take no place.
3. **Is the limit of 6 about bookings or hours?** Six 90-minute lessons are 9 hours and allowed. Ngoc Anh's
   seven were 7 hours and are not. *If hours,* the numbered places become a total of minutes.
4. **If a family cancels in time but the tutor was never told, who pays for the trip?** *If the centre,* I must
   record when each tutor was told.
5. **Is a late move charged like a late cancellation?** *If no,* families can move first, then cancel.
6. **Who covers for Mai?** *If someone new,* logins come before messaging.

**Where the brief argues with itself**

| Tension | The reading I chose |
|---|---|
| Lessons are one-to-one, but Mai puts two students in one slot | A pair is one lesson with two students. It must be asked for |
| "If the system allows it, the system is broken", but Mai doubles up | The owner means one *student* in two places. Mai means two students in one |
| Final at 16:00, but changes still happen | Final means "what the tutor was told". Later changes are allowed and marked |
| A late cancellation frees the slot, but is charged and the tutor is paid | The room and time are freed. The money is not |
| 4 hours' notice, but Mai reads night messages in the morning | Notice counts from when the family wrote. I store both times |

**Assumptions I invented**

- Today is **Thursday 5 March 2026, 17:00**, just after Friday's schedule became final.
- The export was taken on 10 March, so it may include changes made after my "today". It does not say when
  each row was edited, so I load the rows as they are.
- Lessons run from 09:00 to 21:30, the hours in the export. The brief gives none.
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
| 2 | One current message per tutor, which replaces the last one and shows who has seen it | Tutors | Knows what changed after 16:00. Sends nothing | Next week, days 1–2 | 2 days |
| 3 | A way out when a booking is refused: the tutor's nearest free slot | Mai | Names the booking in the way. Offers no other time | Next week, day 3 | Half a day |
| 4 | Logins for Mai, the owner and tutors | Whoever covers for Mai | Records "family" or "centre", not which person | Next week, days 3–4 | 1 day |
| 5 | The whole day on one screen, six rooms side by side | Owner | Lists one day. A busy day needs scrolling | Next week, day 4 | Half a day |
| 6 | Offer a freed slot to the next family | Mai, families | Frees the slot at once. Tells nobody | After the owner answers | 1–2 days |
| 7 | Late-cancellation charges and tutor pay | Owner, tutors | Marks late cancellations and keeps the notice time | After the owner answers | 2 days |

Day 5 is for watching Mai use it. The estimates are rough guesses in working days, for me with an AI assistant.
Messaging is the least certain, because the centre may need WhatsApp's approval and I do not control that.

**The case against me:** cancellations hurt every day, and a double-booked student was noticed twice last
term. Messaging would ease more pain sooner. I still chose the register because:

- **A message is only as right as the schedule behind it**, and it cannot be taken back. Send that
  Wednesday automatically and two tutors are told to teach the same child.
- **A change can only be announced if the old booking still exists.** Today it is typed over.
- **Until messaging exists, Mai can still send messages by hand.** Nobody can do her checking by hand
  once she leaves in eight weeks.

**The trade-off for each person, and what I leave broken**

| Person | Gains | Gives up | Still broken |
|---|---|---|---|
| Owner | Clashes and a seventh booking cannot be saved | Exceptions, even for a good reason | A busy day needs scrolling |
| Mai | Books, pairs, moves and cancels in one place, with history | Squeezing one more in on a desperate day | She still messages everyone herself |
| Whoever covers for Mai | The rules are in the tool, not in Mai's head | The freedom of a spreadsheet | No login, so no record of who changed what |
| Tutors | Mai can check one tutor's day before messaging | **They wait longest for help** | **They are not told, and cannot look for themselves** |
| Families | A clash is refused before they travel | A place with a tutor who is already full | Nobody tells them about a change or a free slot |

**Conclusion.** Build the register now and messaging next. Tutors pay for that order, because the wasted trips
continue until messaging exists.

## 3. Design and build

**Data model.** `bookings` has one row per student per lesson. `held_rows` keeps export rows that broke a
rule. `tutors`, `rooms` and `students` are lists.

**A booking changed after the tutor was told.** Its student, tutor, room and time are never edited. A
cancellation closes the row. A move closes it and adds a new row pointing back, in one transaction, so a
refused move changes nothing. Anything added or closed after 16:00 the day before is marked.

**Exam pairs.** The first student's row holds the tutor and room, and the second points at it. If the first
cancels, the second takes over the slot.

**Where each rule lives.** Rules that must hold when two people click at once, or someone types SQL, are in
the database. Rules that need a clock, or that the owner may still correct, are in code.

| Rule | Where | How |
|---|---|---|
| One place at a time for a student, tutor or room | Database | Exclusion constraints. No-shows still hold the slot |
| At most 6 bookings per tutor per day | Database | Each booking takes a numbered place, 1 to 6 |
| Closed on Mondays; 60 or 90 minutes | Database | Check constraints |
| A pair shares tutor, room and time | Database | Foreign key and unique index |
| Nothing agreed is overwritten | Database | Triggers refuse edits and deletes |
| Opening hours, and not in the past | Code | The hours are my assumption, and the past needs a clock |
| The 4-hour charge and the 16:00 cut-off | Code | They mark a booking. They never block one |

**The rules are not settings.** There is no screen to change the 6 or the 16:00. The owner wants the limit
enforced, and a setting that Mai can raise on a desperate day is the spreadsheet again. The pinned "today" is
the only setting (`BRIGHTPATH_NOW`).

**API**

| Call | Does |
|---|---|
| `POST /bookings` | Books a lesson |
| `POST /bookings/{id}/partner` | Adds a second student, on purpose |
| `POST /bookings/{id}/move` | Replaces a booking and keeps the old one |
| `POST /bookings/{id}/cancel` | Cancels, and says whether it is charged as late |
| `POST /bookings/{id}/no-show` | Records a no-show, which keeps the slot |
| `GET /days/{date}` | One day, with its changes and held export rows |
| `GET /catalog` | Fills the screen's lists |

A refusal is a `409` with the rule, a plain sentence and any booking in the way.

**Rejected: `PATCH /bookings/{id}`.** It does what the spreadsheet does today: the old time disappears, and
the tutor's message matches nothing.

**Loading the export.** Every row meets the same rules. Thirty load. L008, L027, L032 and L034 are held with
the reason. I did not pick winners: L008 is held only because it comes after L007 in the file.

**Conclusion.** The database refuses a clash or a seventh booking, whoever writes it. A change after 16:00 adds to
the record instead of replacing it.

## 4. Reflect

**With another week,** I would build features 2 to 5, in that order:

- **Messages first,** because tutors lose the most today. *Done when no tutor drives in for a cancelled lesson.*
- **Then a way out of a refusal.** Without it, Mai goes back to the spreadsheet when she is desperate.
- **Then logins,** before anyone covers for Mai.
- **Then the six-room view.** The owner wants it, but nobody is harmed while it waits.

That leaves Mai several weeks to use it and correct it before she goes on leave. Free slots and money wait for the
owner's answers about pairs and late moves.

**What I know is weak**

- "The tutor was told" is assumed from the 16:00 cut-off. Nothing records a message being sent.
- A late cancellation is marked as charged, but the tool does not say that the tutor is still paid.
- Changing the limit of 6 means editing the schema, the number in `register.py`, two messages and the tests.
- Moving a lesson to another tutor does not check the subject. Maths can become Physics with no warning.
- For a 09:00 lesson, free cancellation ends at 05:00 and Mai starts at 07:00. Until families can cancel
  without her, no message will reach that tutor in time.
- A held row cannot be settled in the tool, and it does not hold its slot.
- Moving a pair takes three steps. Forget to cancel the second student and they keep both lessons.
- Students and tutors can only be added through the import.
- The import reads "tutor sick" and "exam pair" from free-text notes.

**Where the AI assistant helped.** I used Claude Code for most of the code, the tests and the first draft of
these notes. Separate sessions then read the brief and the data without seeing my answer, and another tried
to break the code. It found that a family could avoid the charge by backdating the notice to before the
booking existed. That is now fixed and tested.

**A suggestion I threw away.** An early design had a `sessions` table for tutor, room and time, with student
bookings under it. It makes pairs easy, but a session must be released when its last student cancels.
Forget that once and an empty room stays blocked. With one table, cancelling the booking *is* freeing the slot.

**Conclusion.** The schedule can now be trusted, but it does not yet reach anyone by itself. This version stops
wrong bookings. It does not stop wasted trips until messaging is built.
