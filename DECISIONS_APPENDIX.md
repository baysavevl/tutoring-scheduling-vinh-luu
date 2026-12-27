# Decisions: appendix

[DECISIONS.md](DECISIONS.md) is complete without this. It is here for anyone who wants the detail.

**The four rule breaks.** Thirty rows load. The last one in each case is held with its reason.

| Rows | What happened |
|---|---|
| L007, L008 | Le Minh Chau is with two tutors at once, Wed 4 March 09:00 |
| L033, L034 | Ngoc Anh is in two rooms at once, Tue 10 March 09:00. L034 repeats L002 with only the tutor changed, so it may be a typing slip |
| L018, L021, L022, L024–L027 | Ngoc Anh has 7 bookings on Fri 6 March |
| L032 | A lesson on Mon 9 March, "moved from Sunday". The Sunday booking is gone |

L009 and L010 look like a clash but are Mai's exam pair.

**How the database holds each rule**

| Rule | How |
|---|---|
| One place at a time | Exclusion constraints compare whole time ranges, so 10:00–11:30 clashes with 11:00–12:00. Back-to-back lessons are fine |
| 6 bookings a day | Each booking takes a numbered place from 1 to 6, unique per tutor and day. There is no seventh place |
| Pairs | A foreign key forces the same tutor, room and time. If the first student cancels, the second takes over the slot |
| No overwriting | Triggers refuse deletes, edits to what was agreed, and any change to a closed row |

**More readings and assumptions**

- L005 and L017 were cancelled on the day, after the 16:00 cut-off, so the tutor had already been told.
- The schedule is final at 16:00, yet Mai sends it at 07:00 the next morning. I treat 16:00 as the moment the tutor was told.
- A late cancellation frees the room and time, but not the money.
- Cancelled and moved bookings do not count towards the 6. No-shows do.
- The export was taken on 10 March, after my "today". It does not say when each row was edited, so I load the rows as they are.
- The import reads "tutor sick" and "exam pair" from free-text notes. Another export may word them differently.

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
- **Free slots:** which booking is in the way, and which slots a cancellation opened.
- **Logins:** whether the family or the centre asked, but not who typed it.
- **Charges:** when notice was given, and which cancellations were late. It does not yet say that the tutor is still paid.

**How I checked the rules**

- Tests I thought of cover each rule, including people booking at the same moment.
- Random tests cover what I did not think of. They make up bookings, pairs, moves, cancellations and exports, then
  compare every answer with the same rules written a second time in plain Python.
- To check the random tests, I broke five things on purpose in a copy, such as allowing seven bookings. Each was caught.

**Smaller notes**

- Free slots come third because a refusal alone sends Mai back to the spreadsheet.
- Notice counts from when the family wrote, not from when Mai read it. I store both times.
- Skip the cancel when moving a pair, and the second student keeps both lessons.
- A held row does not hold its slot.
- The export gives one time per cancellation. It could be when the family wrote or when Mai typed it, so I use it for both.
- The estimates are rough guesses in working days, for me with an AI assistant. Messaging is the least certain, because
  the centre may need WhatsApp's approval.
- The limit counts bookings, not hours. Six 90-minute lessons are 9 hours and allowed. I would ask whether that is meant.
- There is no screen to change the rules. A limit that Mai can raise on a desperate day is the spreadsheet again.
  Changing the 6 means editing the schema, `register.py`, two messages and the tests.
- Students and tutors can only be added through the import.
- I split the first commits after the code worked, and the schema went in last. The project runs from `d5d3e4d` onwards.
