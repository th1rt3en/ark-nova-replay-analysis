"""The games played on the site, for the statistics page (`web/site-stats.html`, `GET /api/admin/games`): per day, by type, playground or tournament. The rows are the registry's (`live/registry.py`:
one row per table), the tournament games played on BGA come from the tournament documents. The rows are kept CACHE_SECONDS, so the page's refresh every 30 s costs no query.

A playground game = every live game that is not of a tournament (a lobby or seat links). A game counts on the day it started. A table nobody joined never started and is not here; a game that was
abandoned, cancelled or stopped by an error is counted apart (`stopped`), not as played.
"""
import json
import threading
import time
from collections import Counter
from datetime import datetime, timezone

DAY = 86_400_000
CACHE_SECONDS = 300
MODE_ORDER = ("ark960", "random-mirrored", "original", "free-select", "scavenging", "custom-map")
OLD_NAMES = {"ark360": "ark960"}                                 # (the mode's first name)
PLAYED = ("finished", "conceded", "playing")


def _ms(at) -> int | None:
    if not at:
        return None
    if isinstance(at, (int, float)):
        return int(at)
    d = at if isinstance(at, datetime) else datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    return int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp() * 1000)


def _json(text) -> dict:
    try:
        got = json.loads(text) if text else {}
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def game_of(row: dict) -> dict | None:
    """What the statistics need of one registry row (None: the game never started)."""
    at = _ms(row.get("started_at"))
    if at is None:
        return None
    cfg, result = _json(row.get("config")), _json(row.get("result"))
    options = cfg.get("options") or {}
    mode = "scavenging" if cfg.get("scavenge") else str(options.get("game_mode") or "original")
    mode = OLD_NAMES.get(mode, mode)
    tour, status = cfg.get("tournament") or None, row.get("status")
    turns = result.get("turns")
    return {"at": at, "status": status, "mode": mode if mode in MODE_ORDER else "other", "tournament": (str(tour.get("tournament_id") or ""), tour.get("tournament_name") or "") if tour else None,
            "rated": bool(cfg.get("rated")), "marine_worlds": bool(row.get("marine_worlds")), "names": list(row.get("player_names") or []),
            "overtime": result.get("reason") in ("overtime", "timeout"), "turns": turns // 2 if status == "finished" and isinstance(turns, int) else None}


def bga_games(docs) -> tuple[list, dict]:
    """(the tournament games played on BGA and reported here, {tournament id: its name now}); not the archived circuits, which were never played through this site."""
    games, names = [], {}
    if docs is None:
        return games, names
    for t, _ in docs.list("tournament", limit=5000):
        if t.get("archived"):
            continue
        names[t["id"]] = t.get("name") or t["id"]
        for m, _ in docs.list("match", tournament_id=t["id"], status="finished", limit=5000):
            r = m.get("result") or {}
            at = _ms(r.get("ended_at") or r.get("recorded_at"))
            if r.get("venue") == "bga" and at is not None:
                games.append({"at": at, "tournament": t["id"]})
    return games, names


def summarize(games: list, bga: list, names: dict, days: int, tz: int, now: int) -> dict:
    """The answer of the route. `tz`: minutes from UTC; `day` = the number of the viewer's day since 1970, as in the statistics of the replays."""
    off = tz * 60_000
    day = lambda at: (at + off) // DAY                           # noqa: E731
    first = day(now) - days + 1
    labels = _labels()

    def totals(rows):
        played = [g for g in rows if g["status"] in PLAYED]
        return {"played": len(played), "finished": sum(g["status"] == "finished" for g in played), "conceded": sum(g["status"] == "conceded" and not g["overtime"] for g in played),
                "overtime": sum(g["status"] == "conceded" and g["overtime"] for g in played), "running": sum(g["status"] == "playing" for g in played),
                "stopped": len(rows) - len(played), "rated": sum(g["rated"] for g in played), "players": len({n for g in played for n in g["names"]})}

    def split(rows):
        return [g for g in rows if g["tournament"] is None], [g for g in rows if g["tournament"] is not None]

    here = [g for g in games if day(g["at"]) >= first]
    away = [g for g in bga if day(g["at"]) >= first]
    played = [g for g in here if g["status"] in PLAYED]
    per_day: dict = {}

    def slot(at):
        return per_day.setdefault(day(at), {"day": day(at), "playground": Counter(), "tournament": 0, "bga": 0, "names": set()})

    for g in played:
        s = slot(g["at"])
        s["names"].update(g["names"])
        if g["tournament"] is None:
            s["playground"][g["mode"]] += 1
        else:
            s["tournament"] += 1
    for g in away:
        slot(g["at"])["bga"] += 1

    modes = []
    for mode in (*MODE_ORDER, "other"):
        rows = [g for g in played if g["mode"] == mode]
        if not rows:
            continue
        turns = [g["turns"] for g in rows if g["turns"]]
        modes.append({"id": mode, "label": labels.get(mode, mode), "playground": sum(g["tournament"] is None for g in rows), "tournament": sum(g["tournament"] is not None for g in rows),
                      "rated": sum(g["rated"] for g in rows), "marine_worlds": sum(g["marine_worlds"] for g in rows), "avg_turns": round(sum(turns) / len(turns), 1) if turns else None})
    tours: dict = {}
    for tid, name, key in [(*g["tournament"], "here") for g in played if g["tournament"]] + [(g["tournament"], "", "bga") for g in away]:
        t = tours.setdefault(tid, {"id": tid, "name": names.get(tid) or name or tid or "Single matches", "here": 0, "bga": 0})
        t[key] += 1
    top = Counter(n for g in played for n in g["names"])
    in_tournament = Counter(n for g in played if g["tournament"] for n in g["names"])
    all_play, all_tour = split(games)
    play, tour = split(here)
    return {"now": now, "days": days, "tz_min": tz, "first_at": min((g["at"] for g in [*games, *bga]), default=None),
            "range": {"playground": totals(play), "tournament": totals(tour), "bga": len(away), "players": len(top)},
            "all_time": {"playground": totals(all_play), "tournament": totals(all_tour), "bga": len(bga)},
            "per_day": [{**{k: v for k, v in s.items() if k != "names"}, "playground": dict(s["playground"]), "players": len(s["names"])} for _, s in sorted(per_day.items())],
            "modes": modes, "tournaments": sorted(tours.values(), key=lambda t: (-(t["here"] + t["bga"]), t["name"])),
            "top_players": [{"name": n, "games": c, "tournament": in_tournament[n]} for n, c in sorted(top.items(), key=lambda x: (-x[1], x[0].lower()))[:10]]}


def _labels() -> dict:
    from ark_nova.live.service import GAME_MODES
    return {**{k: v[0] for k, v in GAME_MODES.items()}, "other": "Other"}


class SiteGames:
    def __init__(self, registry=None, docs=None, clock=time.time):
        self.registry, self.docs, self.clock = registry, docs, clock
        self._lock = threading.Lock()
        self._kept: tuple | None = None                          # (until, read at, games, bga, names)

    def stats(self, days: int = 30, tz: int = 0) -> dict:
        now = self.clock()
        with self._lock:                                         # (one reader at a time: two pages opened at once make one query)
            if self._kept is None or now >= self._kept[0]:
                games = [g for g in map(game_of, self.registry.started() if self.registry is not None else []) if g]
                self._kept = (now + CACHE_SECONDS, int(now * 1000), games, *bga_games(self.docs))
            _, read_at, games, bga, names = self._kept
        return {**summarize(games, bga, names, days, tz, int(now * 1000)), "read_at": read_at}
