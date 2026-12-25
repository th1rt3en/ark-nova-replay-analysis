// [module] How a time control is written: real-time ("10 min + 30 s") and turn-based ("3 days + 6 h", "18 h + 45 min", like correspondence chess: live/clock.py `turn_based`). Used by the Adventure
// Playground (lobbies.js, timepanel.js), the lobby page (lobby.js) and the clocks of the play page (play.js).
export const TURN_START = 6 * 3600;                                               // (seconds: a clock that starts with this much or more is a turn-based one, `TURN_START_RANGE` of live/clock.py)
const PRESETS = { fast: [300, 20], normal: [600, 30], slow: [900, 40] };
export const clockSeconds = (t) => (t.speed ? PRESETS[t.speed] || PRESETS.normal : [t.start, t.increment]);          // -> [start, increment] in seconds
export const isTurnBased = (t) => !!t && clockSeconds(t)[0] >= TURN_START;
export const daysHours = (hours) => { const d = Math.floor(hours / 24), h = hours % 24; return [d ? `${d} ${d === 1 ? 'day' : 'days'}` : '', h || !d ? `${h} h` : ''].filter(Boolean).join(' '); };
const hoursMinutes = (s) => { const h = Math.floor(s / 3600), m = Math.round(s % 3600 / 60); return [h ? `${h} h` : '', m || !h ? `${m} min` : ''].filter(Boolean).join(' '); };          // (an increment)
export function clockLabel(t) {
  if (!t) return '';
  const [start, inc] = clockSeconds(t);
  return start >= TURN_START ? `${daysHours(start / 3600)} + ${hoursMinutes(inc)}` : `${start / 60} min + ${inc} s`;
}
/** The time left on a turn-based clock: "3d 5h", "5h 12m", and from the last hour on "12:05" like any clock (`s` whole seconds). */
export function longTime(s) {
  const d = Math.floor(s / 86400), h = Math.floor(s / 3600) % 24, m = Math.floor(s / 60) % 60;
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}:${String(s % 60).padStart(2, '0')}`;
}
