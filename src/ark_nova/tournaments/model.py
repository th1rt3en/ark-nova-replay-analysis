"""The shapes of the revamped tournaments (docs/tournament_revamp_plan.md sections 2-4): series formats, stages, rounds and slots. Pure checks, no store: `service.py` uses them.

- A series format (`spec`) is {"games": n, "win_at": w | None, "scoring": "series" | "per_game", "head_start": {"slot": "a" | "b", "wins": k} | None}. "Bo3" and the other old names
  still work. `win_at` None = every game is played (Bo2, `per_game`: each game counts in the standings). A head start is only for finals (plan section 4): the series starts k-0 and
  plays at most games - k games.
- A stage {"type", "name", "config", "settings", "rounds": [{"no", "name", "opens_at", "deadline", "settings"}]}. A `manual` stage gets its series by hand, the other types
  are drawn (`brackets.py`; the playoff, determination and tiebreak stages from the standings of a stage before, `standings.py`).
- A slot of a series is an entrant ({"entrant": "TE4"} or an account) or a place still to be decided: {"from": "TS12", "take": "winner" | "loser"} or {"bye": true}.
"""
from datetime import datetime, timezone
from typing import Optional

from ark_nova.tournaments import brackets

OLD_FORMATS = {"Bo1": (1, 1), "Bo2": (2, None), "Bo3": (3, 2), "Bo5": (5, 3), "Bo7": (7, 4)}          # the names of the first system: (games, wins needed)
MAX_GAMES = 9
STAGE_TYPES = ("manual", "round_robin", "league", "single_elim", "double_elim", "playoff", "determination", "tiebreak")
BUILT_STAGE_TYPES = STAGE_TYPES
FINAL_STAGE_TYPES = ("manual", "single_elim", "double_elim", "playoff", "determination", "tiebreak")      # (a head start is refused in a group or league stage)
MAX_ROUNDS = 64
MAX_NAME = 80


class ModelError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def series_spec(fmt) -> dict:
    """A series format: an old name ("Bo3") or {games, win_at, scoring, head_start}. Raises ModelError."""
    if isinstance(fmt, str):
        if fmt not in OLD_FORMATS:
            raise ModelError("bad_format", f"The format is one of {', '.join(OLD_FORMATS)} or {{games, win_at, scoring, head_start}}.")
        games, need = OLD_FORMATS[fmt]
        return {"games": games, "win_at": need, "scoring": "per_game" if need is None else "series", "head_start": None}
    if not isinstance(fmt, dict):
        raise ModelError("bad_format", "Give the series format.")
    games = fmt.get("games")
    if not isinstance(games, int) or isinstance(games, bool) or not 1 <= games <= MAX_GAMES:
        raise ModelError("bad_format", f"A series has 1 to {MAX_GAMES} games.")
    win_at = fmt.get("win_at", games // 2 + 1)
    if win_at is not None and (not isinstance(win_at, int) or isinstance(win_at, bool) or not 1 <= win_at <= games or 2 * win_at <= games):
        raise ModelError("bad_format", "win_at is the wins that decide the series (more than half of the games), or null: every game is played.")
    scoring = fmt.get("scoring") or ("per_game" if win_at is None else "series")
    if scoring not in ("series", "per_game"):
        raise ModelError("bad_format", "scoring is series or per_game.")
    if win_at is None and scoring != "per_game":
        raise ModelError("bad_format", "A series that plays every game scores per game.")
    hs = fmt.get("head_start")
    if hs:
        if win_at is None:
            raise ModelError("bad_format", "A head start needs a series decided by wins.")
        if not isinstance(hs, dict) or hs.get("slot") not in ("a", "b") or not isinstance(hs.get("wins"), int) or not 1 <= hs["wins"] < win_at:
            raise ModelError("bad_format", "head_start is {slot: a | b, wins: 1 .. win_at - 1}.")
        hs = {"slot": hs["slot"], "wins": hs["wins"]}
    return {"games": games, "win_at": win_at, "scoring": scoring, "head_start": hs or None}


def spec_of(series: dict) -> dict:
    """The format of a stored series (a series of the first system has only the name)."""
    return series.get("spec") or series_spec(series["format"])


def format_label(spec: dict) -> str:
    base = f"Bo{spec['games']}"
    hs = spec.get("head_start")
    return base + (f", {hs['wins']}-0 head start for {hs['slot'].upper()}" if hs else "")


def games_to_play(spec: dict) -> int:
    """The most games a series can need (a head start shortens it)."""
    hs = spec.get("head_start")
    return spec["games"] - (hs["wins"] if hs else 0)


def start_score(spec: dict) -> dict:
    hs = spec.get("head_start")
    score = {"a": 0, "b": 0}
    if hs:
        score[hs["slot"]] = hs["wins"]
    return score


def decided(spec: dict, score: dict, played: int) -> bool:
    need = spec.get("win_at")
    return (need is not None and max(score.values()) >= need) or played >= games_to_play(spec)


def _text(v, field: str, required: bool = False) -> str:
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise ModelError("bad_" + field, f"Give the {field}.")
        return ""
    if not isinstance(v, str) or len(v.strip()) > MAX_NAME:
        raise ModelError("bad_" + field, f"The {field} is text of at most {MAX_NAME} characters.")
    return v.strip()


def iso_time(v, field: str = "time") -> Optional[str]:
    """A time from a page: ISO 8601 with its zone, stored in UTC (minutes); None / "" = no time."""
    if v in (None, ""):
        return None
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise ModelError("bad_" + field, f"The {field} must be ISO 8601 with a time zone.")
    if t.tzinfo is None:
        raise ModelError("bad_" + field, f"The {field} must carry its time zone.")
    return t.astimezone(timezone.utc).isoformat(timespec="minutes")


def check_rounds(raw, check_settings) -> list:
    """The rounds of a stage: [{name?, opens_at?, deadline?, settings?}] -> numbered from 1."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_ROUNDS:
        raise ModelError("bad_rounds", f"rounds is a list of at most {MAX_ROUNDS} rounds.")
    out = []
    for n, r in enumerate(raw, 1):
        if not isinstance(r, dict):
            raise ModelError("bad_rounds", "Each round is {name, opens_at, deadline, settings}.")
        rd = {"no": n, "name": _text(r.get("name"), "round name") or f"Round {n}", "opens_at": iso_time(r.get("opens_at"), "opening time"),
              "deadline": iso_time(r.get("deadline"), "deadline"), "settings": check_settings(r.get("settings"))}
        if rd["opens_at"] and rd["deadline"] and rd["deadline"] <= rd["opens_at"]:
            raise ModelError("bad_rounds", f"The deadline of {rd['name']} is before it opens.")
        out.append(rd)
    return out


def check_stage(raw, check_settings) -> dict:
    """A new stage from the admin page."""
    if not isinstance(raw, dict):
        raise ModelError("bad_stage", "Give the stage: {type, name, config, settings, rounds}.")
    kind = raw.get("type") or "manual"
    if kind not in STAGE_TYPES:
        raise ModelError("bad_stage", f"The stage type is one of {', '.join(STAGE_TYPES)}.")
    if kind not in BUILT_STAGE_TYPES:
        raise ModelError("not_built", f"Stages of the type {kind} are not built yet (docs/tournament_revamp_plan.md, work package T3): use a manual stage.")
    config = raw.get("config") or {}
    if not isinstance(config, dict):
        raise ModelError("bad_stage", "config is an object.")
    if kind in brackets.TYPES:
        try:
            config = brackets.check_config(kind, config, series_spec)
        except brackets.DrawError as e:
            raise ModelError(e.code, e.message) from None
    if isinstance(config.get("games"), dict):                                 # (the settings of game n of every series of the stage; marine_worlds may be "coin")
        games = {}
        for n, v in config["games"].items():
            if not str(n).isdigit() or not 1 <= int(n) <= MAX_GAMES:
                raise ModelError("bad_stage", f"games is {{\"1\": settings, ...}} for games 1 to {MAX_GAMES}.")
            games[str(int(n))] = check_settings(v, allow_coin=True)
        config = {**config, "games": games}
    elif config.get("games") is not None:
        raise ModelError("bad_stage", 'games is {"1": settings, ...}.')
    return {"type": kind, "name": _text(raw.get("name"), "stage name", True), "config": config, "settings": check_settings(raw.get("settings")),
            "rounds": check_rounds(raw.get("rounds"), check_settings)}


def check_slot(raw):
    """A slot that is not an account: {"from": "TS12", "take": "winner" | "loser"} or {"bye": true}; None when `raw` is an account (a name or an id)."""
    if isinstance(raw, dict):
        if raw.get("bye") is True:
            return {"bye": True}
        if isinstance(raw.get("from"), str) and raw["from"].startswith("TS") and raw.get("take", "winner") in ("winner", "loser"):
            return {"from": raw["from"], "take": raw.get("take", "winner")}
        raise ModelError("bad_slot", 'A slot is a player, {"from": "TS12", "take": "winner" | "loser"} or {"bye": true}.')
    return None


MAX_CAP = 1024


def check_registration(raw) -> Optional[dict]:
    """How players sign up (plan section 11): {opens_at, closes_at, cap, check_in: {opens_at, closes_at} | None}; None = no sign-up (the admin adds the entrants).
    A missing opening = open now, a missing closing = open until an admin closes it. With a check-in, a player who signed up is only an entrant once they checked in."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ModelError("bad_registration", "registration is {opens_at, closes_at, cap, check_in} or null.")
    out = {"opens_at": iso_time(raw.get("opens_at"), "registration opening"), "closes_at": iso_time(raw.get("closes_at"), "registration closing"), "cap": raw.get("cap"), "check_in": None}
    if out["opens_at"] and out["closes_at"] and out["closes_at"] <= out["opens_at"]:
        raise ModelError("bad_registration", "The registration closes before it opens.")
    if out["cap"] is not None and (not isinstance(out["cap"], int) or isinstance(out["cap"], bool) or not 2 <= out["cap"] <= MAX_CAP):
        raise ModelError("bad_registration", f"The cap is a number of players from 2 to {MAX_CAP}, or null: no cap.")
    ci = raw.get("check_in")
    if ci:
        if not isinstance(ci, dict):
            raise ModelError("bad_registration", "check_in is {opens_at, closes_at}.")
        c = {"opens_at": iso_time(ci.get("opens_at"), "check-in opening"), "closes_at": iso_time(ci.get("closes_at"), "check-in closing")}
        if not c["opens_at"] or not c["closes_at"] or c["closes_at"] <= c["opens_at"]:
            raise ModelError("bad_registration", "The check-in needs an opening and a later closing.")
        out["check_in"] = c
    return out


def window_state(opens_at: Optional[str], closes_at: Optional[str], now_iso: str) -> str:
    """"not_open" | "open" | "closed" for a window of UTC ISO times (minutes; the strings compare in time order)."""
    now = now_iso[:16]
    if opens_at and now < opens_at[:16]:
        return "not_open"
    if closes_at and now >= closes_at[:16]:
        return "closed"
    return "open"
