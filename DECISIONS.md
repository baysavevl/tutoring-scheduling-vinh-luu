# Decisions

I built one thing: a booking register that refuses to save an impossible schedule, and keeps the
old booking on record when a lesson is moved or cancelled. The front-desk screen is part of that one
thing: it reads and writes the same register. Nothing here messages tutors or sends invoices.

## 1. Read the situation

### What the export shows

34 rows, 3 to 10 March 2026. They break the centre's rules four times in eight days:

| Rows | What happened |
|---|---|
| L007, L008 | Le Minh Chau is with two tutors in two rooms, Wed 4 March 09:00. This is the owner's "never again" |
| L033, L034 | Ngoc Anh is in two rooms at once, Tue 10 March 09:00 |
| L018, L021, L022, L024–L027 | Ngoc Anh has 7 bookings on Fri 6 March. The limit is 6 |
| L032 | A lesson on Mon 9 March, "moved from Sunday". No Sunday row is left to show what it replaced |

Two things look wrong but are not. L009 and L010 are Mai's exam pair. L005 and L017 were cancelled
on the day, which is allowed, but the tutor had already been told.

### Questions for the owner, and what each answer changes

1. **Are exam pairs allowed?** You sell one-to-one, and Mai pairs students most weeks.
   *If no,* I remove the pair endpoint and its column.
2. **Is a pair one or two of a tutor's 6 bookings?** I count two. *If one,* partners stop taking
   a place in the tutor's day.
3. **May anyone ever approve a seventh booking?** *If yes,* I need logins and a recorded approval.
   Today there is no override.
4. **If the tutor is sick, does the family pay?** I assume not. *If yes,* the late flag must
   ignore who cancelled.
5. **Is a late move charged like a late cancellation?** *If no,* a family can avoid the fee by
   moving first and cancelling later.
6. **Who runs this while Mai is away?** *If someone new,* logins come before messaging.

### Where the brief argues with itself

| Tension | The reading I chose |
|---|---|
| Lessons are one-to-one and a room holds one lesson, but Mai puts two students in one slot | A pair is one lesson with two students. It must be asked for; it never happens by accident |
| "If the system allows it, the system is broken", but Mai doubles up on purpose | The owner means one *student* in two places. Mai means two students in one place |
| The schedule is final at 16:00, but changes still happen, and Mai sends it at 07:00 | Final means "what the tutor was told". Later changes are allowed and marked |
| Cancelling frees the slot, but a late one is still charged | The room and time are freed. The money is not |
| 4 hours' notice, but Mai reads night messages in the morning | Notice counts from when the family wrote. I store that and when Mai recorded it |
| "Mid-morning to mid-evening", but lessons run from 09:00 to 21:30 | I accept 09:00 to 21:30, what the centre actually ran |

### Assumptions I invented

- Today is **Thursday 5 March 2026, 17:00**. Friday's schedule has just become final.
- All times are Da Nang wall-clock time.
- The export does not say when a row was added, so I assume none were added after the cut-off.
- The export has names but no student ids, so the same name means the same student. With nearly
  200 families, that will eventually be wrong.
- A cancelled or moved booking no longer counts towards the 6. A no-show does.
- Text copied from the PDF gives different numbers from the page. I used the page: 6 bookings,
  4 hours, 16:00, six rooms, closed on Mondays.

## 2. Choose what to build

1. **A booking register that refuses impossible schedules and keeps every change.** I chose this.
2. A six-room overview of the day on one screen, for the owner.
3. One current message per tutor, with a "seen" reply.
4. Tell the next family when a slot opens up.
5. Late-cancellation charges and tutor pay.
6. A way to settle the old mistakes found in the export.

The front-desk screen belongs to feature 1, because Mai cannot use an API. It is not feature 2: it
lists bookings for the person changing them, and does not show the six rooms side by side.

**The case against me:** cancellations hurt every day, while a double-booked student was noticed
twice last term. Messaging would ease more pain sooner. I still chose the register because:

- **A message is only as right as the schedule behind it.** Send that Wednesday automatically and
  two tutors are confidently told to teach the same child.
- **A change can only be shown if the old booking still exists.** Today it is typed over.
- **It is the one thing the owner called broken**, and it is less rare than people think: one
  student and one tutor were each in two places within eight days.
- **Mai is the check today, and she leaves in eight weeks.** Her rules must live somewhere else.

**What I leave broken.** A cancellation is now recorded and marked, but nobody is told. **A tutor
can still drive in for a cancelled lesson** until Mai messages them. The four export
rows that broke a rule are shown, but the tool cannot settle them.

## 3. Design and build

### Data model

`bookings` has one row per student per lesson. `tutors`, `rooms` and `students` are lists.
`held_rows` keeps the export rows that broke a rule, word for word.

**Changed after the tutor was told.** The student, tutor, room and time of a booking never change.
A cancellation closes the row. A move closes it and adds a new row that points back to it, in one
transaction, so a refused move leaves the original in place. A row created, closed, marked as a no-show, or promoted
from partner to lead at or after 16:00 the day before is marked as changed.

**Exam pairs.** The first student's row holds the tutor and room, and the second points at it. A
foreign key forces the same tutor, room and time. If the first cancels or moves, the second takes over and keeps a link to the former lead.

### Where each rule is enforced

Rules that must hold even when two people click at once, or someone types SQL, are in the database.
Rules that need a clock, or that the owner may still correct, are in code.

| Rule | Where | How |
|---|---|---|
| One place at a time for a student, tutor or room | Database | Exclusion constraints on overlapping times. No-shows still hold the slot |
| At most 6 bookings per tutor per day | Database | Each booking takes a numbered place, 1 to 6. There is no seventh |
| Closed on Mondays; 60 or 90 minutes | Database | Check constraints |
| A pair is two students, same tutor, room and time | Database | Foreign key and unique index |
| What was agreed is not overwritten | Database | Triggers refuse deletes, changes to the agreed details, and changes to a closed row; a deferred check requires a matching replacement for a move |
| 09:00 to 21:30, and not in the past | Code | The brief gives no exact hours, and the past needs a clock |
| Free cancellation up to 4 hours before | Code | It never blocks anything, only flags the charge |
| The 16:00 cut-off | Code | It marks a change; it does not stop one |

### API

| Call | Does |
|---|---|
| `POST /bookings` | Books a lesson |
| `POST /bookings/{id}/partner` | Adds a second student, on purpose |
| `POST /bookings/{id}/move` | Replaces a booking and keeps the old one |
| `POST /bookings/{id}/cancel` | Cancels, and says whether it is charged as late |
| `POST /bookings/{id}/no-show` | Records a no-show without freeing its slot |
| `GET /days/{date}` | One day: live, moved and cancelled bookings, plus held export rows |
| `GET /catalog` | Students, tutors, rooms and the pinned clock, to fill the screen's lists |

A business rule refusal is a `409` with the rule, a plain sentence and any booking in the way.
Invalid input returns `422`; a missing booking returns `404`.

**Rejected: `PATCH /bookings/{id}`.** It is the obvious way to change a time, and it is what the
spreadsheet does today: the old value disappears, and the tutor's message matches nothing.

### Loading the export

Historical rows use the same scheduling constraints and opening hours, but may be in the past. Thirty load; L008, L027, L032 and L034 are held with the
reason. I did not switch the rules off for old rows, because then they would not protect new ones.
I also did not pick winners: L008, L027 and L034 are held only because they come later in the file.
L008's note says the family confirmed it, so Mai may keep that one instead of L007.

## 4. Reflect

**With another week, in order**

1. One current message per tutor, with an acknowledgement instead of a separate correction thread.
2. Staff login and an audit trail that names the person who recorded a change.
3. Add new students and tutors without importing a full export.
4. When a booking is refused, suggest the tutor's nearest free slot, so Mai has a way out other than
   the spreadsheet.

**What I know is weak**

- "The tutor was told" is worked out from the 16:00 cut-off. Nothing records a message being sent.
- A held row cannot be settled in the tool. Mai can book the lesson again by hand, but the held row
  stays on its day. It does not hold a slot.
- Students and tutors only arrive through the import.
- Moving an exam pair takes three calls: move one student, cancel the other, add them again. Skip
  the cancel and the second student keeps both lessons, because the times do not overlap.
- There is no login, so a cancellation says "family" or "centre", not who typed it.
- The import reads "tutor sick" and "exam pair" from free-text notes.

**Where the AI assistant helped.** I used Claude Code for most of the code, the tests and the first
draft of these notes. Separate sessions then read the brief and the data before seeing my answer.
They agreed on the four broken rules and caught false statements here. Another tried to break the
code. It found that a family could cancel for free by backdating the notice to before the booking
existed, and that the time of notice could be edited in SQL. Both are now fixed and tested.

**A suggestion I threw away.** An early design had a `sessions` table for tutor, room and time, with
student bookings under it. It makes pairs easy. But a session must be released when its last student
cancels, and forgetting that once leaves an empty room blocked. With one table, cancelling the
booking *is* freeing the slot, so there is nothing to forget.
