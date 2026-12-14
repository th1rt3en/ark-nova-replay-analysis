// [module] A time stored in UTC, written in the reader's own time zone and locale with the zone's name ("Sat 19 Dec, 20:00 CET"): the tournament match times (docs/casting_plan.md 4.2).
export function localTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short' }).format(d);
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
