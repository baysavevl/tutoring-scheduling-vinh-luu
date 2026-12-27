"use strict";

const $ = (id) => document.getElementById(id);
const model = { catalog: null, day: null, editing: null, request: 0, saving: false };
const states = { booked: "Booked", no_show: "No-show", cancelled: "Cancelled", moved: "Moved" };
const rules = {
  student_clash: "This student already has a lesson at that time.", tutor_clash: "This tutor is already teaching at that time.",
  room_clash: "This room is already in use at that time.", tutor_day_full: "This tutor already has 6 bookings that day.",
  closed_on_monday: "The centre is closed on Mondays.", lesson_length: "Choose 60 or 90 minutes.",
  pair_full: "This lesson already has two students, or this booking is the partner.",
  outside_hours: "Lessons must fit between 09:00 and 21:30.", in_the_past: "You cannot book a lesson in the past.",
  notice_in_future: "Notice cannot be in the future.", notice_before_booking: "Notice cannot be earlier than the booking.",
  lesson_started: "Cancellation notice must arrive before the lesson starts. If there was no notice, record a no-show.",
  lesson_not_started: "The lesson has not started yet.", not_open: "This lesson is no longer booked.",
  nothing_to_move: "Change the time, duration, tutor or room before saving.",
  busy: "Someone else is editing this slot. Try again.",
  day_out_of_range: "This date has no previous day for the cutoff.",
};
const calendarFmt = new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const shortFmt = new Intl.DateTimeFormat("en-GB", { dateStyle: "short", timeZone: "UTC" });
const clock = (iso) => iso?.slice(11, 16) ?? "";
const dateOf = (iso) => iso?.slice(0, 10) ?? "";
const asDate = (iso) => new Date(`${dateOf(iso)}T00:00:00Z`);
const short = (iso) => shortFmt.format(asDate(iso));
const when = (iso) => `${clock(iso)} · ${short(iso)}`;
const description = (row) => rules[row.rule] ?? row.message ?? row.rule;

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function button(text, action, cls) {
  const node = el("button", cls, text);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function flash(text, error = false) {
  const node = $("flash");
  node.textContent = text;
  node.classList.toggle("is-error", error);
  node.hidden = !text;
  if (text) $("announce").textContent = text;
}

async function api(path, body) {
  const response = await fetch(path, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = response.headers.get("content-type")?.includes("application/json") ? await response.json() : null;
  if (response.ok) return data;
  let text = data ? description(data) : null;
  if (data?.detail) {
    const labels = { student_id: "student", tutor_id: "tutor", room_id: "room", starts_at: "start time", minutes: "duration", notice_at: "notice time", note: "note", reason: "reason" };
    const names = Array.isArray(data.detail) ? data.detail.map((item) => labels[item.loc.at(-1)]).filter(Boolean) : [];
    text = typeof data.detail === "string" ? data.detail
      : `Invalid input${names.length ? `: ${[...new Set(names)].join(", ")}` : ""}.`;
  }
  if (data?.clashes_with?.length) {
    const clashes = data.clashes_with.map((row) => `#${row.id} ${row.student} (${clock(row.starts_at)}, ${row.room_id})`);
    text += ` Conflicting bookings: ${clashes.join(", ")}.`;
  }
  throw new Error(text ?? `Could not load data (HTTP ${response.status}).`);
}

async function loadDay(on, { keepFlash = false } = {}) {
  if (!on) return;
  const pending = ++model.request;
  const target = $("schedule");
  $("date").value = on;
  model.day = null;
  if (!keepFlash) flash("");
  $("counts").hidden = true;
  $("results-bar").hidden = true;
  const state = $("day-state");
  state.hidden = true;
  $("date-heading").textContent = calendarFmt.format(asDate(on));
  $("final").textContent = "";
  $("import-panel").hidden = true;
  $("import-panel").open = false;
  $("held").replaceChildren();
  target.setAttribute("aria-busy", "true");
  target.replaceChildren(el("p", "empty", "Loading schedule…"));
  try {
    const day = await api(`/days/${on}`);
    if (pending !== model.request) return;
    model.day = day;
    const closed = asDate(day.day).getUTCDay() === 1;
    const final = model.catalog.now >= day.final_at;
    state.textContent = closed ? "Centre closed" : final ? "Schedule final" : "Schedule not final";
    state.classList.toggle("is-final", final && !closed);
    state.hidden = false;
    $("final").textContent = closed ? "The centre is closed on Mondays."
      : `Cutoff: ${when(day.final_at)}.${final ? " Changes at or after the cutoff are flagged." : ""}`;
    const counts = $("counts");
    const all = day.bookings;
    counts.replaceChildren();
    for (const [count, label] of [
      [all.filter((b) => b.status === "booked").length, "Current bookings"],
      [all.filter((b) => b.changed_after_final).length, "Changed after cutoff"],
      [all.filter((b) => b.status !== "booked").length, "History records"],
      [day.held_from_import.length, "Import rows held"],
    ]) {
      const item = el("div");
      item.append(el("dt", null, label), el("dd", null, count));
      counts.append(item);
    }
    counts.hidden = false;
    renderSchedule();
    renderHeld(day.held_from_import);
    $("results-bar").hidden = false;
  } catch (error) {
    if (pending !== model.request) return;
    const hint = el("div", "empty", "Could not load the schedule. ");
    hint.append(button("Retry", () => loadDay(on)));
    target.replaceChildren(hint);
    flash(error.message, true);
  } finally {
    if (pending === model.request) target.setAttribute("aria-busy", "false");
  }
}

function fold(text) {
  return text.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "").replace(/đ/g, "d");
}

function visibleBookings() {
  const query = fold($("search").value.trim());
  const tutor = $("tutor").value;
  const filter = $("filter").value;
  return (model.day?.bookings ?? []).filter((b) =>
    (!tutor || tutor === b.tutor_id) &&
    (!query || fold(`${b.student} ${b.tutor} ${b.room_id} #${b.id} ${b.source_id ?? ""}`).includes(query)) &&
    (filter === "all" || (filter === "booked" && b.status === "booked") ||
      (filter === "history" && b.status !== "booked") || (filter === "changed" && b.changed_after_final)));
}

function renderSchedule() {
  if (!model.day) return;
  const rows = visibleBookings();
  const total = model.day.bookings.length;
  const historyOnly = $("filter").value === "history";
  $("history").setAttribute("aria-pressed", String(historyOnly));
  $("result-count").textContent = `${rows.length} of ${total} ${total === 1 ? "booking" : "bookings"}${historyOnly ? " \u00b7 History only" : ""}`;
  const target = $("schedule");
  if (!rows.length) {
    const closed = asDate(model.day.day).getUTCDay() === 1;
    const filtered = model.day.bookings.length > 0;
    const empty = el("div", "empty empty-state");
    empty.append(el("h3", null, filtered ? "No matching bookings" : closed ? "No Monday lessons" : "No lessons on this date"),
      el("p", null, filtered ? "Try a different search or clear your filters."
        : closed ? "Choose another date to view or book lessons." : "Choose another date or book a new lesson."));
    if (filtered) empty.append(button("Clear filters", () => {
      $("search").value = $("tutor").value = "";
      $("filter").value = "all";
      renderSchedule();
      $("search").focus();
    }));
    target.replaceChildren(empty);
    return;
  }
  const head = el("div", "list-head");
  head.setAttribute("aria-hidden", "true");
  ["Time", "Student", "Tutor / Room", "Status", ""].forEach((name) => head.append(el("span", null, name)));
  const list = el("div");
  list.setAttribute("role", "list");
  for (const row of rows) {
    const item = el("article", `booking${row.changed_after_final ? " is-changed" : ""}`);
    item.setAttribute("role", "listitem");
    const time = el("div", "when", clock(row.starts_at));
    time.append(el("small", null, `${row.minutes} min`));
    const who = el("div", "who", row.student);
    const guest = model.day.bookings.find((b) => b.pair_of === row.id && ["booked", "no_show"].includes(b.status));
    const link = row.pair_of ? ` · Paired with #${row.pair_of}` : guest ? ` · Paired with #${guest.id}` : row.former_pair_of ? ` · Previously paired with #${row.former_pair_of}` : "";
    who.append(el("small", null, `#${row.id}${link}`));
    const where = el("div", "where", row.tutor);
    where.append(el("small", null, `Room ${row.room_id}`));
    const flag = bookingFlags(row);
    const action = button("Details", () => openEditor("detail", row), "row-action");
    action.setAttribute("aria-label", `Booking details #${row.id} ${row.student}`);
    item.append(time, who, where, flag, action);
    list.append(item);
  }
  target.replaceChildren(head, list);
}

function renderHeld(rows) {
  $("import-panel").hidden = false;
  $("import-caption").textContent = rows.length ? `${rows.length} held for review on this date` : "No issues on this date";
  if (!rows.length) {
    $("held").replaceChildren(el("p", "empty", "No import rows were held on this date."));
    return;
  }
  $("held").replaceChildren(...rows.map((held) => {
    const item = el("article", "held-item");
    item.append(el("strong", null, `${held.source_id} · ${held.row.student}`),
      el("small", null, `${short(held.day)} · ${held.row.start_time} · Room ${held.row.room} · ${description(held)}`));
    return item;
  }));
}

function input(name, type, value = "", options = {}) {
  const node = el("input");
  Object.assign(node, { name, type, value }, options);
  return node;
}

function select(name, entries, value = "") {
  const node = el("select");
  node.name = name;
  node.required = true;
  node.append(new Option("Select…", ""));
  for (const entry of entries) node.add(new Option(entry.name ?? entry.id, entry.id));
  node.value = value;
  return node;
}

function field(title, element, wide = false) {
  const label = el("label", wide ? "wide" : null, title);
  label.append(element);
  $("fields").append(label);
}

function noteField(name, title) {
  const note = el("textarea");
  Object.assign(note, { name, rows: 2 });
  field(title, note, true);
}

function slotFields(row, includeStudent) {
  const { students, tutors, rooms } = model.catalog;
  if (includeStudent) field("Student", select("student_id", students));
  field("Tutor", select("tutor_id", tutors, row.tutor_id));
  field("Room", select("room_id", rooms, row.room_id));
  field("Start time · Da Nang time", input("starts_at", "datetime-local", row.starts_at?.slice(0, 16), { required: true }));
  field("Duration", select("minutes", [{ id: "60", name: "60 min" }, { id: "90", name: "90 min" }], String(row.minutes ?? 60)));
}

function changeFields(kind) {
  field("Requested by", select("by", [{ id: "family", name: "Family" }, { id: "centre", name: "Centre" }], "family"));
  field("Notice received · leave blank for now", input("notice_at", "datetime-local"));
  noteField("reason", kind === "move" ? "Reason for moving" : "Reason for cancelling");
}

function suggestedSlot(selected) {
  const today = dateOf(model.catalog.now);
  if (selected > today) return `${selected}T09:00`;
  const now = new Date(`${model.catalog.now}Z`);
  const halfHour = 30 * 60 * 1000;
  const next = new Date(Math.ceil(now.getTime() / halfHour) * halfHour).toISOString().slice(0, 16);
  if (dateOf(next) === today && clock(next) <= "20:30") return `${today}T${clock(next) < "09:00" ? "09:00" : clock(next)}`;
  const tomorrow = asDate(today);
  do { tomorrow.setUTCDate(tomorrow.getUTCDate() + 1); } while (tomorrow.getUTCDay() === 1);
  return `${tomorrow.toISOString().slice(0, 10)}T09:00`;
}

function bookingFlags(row, includeNoCharge = false) {
  const flags = el("div", "flag");
  flags.append(el("span", `badge ${row.status}`, states[row.status]));
  if (row.changed_after_final) flags.append(el("span", "badge warn", "Changed after cutoff"));
  if (row.charged_as_late) flags.append(el("span", "badge warn", "Late cancellation \u00b7 Charge applies"));
  else if (includeNoCharge && row.status === "cancelled") flags.append(el("span", "badge", "No cancellation charge"));
  return flags;
}

function bookingFacts(entries) {
  const facts = el("dl", "booking-facts");
  for (const [label, value] of entries) {
    if (!value) continue;
    const item = el("div");
    item.append(el("dt", null, label), el("dd", null, value));
    facts.append(item);
  }
  return facts;
}

function bookingOverview(row) {
  const overview = el("div", "wide booking-overview");
  const guest = model.day.bookings.find((booking) => booking.pair_of === row.id && ["booked", "no_show"].includes(booking.status));
  const partner = row.pair_of ?? guest?.id;
  overview.append(el("h3", null, row.student), bookingFlags(row, true), bookingFacts([
    ["Lesson time", `${when(row.starts_at)} (${row.minutes} min)`],
    ["Tutor", row.tutor],
    ["Room", row.room_id],
    ["Paired booking", partner ? `#${partner}` : null],
    ["Import reference", row.source_id],
    ["Booking notes", row.note],
  ]));
  return overview;
}

function bookingHistory(row) {
  const section = el("section", "wide booking-history");
  const events = [];
  if (row.status === "cancelled" || row.status === "moved") {
    events.push({
      label: row.status === "cancelled" ? "Cancellation recorded" : "Move recorded",
      kind: row.status, at: row.closed_at,
      facts: [["Requested by", { family: "Family", centre: "Centre" }[row.closed_by]], ["Reason", row.close_reason]],
      link: row.moved_to ? ["Replacement booking", row.moved_to] : null,
    });
  }
  if (row.notice_at) events.push({ label: "Notice received", at: row.notice_at });
  if (row.no_show_at) events.push({ label: "No-show recorded", kind: "no_show", at: row.no_show_at });
  if (row.pair_changed_at) events.push({ label: "Took over paired slot", at: row.pair_changed_at,
    link: row.former_pair_of ? ["Previous lead booking", row.former_pair_of] : null });
  if (row.moved_from) events.push({ label: "Created as a replacement", link: ["Previous booking", row.moved_from] });
  events.sort((a, b) => (b.at ?? "").localeCompare(a.at ?? ""));

  section.append(el("h3", null, "Booking history"));
  if (!events.length) {
    section.append(el("p", "history-hint", "No changes recorded for this booking."));
    return section;
  }

  section.append(el("p", "history-hint", "Most recent changes first \u00b7 Da Nang time"));
  const list = el("ol", "timeline");
  for (const event of events) {
    const item = el("li", "timeline-event");
    if (event.kind) item.classList.add(event.kind);
    item.append(el("h4", null, event.label));
    if (event.at) {
      const time = el("time", null, when(event.at));
      time.dateTime = `${event.at}+07:00`;
      item.append(time);
    }
    if (event.facts?.some(([, value]) => value)) item.append(bookingFacts(event.facts));
    if (event.link) {
      const [label, id] = event.link;
      const related = model.day.bookings.find((booking) => booking.id === id);
      const text = `${label} #${id}`;
      item.append(related ? button(text, () => openEditor("detail", related), "related-booking") : el("p", "history-reference", text));
    }
    list.append(item);
  }
  section.append(list);
  return section;
}

function openEditor(kind, row = {}) {
  const titles = { new: "Book a lesson", detail: "Booking details", move: "Move booking", cancel: "Cancel booking", partner: "Add partner", no_show: "Record no-show" };
  model.editing = { kind, row };
  $("editor-title").textContent = titles[kind];
  $("editor-kicker").textContent = row.id ? `BOOKING #${row.id}` : "BOOKING REGISTER";
  const context = $("editor-context");
  context.textContent = row.id && kind !== "detail" ? `${row.student} \u00b7 ${row.tutor} \u00b7 ${when(row.starts_at)} \u00b7 Room ${row.room_id}` : "";
  context.hidden = !context.textContent;
  $("fields").replaceChildren();
  $("form-error").hidden = true;
  $("submit").hidden = kind === "detail";
  $("submit").textContent = { cancel: "Confirm cancellation", no_show: "Confirm no-show", move: "Save new slot", partner: "Add partner" }[kind] ?? "Save booking";
  $("abandon").textContent = kind === "detail" ? "Close" : "Back";
  if (kind === "new") {
    slotFields({ tutor_id: $("tutor").value, starts_at: suggestedSlot($("date").value) }, true);
    noteField("note", "Notes");
  } else if (kind === "detail") {
    $("fields").append(bookingOverview(row), bookingHistory(row));
    if (row.status === "booked") {
      const actions = el("div", "wide detail-actions");
      actions.append(button("Move booking", () => openEditor("move", row)), button("Cancel booking", () => openEditor("cancel", row)));
      const hasPartner = model.day.bookings.some((b) => b.pair_of === row.id && ["booked", "no_show"].includes(b.status));
      if (!row.pair_of && !hasPartner) actions.append(button("Add partner", () => openEditor("partner", row)));
      if (row.starts_at <= model.catalog.now) actions.append(button("Record no-show", () => openEditor("no_show", row)));
      $("fields").append(actions);
    }
  } else if (kind === "move") {
    slotFields(row, false);
    changeFields(kind);
  } else if (kind === "cancel") {
    $("fields").append(el("p", "wide", "Cancelling frees the slot unless the other student in a pair is still booked."));
    changeFields(kind);
  } else if (kind === "partner") {
    field("Second student", select("student_id", model.catalog.students.filter((s) => s.id !== row.student_id)));
    $("fields").append(el("p", "wide", "The partner shares the same time, room and tutor but counts as a separate booking."));
    noteField("note", "Notes");
  } else if (kind === "no_show") {
    $("fields").append(el("p", "wide", "A no-show still holds the room and counts toward the tutor's daily limit."));
  }
  if (!$("editor").open) $("editor").showModal();
  else {
    $("editor").scrollTop = 0;
    (kind === "detail" ? $("editor-title") : $("fields").querySelector("input, select") ?? $("editor-title")).focus();
  }
}

async function submitEdit(event) {
  event.preventDefault();
  if (model.saving || !model.editing || model.editing.kind === "detail") return;
  const { kind, row } = model.editing;
  const body = Object.fromEntries(new FormData(event.target));
  if (body.minutes !== undefined) body.minutes = Number(body.minutes);
  if (body.notice_at === "") delete body.notice_at;
  const suffix = { partner: "partner", move: "move", cancel: "cancel", no_show: "no-show" };
  const path = kind === "new" ? "/bookings" : `/bookings/${row.id}/${suffix[kind]}`;
  model.saving = true;
  $("submit").disabled = $("abandon").disabled = $("close-editor").disabled = true;
  $("form-error").hidden = true;
  try {
    const saved = await api(path, body);
    $("editor").close();
    const target = dateOf(saved.starts_at);
    if (["new", "move"].includes(kind)) {
      $("search").value = "";
      $("filter").value = "all";
      if ($("tutor").value && $("tutor").value !== saved.tutor_id) $("tutor").value = saved.tutor_id;
    }
    const success = kind === "cancel" ? (saved.charged_as_late ? "Late cancellation recorded. Charge applies." : "Cancellation recorded. No charge.")
      : kind === "no_show" ? `Recorded a no-show for booking #${saved.id}.` : `Saved booking #${saved.id}.`;
    flash(success);
    await loadDay(target, { keepFlash: true });
  } catch (error) {
    $("form-error").textContent = error.message;
    $("form-error").hidden = false;
  } finally {
    model.saving = false;
    $("submit").disabled = $("abandon").disabled = $("close-editor").disabled = false;
  }
}

function stepDay(amount) {
  const date = asDate($("date").value);
  date.setUTCDate(date.getUTCDate() + amount);
  const on = date.toISOString().slice(0, 10);
  if (on >= $("date").min && on <= $("date").max && !on.startsWith("+")) loadDay(on);
}

async function init() {
  try {
    model.catalog = await api("/catalog");
  } catch (error) {
    flash(error.message, true);
    const fallback = el("div", "empty");
    fallback.append(button("Reload schedule", () => location.reload()));
    $("schedule").replaceChildren(fallback);
    $("schedule").setAttribute("aria-busy", "false");
    return;
  }
  for (const tutor of model.catalog.tutors) $("tutor").add(new Option(tutor.name, tutor.id));
  $("clock").textContent = `Da Nang: ${when(model.catalog.now)}`;
  for (const id of ["new", "prev", "next", "date", "today", "search", "tutor", "filter"]) $(id).disabled = false;
  await loadDay(dateOf(model.catalog.now));
}

$("edit-form").addEventListener("submit", submitEdit);
$("editor").addEventListener("cancel", (event) => { if (model.saving) event.preventDefault(); });
$("close-editor").addEventListener("click", () => $("editor").close());
$("abandon").addEventListener("click", () => {
  const { kind, row } = model.editing;
  if (["move", "cancel", "partner", "no_show"].includes(kind)) openEditor("detail", row);
  else $("editor").close();
});
$("new").addEventListener("click", () => openEditor("new"));
$("prev").addEventListener("click", () => stepDay(-1));
$("next").addEventListener("click", () => stepDay(1));
$("today").addEventListener("click", () => loadDay(dateOf(model.catalog.now)));
$("date").addEventListener("change", () => { if ($("date").validity.valid) loadDay($("date").value); });
for (const id of ["search", "tutor", "filter"]) $(id).addEventListener("input", renderSchedule);
$("history").addEventListener("click", () => {
  $("filter").value = $("filter").value === "history" ? "all" : "history";
  renderSchedule();
});
init();
