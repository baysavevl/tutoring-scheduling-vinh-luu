-- Bright Path booking register. Times are Da Nang wall-clock time.
-- "Live" means the booking still holds its slot: booked, or a no-show.

CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE tutors   (id text PRIMARY KEY, name text NOT NULL, subject text NOT NULL, phone text NOT NULL);
CREATE TABLE rooms    (id text PRIMARY KEY);
CREATE TABLE students (id text PRIMARY KEY, name text NOT NULL);

CREATE TABLE bookings (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id   text UNIQUE,                       -- lesson_id in the export, if imported

    -- What was agreed. These never change: a move closes this row and adds another.
    student_id  text NOT NULL CONSTRAINT unknown_student REFERENCES students,
    tutor_id    text NOT NULL CONSTRAINT unknown_tutor   REFERENCES tutors,
    room_id     text NOT NULL CONSTRAINT unknown_room    REFERENCES rooms,
    starts_at   timestamp NOT NULL,
    minutes     int NOT NULL CONSTRAINT lesson_length CHECK (minutes IN (60, 90)),
    note        text NOT NULL DEFAULT '',
    created_at  timestamp,                         -- null: imported, time unknown
    moved_from  bigint UNIQUE REFERENCES bookings, -- the booking this one replaced

    -- What happened to it afterwards.
    status      text NOT NULL DEFAULT 'booked'
                CHECK (status IN ('booked', 'no_show', 'cancelled', 'moved')),
    closed_at   timestamp,                         -- when we recorded the cancel or move
    notice_at   timestamp,                         -- when the family or centre told us
    closed_by   text CHECK (closed_by IN ('family', 'centre')),
    close_reason text,
    no_show_at  timestamp,                         -- when we recorded the no-show; null if imported

    -- Exam pairs: the second student points at the first, who holds tutor and room.
    pair_of     bigint,
    former_pair_of  bigint REFERENCES bookings,    -- the first student, if this one took over the slot
    pair_changed_at timestamp,                     -- when that happened
    -- The tutor's numbered places for the day, 1 to 6. This is how the limit is enforced.
    day_place   int NOT NULL CONSTRAINT tutor_day_full CHECK (day_place BETWEEN 1 AND 6),

    day         date GENERATED ALWAYS AS (starts_at::date) STORED,
    during      tsrange GENERATED ALWAYS AS
                (tsrange(starts_at, starts_at + minutes * interval '1 minute')) STORED,
    is_live_lead boolean GENERATED ALWAYS AS
                (status IN ('booked', 'no_show') AND pair_of IS NULL) STORED,
    needs_live_lead boolean GENERATED ALWAYS AS
                (CASE WHEN status IN ('booked', 'no_show') AND pair_of IS NOT NULL THEN true END) STORED,

    CONSTRAINT closed_on_monday CHECK (extract(isodow FROM starts_at) <> 1),
    CONSTRAINT closing_is_recorded CHECK (
        (status IN ('cancelled', 'moved')) = (closed_at IS NOT NULL)
        AND (closed_at IS NULL) = (notice_at IS NULL)
        AND (closed_at IS NULL) = (closed_by IS NULL)),

    -- Nobody and nothing is in two places at once.
    CONSTRAINT student_clash EXCLUDE USING gist (student_id WITH =, during WITH &&)
        WHERE (status IN ('booked', 'no_show')),
    CONSTRAINT tutor_clash EXCLUDE USING gist (tutor_id WITH =, during WITH &&)
        WHERE (status IN ('booked', 'no_show') AND pair_of IS NULL),
    CONSTRAINT room_clash EXCLUDE USING gist (room_id WITH =, during WITH &&)
        WHERE (status IN ('booked', 'no_show') AND pair_of IS NULL),

    -- A partner must match a live first student on tutor, room and time. Checked at
    -- commit, so the first student can cancel and the partner take over in one step.
    UNIQUE (id, tutor_id, room_id, during, is_live_lead),
    CONSTRAINT pair_mismatch
        FOREIGN KEY (pair_of, tutor_id, room_id, during, needs_live_lead)
        REFERENCES bookings (id, tutor_id, room_id, during, is_live_lead)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE UNIQUE INDEX pair_full ON bookings (pair_of)
    WHERE status IN ('booked', 'no_show');
CREATE UNIQUE INDEX tutor_place_taken ON bookings (tutor_id, day, day_place)
    WHERE status IN ('booked', 'no_show');

-- What the tutor was told cannot be quietly rewritten, not even from psql.
CREATE FUNCTION refuse_rewrite() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'A booking is never edited or deleted. Move it or cancel it.'
        USING ERRCODE = 'integrity_constraint_violation', CONSTRAINT = 'no_rewrite';
END $$;
CREATE TRIGGER no_edit BEFORE UPDATE OF student_id, tutor_id, room_id, starts_at, minutes,
    created_at, moved_from ON bookings FOR EACH ROW EXECUTE FUNCTION refuse_rewrite();
CREATE TRIGGER no_delete BEFORE DELETE ON bookings
    FOR EACH ROW EXECUTE FUNCTION refuse_rewrite();
-- Once closed, a row is history: no reopening, and no changing when notice was given.
CREATE TRIGGER no_change_once_closed BEFORE UPDATE ON bookings FOR EACH ROW
    WHEN (OLD.status IN ('cancelled', 'moved')) EXECUTE FUNCTION refuse_rewrite();

-- Both ends must agree after the whole move, not between its two SQL statements.
CREATE FUNCTION verify_move_link() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    booking bookings%ROWTYPE;
BEGIN
    SELECT * INTO booking FROM bookings WHERE id = NEW.id;
    IF (booking.status = 'moved' AND NOT EXISTS (
            SELECT 1 FROM bookings WHERE moved_from = booking.id AND student_id = booking.student_id
        )) OR (booking.moved_from IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM bookings WHERE id = booking.moved_from AND status = 'moved'
                AND student_id = booking.student_id
        )) THEN
        RAISE EXCEPTION 'A moved booking needs a replacement for the same student.'
            USING ERRCODE = 'integrity_constraint_violation', CONSTRAINT = 'move_link';
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER booking_move_link AFTER INSERT OR UPDATE OF status ON bookings
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.status = 'moved' OR NEW.moved_from IS NOT NULL)
    EXECUTE FUNCTION verify_move_link();

-- Export rows the rules refused. Kept word for word, and only ever read.
CREATE TABLE held_rows (
    source_id text PRIMARY KEY,
    day       date NOT NULL,
    rule      text NOT NULL,
    message   text NOT NULL,
    row       jsonb NOT NULL
);
