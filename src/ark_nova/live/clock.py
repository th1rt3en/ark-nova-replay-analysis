"""The time control of a live game: one clock per seat, set when the table is made.

A clock starts at `start` seconds and has no maximum: time that is not used stays. At the start of each turn (after the opponent has confirmed theirs) the player whose turn it is gets
`increment` seconds on top of what is left (9:50 + 30 s = 10:20). While a player has something to decide their clock runs; when both have (the setup, the discards of a break or of the endgame) both
clocks run. A clock can go below zero and the increment brings it back up; while a player's clock is not above zero the opponent may end the game and win on overtime
(`LiveService.timeout`, a button of the game menu).

There are two kinds of clocks with the same rules: real-time (minutes and seconds) and turn-based, like correspondence chess (`turn_based`: hours to days to start with, up to a day per
turn; the players need not be on the page at the same time). They differ only in their limits here, in how the pages write the time and in the rules of their lobbies (`live/lobbies.py`).

The state is a dict kept in the keeper's config (`clock`), in milliseconds, and is only ever changed by the functions here:
`{"mode", "speed", "start", "increment", "remaining": [ms, ms], "running": [bool, bool], "at": ms of the last change (None before the game starts), "turn_key": [turn, seat]}`.
"""
import copy

NONE = "none"                    # a time control of no clocks (an untimed game: `LiveService.create` makes the table without `clock`)
PRESETS = {"slow": (15 * 60, 40), "normal": (10 * 60, 30), "fast": (5 * 60, 20)}          # speed -> (starting clock, increment) in seconds
DEFAULT_SPEED = "normal"
START_RANGE = (3 * 60, 60 * 60)                                                             # the fine-grained settings, in seconds
INCREMENT_RANGE = (0, 120)
TURN_START_RANGE = (6 * 3600, 14 * 86400)                                                    # the same for a turn-based game: 6 hours to 14 days
TURN_INCREMENT_RANGE = (0, 24 * 3600)
LOBBY_RANGES = {"start": (5 * 60, 60 * 60), "increment": (0, 90), "turn_start": (6 * 3600, 7 * 86400), "turn_increment": (0, 6 * 3600)}     # narrower for a new table of the Adventure Playground (the time panel, `check_lobby`); the ranges above hold for tournaments, tables by link and games that exist


class ClockError(ValueError):
    pass


def options() -> dict:
    """What the lobby offers: the presets and the limits of the fine-grained control."""
    return {"default": DEFAULT_SPEED, "presets": [{"id": k, "start": s, "increment": i} for k, (s, i) in PRESETS.items()],
            "start_range": list(LOBBY_RANGES["start"]), "increment_range": list(LOBBY_RANGES["increment"]),
            "turn": {"start_range": list(LOBBY_RANGES["turn_start"]), "increment_range": list(LOBBY_RANGES["turn_increment"])}}


def check_lobby(start: int, increment: int) -> None:
    """The limits of a new table of the Adventure Playground (seconds, already checked by `create`): raises ClockError outside them."""
    turn = turn_based({"start": start})
    (lo, hi), (ilo, ihi) = (LOBBY_RANGES["turn_start"], LOBBY_RANGES["turn_increment"]) if turn else (LOBBY_RANGES["start"], LOBBY_RANGES["increment"])
    if not lo <= start <= hi:
        raise ClockError(f"the starting clock must be {lo // 3600} hours to {hi // 86400} days" if turn else f"the starting clock must be {lo // 60} to {hi // 60} minutes")
    if not ilo <= increment <= ihi:
        raise ClockError(f"the increment must be {ilo} to {ihi // 3600} hours" if turn else f"the increment must be {ilo} to {ihi} seconds")


def turn_based(spec) -> bool:
    """Is this time control ({"start", "increment"} in seconds; a speed or None is real-time) a turn-based one?"""
    return isinstance(spec, dict) and isinstance(spec.get("start"), (int, float)) and spec["start"] >= TURN_START_RANGE[0]


def of_days(clock: dict | None) -> bool:
    """Is this clock of a game (`create`, ms) the one of a turn-based game?"""
    return bool(clock) and clock["start"] >= TURN_START_RANGE[0] * 1000


def create(spec: dict | None) -> dict:
    """The clock for a time control: `None` = the default speed, `{"speed": "slow"}`, or `{"start": seconds, "increment": seconds}` for the fine-grained one."""
    spec = spec or {}
    if not isinstance(spec, dict):
        raise ClockError("the time control must be an object")
    if "start" in spec or "increment" in spec:
        try:
            start, inc = int(spec["start"]), int(spec["increment"])
        except (KeyError, TypeError, ValueError):
            raise ClockError("send both the starting clock and the increment, in seconds")
        if turn_based({"start": start}):
            if start > TURN_START_RANGE[1]:
                raise ClockError(f"the starting clock of a turn-based game must be {TURN_START_RANGE[0] // 3600} hours to {TURN_START_RANGE[1] // 86400} days")
            if not TURN_INCREMENT_RANGE[0] <= inc <= TURN_INCREMENT_RANGE[1]:
                raise ClockError(f"the increment of a turn-based game must be {TURN_INCREMENT_RANGE[0]} to {TURN_INCREMENT_RANGE[1] // 3600} hours")
        elif not START_RANGE[0] <= start <= START_RANGE[1]:
            raise ClockError(f"the starting clock must be {START_RANGE[0] // 60} to {START_RANGE[1] // 60} minutes")
        elif not INCREMENT_RANGE[0] <= inc <= INCREMENT_RANGE[1]:
            raise ClockError(f"the increment must be {INCREMENT_RANGE[0]} to {INCREMENT_RANGE[1]} seconds")
        mode, speed = "custom", None
    else:
        speed = spec.get("speed") or DEFAULT_SPEED
        if speed not in PRESETS:
            raise ClockError(f"the speed must be one of {list(PRESETS)}")
        (start, inc), mode = PRESETS[speed], "simple"
    return {"mode": mode, "speed": speed, "start": start * 1000, "increment": inc * 1000, "remaining": [start * 1000, start * 1000], "running": [False, False], "at": None, "turn_key": None}


def settle(clock: dict, now: int) -> dict:
    """A copy of the clock with the time since the last change taken off the clocks that run (it can go below zero: that is how a flag is seen)."""
    c = copy.deepcopy(clock)
    if c.get("at") is not None:
        spent = max(0, now - c["at"])
        for seat in (0, 1):
            if c["running"][seat]:
                c["remaining"][seat] -= spent
    c["at"] = now
    return c


def advance(clock: dict, now: int, to_act: list, turn_key: list | None, over: bool) -> dict:
    """After a move (or the start of the game): settle the clocks, give the increment when a new turn has begun, and set who runs now."""
    c = settle(clock, now)
    if over:
        c["running"] = [False, False]
        return c
    if turn_key is not None and turn_key != c.get("turn_key"):
        seat = turn_key[1]
        c["remaining"][seat] += c["increment"]
        c["turn_key"] = list(turn_key)
    c["running"] = [False, False] if c.get("halted") else [s in to_act for s in (0, 1)]          # (stopped by the players: nothing runs, the moves go on)
    return c


def overtime(clock: dict, now: int, seat: int) -> bool:
    """Is the clock of `seat` at zero or below (it may be stopped: a negative clock stays negative until the increment)?"""
    return settle(clock, now)["remaining"][seat] <= 0


def view(clock: dict, now: int) -> dict:
    """What a page needs to draw the clocks: the time left at `at` and who runs, the server's `now` to correct the page's own clock."""
    return {"mode": clock["mode"], "speed": clock["speed"], "start": clock["start"], "increment": clock["increment"], "remaining": list(clock["remaining"]),
            "running": list(clock["running"]), "at": clock["at"] if clock["at"] is not None else now, "now": now, "halted": bool(clock.get("halted"))}


# ---- an admin's tools for a tournament game (docs/admin_games_plan.md) ----
def pause(clock: dict, now: int) -> dict:
    """The clocks stop where they are: nothing runs until `resume` (the moves are refused meanwhile, `LiveService.admin_pause`)."""
    c = settle(clock, now)
    c["running"] = [False, False]
    c["paused"] = True
    return c


def resume(clock: dict, now: int, to_act: list) -> dict:
    """The clocks of the players who must decide now run again from the time they had (no time was taken while paused)."""
    c = settle(clock, now)
    c.pop("paused", None)
    c["running"] = [False, False] if c.get("halted") else [s in to_act for s in (0, 1)]          # (stopped by the players before the pause: it stays stopped until they resume it)
    return c


def set_max(clock: dict, now: int, seats: list) -> dict:
    """The clocks of `seats` get at least the starting time back (an admin's reset); a player who has saved up more keeps it, the others keep theirs."""
    c = settle(clock, now)
    for seat in seats:
        c["remaining"][seat] = max(c["remaining"][seat], c["start"])
    return c


# ---- the thinking time of every live game (with or without a time control): the time each seat had a decision to make ----
# `{"ms": [ms, ms], "running": [bool, bool], "at": ms of the last change}` in the keeper's config (`think`), advanced with every move like the clocks
# (live/service.py `_commit_memo`); the study of an Ark960 map does not count. The results table shows it (web/js/results.js, "Thinking time").

def think_advance(think: dict | None, now: int, to_act: list, over: bool) -> dict:
    t = copy.deepcopy(think) if think else {"ms": [0, 0], "running": [False, False], "at": None}
    if t.get("at") is not None:
        spent = max(0, now - t["at"])
        for seat in (0, 1):
            if t["running"][seat]:
                t["ms"][seat] += spent
    t["at"] = now
    t["running"] = [False, False] if over else [s in to_act for s in (0, 1)]
    return t


def think_seconds(think: dict | None) -> list:
    """The thinking time of both seats in seconds (None: not measured, a game started before it was kept)."""
    return [round(ms / 1000) for ms in think["ms"]] if think else [None, None]


# ---- the players' own stop (owner 2026-12-20): both players confirm, then no clock runs until either of them resumes; the moves are not refused (unlike an admin's pause) ----
def halt(clock: dict, now: int) -> dict:
    """The clocks stop where they are and stay stopped through the moves that follow, until `unhalt`."""
    c = settle(clock, now)
    c["running"] = [False, False]
    c["halted"] = True
    return c


def unhalt(clock: dict, now: int, to_act: list) -> dict:
    """The clocks of the players who must decide now run again from the time they had."""
    c = settle(clock, now)
    c.pop("halted", None)
    c["running"] = [s in to_act for s in (0, 1)]
    return c
