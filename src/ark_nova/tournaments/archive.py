"""Tournaments played on BGA before the site, read from the organizers' sheets (`scripts/import_tournament_archive.py` parses them): Emu Cup (seasons), Ostrich Owlympics
(months, with a yearly summary) and Snark Nova (seasons). Each edition becomes a finished, read-only tournament (`archived`) whose games are BGA tables (`venue: "bga"`,
bgaplay.py): its stages, series and games are written as documents at once (`build` -> `write`), no rating changes, and the players are BGA player ids (an account
made with that BGA id gets the history; the names of the others come from the tournament's `players`).

The parsed form (one edition): {key, circuit, edition, season | year + month, source, players: {bga id: name}, aliases, stages: [{name, kind: league | swiss | groups |
gauntlet | knockout, series: [{code, a, b, ids: [bga id | None, ...], group, ctx: {Round | Matchday | ...: label}, games: [{table, score: [a, b], winner: 0 | 1 | None,
tiebreak, map | maps: [a, b], turns, first}], score: [a, b], recorded_score, notes, bans}]}]}.
"""
import re
from collections import Counter
from typing import Optional

from ark_nova.tournaments import model

CIRCUITS = {"Emu Cup": "season", "Ostrich Owlympics": "month", "Snark Nova": "season"}       # (how the editions go: by season, or by month with a yearly summary)
SINGLE_ELIM_ROUND = re.compile(r"^(R(o)?\d{1,3}|QF|SF|F|Grand\s+Emu\s+Final)$", re.I)        # (a double elimination's "W - R1" / "L - SF" stays a list of rounds)
TIEBREAK_ROUND = re.compile(r"^(T|P|D|Deter-?\s*mination|Tiebreak.*)$", re.I)
BY = "archive"


def _round_of(s: dict) -> str:
    c = s.get("ctx") or {}
    for k in ("Round", "Matchday", "Match", "Flock", "Phase"):
        if c.get(k):
            v = str(c[k]).strip()
            return re.sub(r"\s+", " ", v[:-2] if re.fullmatch(r"\d+\.0", v) else v)
    return ""


def _round_name(label: str, kind: str) -> str:
    if label.isdigit():
        return f"Matchday {label}"
    return {"T": "Tiebreaks", "P": "Playoffs", "D": "Determination", "Deter- mination": "Determination", "Determination": "Determination", "F": "Final", "SF": "Semi-finals",
            "QF": "Quarter-finals", "MD1": "Matchday 1", "MD2": "Matchday 2", "MD3": "Matchday 3", "MD4": "Matchday 4"}.get(label, label)


def _pid(s: dict, i: int) -> str:
    return s["ids"][i] or ("name:" + (s["a"], s["b"])[i])


def _spec(series: list, per_game: bool) -> dict:
    """The format of a round: the most games a series of it played (a walkover's recorded score counts too); Bo2 and the other even ones score per game."""
    most = max([max(len(s["games"]), sum(s.get("recorded_score") or s["score"])) for s in series] or [1]) or 1
    if per_game:
        return model.series_spec({"games": max(most, 1), "win_at": None, "scoring": "per_game"})
    n = most if most % 2 else most + 1
    return model.series_spec({"games": n, "win_at": n // 2 + 1, "scoring": "series"})


def plan(ed: dict) -> list[dict]:
    """The stages of an edition as they are written: [{name, type, rounds: [label], groups?, per_game, series}], the tiebreak rounds of a table stage in a stage of their own."""
    out = []
    for st in ed["stages"]:
        series = [s for s in st["series"] if s.get("a") and s.get("b")]
        if not series:
            continue
        kind = st["kind"]
        if kind in ("league", "swiss", "groups"):
            main = [s for s in series if not TIEBREAK_ROUND.match(_round_of(s))]
            extra = [s for s in series if TIEBREAK_ROUND.match(_round_of(s))]
            groups = None
            if kind == "groups":
                groups = {}
                for s in main:
                    for i in (0, 1):
                        groups.setdefault(s.get("group") or "", [])
                        if _pid(s, i) not in groups[s.get("group") or ""]:
                            groups[s.get("group") or ""].append(_pid(s, i))
            two = all(len(s["games"]) <= 2 for s in main) and any(len(s["games"]) == 2 for s in main)
            out.append({"name": st["name"], "type": "round_robin" if kind == "groups" else "league", "series": main, "groups": groups, "per_game": kind != "groups" or two})
            if extra:
                out.append({"name": f"{st['name']}: tiebreaks", "type": "manual", "series": extra, "groups": None, "per_game": False})
        elif kind == "knockout" and all(SINGLE_ELIM_ROUND.match(_round_of(s)) for s in series):
            out.append({"name": st["name"], "type": "single_elim", "series": series, "groups": None, "per_game": False})
        else:
            out.append({"name": st["name"], "type": "manual", "series": series, "groups": None, "per_game": False, "by_group": kind == "gauntlet"})
    for p in out:
        p["rounds"] = list(dict.fromkeys(label(p, s) for s in p["series"]))
    return out


def label(p: dict, s: dict) -> str:
    """The round of a series: the gauntlet's rounds are its groups (flocks)."""
    return (s.get("group") or _round_of(s)) if p.get("by_group") else _round_of(s)


def edition_name(ed: dict) -> str:
    return f"{ed['circuit']} {ed['edition']}"


def build(ed: dict, ids, at: str) -> list[tuple[str, str, dict]]:
    """The documents of one edition: [(kind, id, doc)]. `ids(kind, n)` hands out n new ids of a kind (the store's counter)."""
    stages = plan(ed)
    n_series = sum(len(p["series"]) for p in stages)
    n_games = sum(max(len(s["games"]), 0) for p in stages for s in p["series"])
    players = dict(ed.get("players") or {})
    for p in stages:
        for s in p["series"]:
            for i in (0, 1):
                players.setdefault(_pid(s, i), (s["a"], s["b"])[i])
    tid = ids("tournament", 1)[0]
    stage_ids = ids("stage", len(stages))
    series_ids = iter(ids("series", n_series))
    match_ids = iter(ids("match", n_games))
    entrant_ids = iter(ids("entrant", len(players)))
    name = edition_name(ed)
    circuit = {"name": ed["circuit"], "edition": ed["edition"], **{k: ed[k] for k in ("season", "year", "month") if ed.get(k) is not None}}
    docs = []
    final = next((i for i, p in enumerate(stages) if "Perception" in p["name"]), None)          # (Emu Cup: the upper bracket ends in the Grand Emu Final)
    final = len(stages) - 1 if final is None else final
    t = {"id": tid, "name": name, "circuit": circuit, "archived": {"source": ed.get("source"), "key": ed["key"], "imported_at": at, "aliases": ed.get("aliases") or {},
                                                                   "final_stage": stage_ids[final] if stage_ids else None},
         "settings": {"venue": "bga"}, "stage_ids": stage_ids, "registration": None, "entries": {pid: "confirmed" for pid in players}, "players": players,
         "created_by": BY, "created_at": at}
    docs.append(("tournament", tid, t))
    for pid in players:
        eid = next(entrant_ids)
        docs.append(("entrant", eid, {"id": eid, "tournament_id": tid, "account_a": pid, "status": "confirmed", "seed": None, "group": None, "added_by": BY, "created_at": at, "signed_up_at": at}))
    for p, sgid in zip(stages, stage_ids):
        rounds = [{"no": i + 1, "name": _round_name(lb, p["type"]), "opens_at": None, "deadline": None, "settings": {}} for i, lb in enumerate(p["rounds"])]
        round_no = {lb: i + 1 for i, lb in enumerate(p["rounds"])}
        by_round = {}
        for s in p["series"]:
            by_round.setdefault(label(p, s), []).append(s)
        specs = {lb: _spec(ss, p["per_game"]) for lb, ss in by_round.items()}
        common = Counter(model.format_label(v) for v in specs.values()).most_common(1)[0][0] if specs else "Bo1"
        cfg = {"format": next(v for v in specs.values() if model.format_label(v) == common) if specs else "Bo1"}
        if p["type"] in ("round_robin", "league"):
            cfg["standings"] = {"points": "games" if p["per_game"] else "series", "tiebreakers": ["game_diff", "h2h", "sb_series"] if not p["per_game"] else ["h2h", "sb_game"]}
        draw = None
        series_map = {}
        made = []
        for s in p["series"]:
            sid = next(series_ids)
            lb = label(p, s)
            series_map[f"{lb}:{len(series_map)}"] = sid
            made.append((sid, s, lb))
        if p["type"] in ("round_robin", "league", "single_elim"):
            entrants = list(dict.fromkeys(_pid(s, i) for s in p["series"] for i in (0, 1)))
            draw = {"seed": 0, "at": at, "by": BY, "entrants": entrants, "series": series_map, "archived": True,
                    **({"groups": p["groups"]} if p["groups"] else {})}
        docs.append(("stage", sgid, {"id": sgid, "tournament_id": tid, "type": p["type"], "name": p["name"], "config": cfg, "settings": {}, "rounds": rounds, "draw": draw,
                                     "status": "finished", "archive": {"rounds_are_groups": bool(p.get("by_group"))}, "created_by": BY, "created_at": at}))
        for sid, s, lb in made:
            spec = specs[lb]
            a, b = _pid(s, 0), _pid(s, 1)
            mids = []
            for n, g in enumerate(s["games"], 1):
                mid = next(match_ids)
                mids.append(mid)
                maps = g.get("maps") or [g.get("map"), g.get("map")]
                table = g.get("table")
                w = g.get("winner")
                result = {"match_id": mid, "series_id": sid, "game_no": n, "tournament_id": tid, "tournament_name": name, "game_id": table, "venue": "bga",
                          "bga_url": f"https://boardgamearena.com/table?table={table}" if table else None, "replay_url": f"/observation-tower?table={table}" if table else None,
                          "players": [{"account_id": x, "username": players.get(x, x), "score": _int(g["score"][i]), "map": maps[i], "turns": _turns(g.get("turns"))} for i, x in enumerate((a, b))],
                          "winner": w, "winner_side": ("a", "b")[w] if w is not None else None, "outcome": "bga" if table else "default",
                          "first": ("a", "b")[g["first"]] if g.get("first") is not None else None, "tiebreak": bool(g.get("tiebreak")),
                          "forfeit": str(g.get("turns") or "").strip().lower() in ("ff", "to"), "reported": {"by": BY, "source": ed.get("source")}, "ended_at": None, "recorded_at": at}
                docs.append(("match", mid, {"id": mid, "tournament_id": tid, "series_id": sid, "game_no": n, "label": "", "account_a": a, "account_b": b, "settings": {}, "first": None,
                                            "match_time": None, "time_set_by": None, "time_confirmed": {"a": False, "b": False}, "status": "finished", "game_id": None, "seat0": None,
                                            "ready": {}, "starting_at": None, "result": result, "games": [], "created_by": BY, "created_at": at}))
            score = {"a": s["score"][0], "b": s["score"][1]}
            rec = s.get("recorded_score")
            override = None
            if rec and rec != s["score"]:                                   # (the sheet's series result is the official one: a walkover, a default loss, a game missing)
                w = "a" if rec[0] > rec[1] else "b" if rec[1] > rec[0] else "draw"
                override = {"winner": w, "score": {"a": rec[0], "b": rec[1]}, "walkover": not s["games"], "by": BY, "at": at,
                            "reason": "; ".join(s.get("notes") or []) or "as recorded in the sheet", "public": True}
                score = dict(override["score"])
            winner = override["winner"] if override else ("a" if score["a"] > score["b"] else "b" if score["b"] > score["a"] else "draw")
            docs.append(("series", sid, {"id": sid, "tournament_id": tid, "stage_id": sgid, "round": round_no[lb], "label": s.get("code") or "", "account_a": a, "account_b": b,
                                         "slots": {"a": {"account": a}, "b": {"account": b}}, "format": model.format_label(spec), "spec": spec, "settings": {}, "games": {}, "coins": {},
                                         "procedure": None, "mapstate": None, "status": "finished", "score": score, "winner": winner, "match_ids": mids, "counted": mids,
                                         **({"override": override} if override else {}),
                                         "archive": {"group": s.get("group"), "bans": s.get("bans") or {}, "notes": [x for x in s.get("notes") or [] if x]},
                                         "created_by": BY, "created_at": at}))
    return docs


def _int(v):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def _turns(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def write(docs, store, at: str) -> None:
    """Writes the documents (all new): in batches when the store can (`put_new_many`), else one by one."""
    many = getattr(store, "put_new_many", None)
    if many is not None:
        for i in range(0, len(docs), 200):
            many(docs[i:i + 200], at)
        return
    for kind, did, doc in docs:
        if store.put(kind, did, doc, 0, at) is None:
            raise RuntimeError(f"{kind} {did} exists already")


def existing(store) -> dict:
    """The archived editions already in the store: {key: tournament id}."""
    return {(t.get("archived") or {}).get("key"): t["id"] for t, _ in store.list("tournament", limit=1000) if t.get("archived")}


# ---- the circuits: every edition, and Ostrich Owlympics' yearly summary --------------------------------------------------------------------
def finish_of(t: dict, stages: list, series: list, pid: str) -> Optional[str]:
    """How far a player went in an edition: "Winner", "Final", else the round they reached in the deciding stage (Emu Cup: the upper bracket, which ends in the Grand Emu
    Final), else the last stage they played (a table stage by its name, a bracket by its round)."""
    mine = [s for s in series if pid in (s.get("account_a"), s.get("account_b")) and s.get("status") == "finished"]
    if not mine:
        return None
    order = {st["id"]: i for i, st in enumerate(stages)}
    final_stage = (t.get("archived") or {}).get("final_stage") or (stages[-1]["id"] if stages else None)
    if any(s.get("stage_id") == final_stage for s in mine):
        sid = final_stage
    else:
        sid = max((s.get("stage_id") for s in mine if s.get("stage_id") in order), key=lambda x: order[x], default=None)
    st = next((x for x in stages if x["id"] == sid), None)
    if st is None:
        return None
    if st["type"] in ("round_robin", "league") or (st.get("archive") or {}).get("rounds_are_groups"):
        return st["name"]
    top = max(s.get("round") or 0 for s in mine if s.get("stage_id") == sid)
    last = max((s.get("round") or 0) for s in series if s.get("stage_id") == sid)
    if sid == final_stage and top == last:
        s = next(x for x in mine if x.get("stage_id") == sid and (x.get("round") or 0) == top)
        side = "a" if s.get("account_a") == pid else "b"
        return "Winner" if s.get("winner") == side else "Final"
    rd = next((r for r in st.get("rounds") or [] if r["no"] == top), {})
    return rd.get("name") or st["name"]
