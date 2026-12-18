"""The players' preferred play times and the times suggested for a series (docs/tournament_revamp_plan.md, "Match scheduler").

A pattern is one week of 15-minute blocks in the player's own time zone: `{"tz": "Europe/Berlin", "slots": [[start, end], ...]}`, minutes from Sunday 00:00
(0 .. 10080), multiples of 15, sorted and merged. It repeats every week. Each account has a default pattern (edited on the profile) and each tournament entrant
can publish one to the tournament (a copy, edited there). Once both players of a series have published theirs, `suggest` turns both into real times (UTC) for
the coming days, in each player's own zone (so a change of daylight saving time moves the hours as the player expects), and proposes the start of every
window in which both are free for at least `need` minutes. Pure functions: no I/O, the clock comes from the caller.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

STEP = 15                                   # minutes of one block
DAY = 24 * 60
WEEK = 7 * DAY
MAX_RANGES = 7 * 48                         # (a checkerboard of single blocks is at most 7 x 48 ranges)
GAME_MINUTES = 60                           # a suggested start leaves both players free for this long (one game of Ark Nova, live)
HORIZON_DAYS = 14                           # how far ahead the suggestions look (or the series' deadline, when it comes earlier)
LIMIT = 8                                   # the suggestions shown
PER_DAY = 2                                 # at most this many on one day (the suggestions spread over the days)


class SlotError(ValueError):
    pass


def zone(name) -> ZoneInfo:
    if not isinstance(name, str) or not name or len(name) > 64:
        raise SlotError("The time zone is missing.")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise SlotError(f"Unknown time zone {name!r}.")


def normalize(raw) -> Optional[dict]:
    """The checked pattern (merged ranges), or None for no pattern. Raises SlotError for anything else."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise SlotError("The play times must be an object {tz, slots}.")
    zone(raw.get("tz"))
    slots = raw.get("slots")
    if not isinstance(slots, list) or len(slots) > MAX_RANGES:
        raise SlotError("The play times must be a list of [start, end] ranges.")
    pairs = []
    for x in slots:
        if not (isinstance(x, (list, tuple)) and len(x) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in x)):
            raise SlotError("Each range must be [start, end] in minutes from Sunday 00:00.")
        a, b = x
        if a % STEP or b % STEP or not 0 <= a < b <= WEEK:
            raise SlotError(f"Each range must lie in the week, on {STEP}-minute blocks.")
        pairs.append((a, b))
    return {"tz": raw["tz"], "slots": [list(p) for p in merge(pairs)]}


def merge(pairs) -> list:
    out = []
    for a, b in sorted(pairs):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _weekday(d: date) -> int:
    return (d.weekday() + 1) % 7                                            # (Sunday = 0, as the table's first column)


def free_utc(pattern: dict, start: datetime, end: datetime) -> list:
    """The pattern's free times between `start` and `end` (aware datetimes) as merged UTC intervals [(from, to)]."""
    tz = zone(pattern["tz"])
    pieces = {}                                                             # weekday -> [(from minute, to minute)] within that day
    for a, b in pattern["slots"]:
        while a < b:
            day, at = divmod(a, DAY)
            upto = min(b, (day + 1) * DAY)
            pieces.setdefault(day, []).append((at, upto - day * DAY))
            a = upto
    out = []
    d, last = start.astimezone(tz).date() - timedelta(days=1), end.astimezone(tz).date() + timedelta(days=1)
    while d <= last:
        for a, b in pieces.get(_weekday(d), ()):
            base = datetime(d.year, d.month, d.day)
            lo = (base + timedelta(minutes=a)).replace(tzinfo=tz).astimezone(timezone.utc)
            hi = (base + timedelta(minutes=b)).replace(tzinfo=tz).astimezone(timezone.utc)
            lo, hi = max(lo, start), min(hi, end)
            if lo < hi:
                out.append((lo, hi))
        d += timedelta(days=1)
    return merge(out)


def overlap(xs: list, ys: list) -> list:
    out, i, j = [], 0, 0
    while i < len(xs) and j < len(ys):
        lo, hi = max(xs[i][0], ys[j][0]), min(xs[i][1], ys[j][1])
        if lo < hi:
            out.append((lo, hi))
        if xs[i][1] < ys[j][1]:
            i += 1
        else:
            j += 1
    return out


def _round_up(t: datetime) -> datetime:
    t = t.replace(second=0, microsecond=0)
    extra = (-t.minute) % STEP
    return t + timedelta(minutes=extra)


def suggest(pa: dict, pb: dict, now: datetime, until: Optional[datetime] = None, need: int = GAME_MINUTES, limit: int = LIMIT) -> list:
    """The times both players are free for at least `need` minutes, from now (rounded up to the next block) to `until` (default HORIZON_DAYS ahead):
    [{"start", "end"}] in ISO UTC, the start of each common window (at most PER_DAY a UTC day), earliest first."""
    start = _round_up(now)
    end = until if until is not None and until > start else start + timedelta(days=HORIZON_DAYS)
    both = [w for w in overlap(free_utc(pa, start, end), free_utc(pb, start, end)) if (w[1] - w[0]) >= timedelta(minutes=need)]
    out, per = [], {}
    for lo, hi in both:
        k = lo.date()
        if per.get(k, 0) >= PER_DAY:
            continue
        per[k] = per.get(k, 0) + 1
        out.append({"start": lo.isoformat(timespec="minutes"), "end": hi.isoformat(timespec="minutes")})
        if len(out) >= limit:
            break
    return out
