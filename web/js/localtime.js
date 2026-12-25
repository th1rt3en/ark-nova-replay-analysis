// [module] Every time the site shows is in the reader's own time zone and locale (owner 2026-12-17, docs/tournament_revamp_plan.md section 8): the server stores and sends UTC
// (ISO 8601 or epoch ms) and never writes a time into a sentence; the pages format it here and nowhere else.

/** A time with the date and the zone's name ("Sat 19 Dec 2026, 20:00 CET"). */
export function localTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short' }).format(d);
}

/** A short time for tables ("19/12/2026, 20:00"), the full one with the zone in `title` (see `timeCell`). */
export function localShort(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return new Intl.DateTimeFormat(undefined, { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(d);
}

/** The day and the time without the year ("19 Dec, 20:00"), for the cards and the steps of a tournament. */
export function localDayTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(d);
}

/** The local date of a time ("19 Dec 2026"). */
export function localDate(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' }).format(d);
}

/** A <time> element: the short local time, the full one (with the zone) and the UTC time as its tooltip. */
export function timeCell(iso) {
  const t = document.createElement('time');
  if (!iso) return t;
  t.dateTime = String(iso);
  t.textContent = localShort(iso);
  const d = new Date(iso);
  if (!Number.isNaN(d.getTime())) t.title = localTime(iso) + ' · ' + d.toISOString().replace('T', ' ').slice(0, 16) + ' UTC';
  return t;
}

/** The value of an <input type="datetime-local"> (the reader's local time) as ISO 8601 with the zone's offset, for the server. */
export function fromLocalInput(value) {
  if (!value) return null;
  const d = new Date(value);                                       // (a datetime-local value without a zone is read as local time)
  if (Number.isNaN(d.getTime())) return null;
  return d.toISOString();
}

/** A UTC time as the value of an <input type="datetime-local"> in the reader's zone. */
export function toLocalInput(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
