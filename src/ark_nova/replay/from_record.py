"""The replay of a recorded live game (docs/live_game_plan.md 9.3). THIS MODULE AND WHAT IT IMPORTS NEVER IMPORT THE ENGINE: a record holds what the viewer shows
(the full-information view of every step as a patch chain, the decision bar, the text), so it opens on any later engine version. A test imports this module with
`ark_nova.engine` made unimportable.

`replay_from_record(record)` returns the same JSON as `build_replay_view` makes from a BGA log (players, maps, cards, one state per step), with the *effective history*:
a move that was taken back by an undo or a restart is not in it, and the numbers run 0..N without gaps.
"""
import re

from ark_nova.live import jsonpatch
from ark_nova.replay import mapstats

SUPPORTED_VIEWER_SCHEMAS = (1,)


class RecordError(ValueError):
    pass


def effective_steps(steps: list) -> list:
    """The steps that stay after the undo and restart steps have taken theirs back (a plain stack walk over the record, nothing recomputed)."""
    stack: list = []
    for item in steps:
        control = (item["step"] or {}).get("control")
        if control:
            took = int(control.get("took_back") or 0)
            if took:
                if took > len(stack):
                    raise RecordError(f"step {item['n']} takes back {took} steps but only {len(stack)} are there")
                del stack[-took:]
        else:
            stack.append(item)
    return stack


def replay_from_record(record: dict, table_id: str | None = None) -> dict:
    viewer = record.get("viewer") or {}
    version = viewer.get("viewer_schema_version", record.get("viewer_schema_version"))
    if version not in SUPPORTED_VIEWER_SCHEMAS:
        raise RecordError(f"this record has the viewer format {version!r}, which this version cannot read")
    names = record.get("names") or []
    players = [{"seat": i, "id": str((record.get("player_ids") or ["1", "2"])[i]), "name": names[i] if i < len(names) and names[i] else f"Player {i + 1}",
                "color": (viewer.get("colors") or [None, None])[i],
                "thinking_time": round(record["think"]["ms"][i] / 1000) if (record.get("think") or {}).get("ms") else None} for i in (0, 1)]          # (seconds; a record made before it was kept has none)
    view = viewer["initial_view"]
    steps = unpack_prefix(record.get("prefix") or [])                                    # (an exported fork: the steps of the game up to the fork point come first)
    if steps:
        keep = {k: steps[-1][k] for k in ("move_id", "move_from") if steps[-1].get(k) is not None}          # (its BGA move number stays: the replay numbers the fork point and the moves after it from it)
        steps[-1].update(_step(len(steps) - 1, steps[-1]["label"], view, viewer.get("initial_options"), None, record), label=steps[-1]["label"], **keep)        # (the last one is where the fork began: the position in the engine's own view)
    else:
        steps = [_step(0, viewer.get("initial_label") or "The game starts", view, viewer.get("initial_options"), None, record)]
    start_at = len(steps) - 1
    prev_n = 0
    for item in effective_steps(record["steps"]):
        s = item["step"]
        if s.get("base") != prev_n:
            raise RecordError(f"step {item['n']} follows step {s.get('base')} but the replay is at step {prev_n}")
        before = view
        view = jsonpatch.apply(view, s.get("patch"))
        if s.get("full") is not None and s["full"] != view:
            raise RecordError(f"the patches of the record do not reproduce its checkpoint at step {item['n']}")
        label = s.get("label") or ""
        subs = s.get("subs") or []
        if subs:                                                                        # (an exported fork: a board per log line, fork_export.py `sub_patches`; like the fork page, web/js/fork.js `expandSubSteps`)
            sub_view = before
            for k, x in enumerate(subs):
                sub_view = jsonpatch.apply(sub_view, x.get("patch"))
                steps.append({**_step(len(steps), x.get("label") or "", sub_view, None, s.get("actor"), record), "sub": True, "subNext": k > 0})
            label = [x for x in label.split("\n") if x.strip()][len(subs):]
            label = "\n".join(label)
        steps.append({**_step(len(steps), label, view, s.get("options"), s.get("actor"), record), **({"subNext": True} if subs else {})})
        prev_n = item["n"]
    if record.get("kind") != "fork":                                                      # (an exported fork begins with the steps of its BGA replay, which has the deal line by line already)
        steps = _deal_lines(steps, [p["name"] for p in players], viewer["cards"])
    setup_steps = record["prefix_setup_steps"] if record.get("prefix_setup_steps") is not None else sum(1 for st in steps if st["state"].get("phase") == "setup")
    out = {
        "table_id": table_id or record.get("game_id"), "marine_worlds": bool(viewer.get("marine_worlds")), "players": players, "maps": viewer["maps"],
        "base_projects": viewer.get("base_projects") or [], "result": _result(record, players), "setup_steps": setup_steps, "cards": viewer["cards"], "engine": None,
        "recorded": {"engine_version": record.get("engine_version"), "status": record.get("status"), "end_reason": record.get("end_reason"), "n_actions": record.get("n_actions")},
        "steps": steps,
    }
    if record.get("kind") == "fork":                                                    # a fork that was exported: where it began, and the statistics the engine kept
        out["fork_replay"] = {"id": record.get("fork_id"), "created_at": record.get("created_at"), **(record.get("origin") or {}), "stopped": bool((record.get("result") or {}).get("stopped"))}
        out["post_stats"] = post_stats(record)
        for st in steps[start_at:]:                                                         # a fork of an exported fork can begin at any step of its own moves where a decision waits (the steps before keep what the original replay said)
            st["fork"] = st["state"].get("phase") not in ("setup", "over", "scoring", None) and bool(st["options"])
    elif record.get("stats") and steps and steps[-1]["state"].get("phase") == "over":          # a live game: the statistics the wrap-up counted ({schema, players}, live/service.py `stats_of`)
        stats = record["stats"].get("players") if isinstance(record["stats"], dict) else record["stats"]
        last = steps[-1]["state"]
        out["post_stats"] = post_stats({**record, "stats": stats, "end": record.get("end") or {"end_triggered_by": last.get("end_triggered_by")}})
        out["map_stats"] = mapstats.from_engine(stats or [], [str(p.get("map_id")) for p in last.get("players") or []])
    return out


# the numbers the engine keeps (engine/gamestats.py) in the shape of the results table of the viewer (web/js/results.js `countStats`); what the engine does not count is left out
# of `available`, and the table shows no row for it
POST_STATS_AVAILABLE = ["act", "xPass", "xGained", "xUsed", "money", "spentOther", "animals", "sponsors", "released", "projects", "partners", "universities", "reputation", "breaks", "turns"]
# the rows the engine counts since the stats have every row of the replay's table (`gamestats.EXTRA`; a record made before has only the ones above)
POST_STATS_FULL = POST_STATS_AVAILABLE + ["income", "kioskIncome", "onAnimals", "onBuildings", "onDonations", "onRange", "drawn", "fromRange", "bonusDraws", "snapped", "manualSnaps",
                                          "projectSnaps", "discarded", "workers", "donations", "advances", "freeTwos", "clever", "enclosures", "kiosks", "pavilions", "unique"]


def post_stats(record: dict) -> dict | None:
    """The engine's stats (`GameState.stats`) under the names of the replay's results table (web/js/results.js `countStats`)."""
    stats = record.get("stats")
    if not stats or len(stats) != 2:
        return None
    full = all("first" in st for st in stats)
    players = []
    for st in stats:
        assoc = st.get("assoc") or {}
        g = lambda k: st.get(k, 0)
        on = {"onAnimals": g("spent_animals"), "onBuildings": g("spent_buildings"), "onDonations": g("spent_donations"), "onRange": g("spent_range")}
        players.append({"turns": g("turns"), "act": {k: (st.get("actions") or {}).get(k, 0) for k in ("build", "animals", "cards", "association", "sponsors")},
                        "xPass": g("passes"), "xGained": g("x_gained"), "xUsed": g("x_used"), "money": g("money_gained"), "spentOther": g("money_spent") - sum(on.values()),
                        "animals": g("animals_played"), "sponsors": g("sponsors_played"), "released": g("animals_released"), "projects": assoc.get("conservation", 0),
                        "partners": assoc.get("partner", 0), "universities": assoc.get("university", 0), "reputation": assoc.get("reputation", 0), "breaks": g("breaks"),
                        "income": g("income"), "kioskIncome": g("kiosk_income"), **on, "drawn": g("drawn"), "fromRange": g("from_range"), "bonusDraws": g("bonus_draws"),
                        "snapped": g("snapped"), "manualSnaps": g("manual_snaps"), "projectSnaps": g("project_snaps"), "discarded": g("discarded"), "workers": 1 + g("workers_hired"),
                        "donations": g("donations"), "advances": g("advances"), "freeTwos": g("free_twos"), "clever": g("clever"), "enclosures": g("enclosures"), "kiosks": g("kiosks"),
                        "pavilions": g("pavilions"), "unique": g("unique")})
    res = record.get("result") or {}
    stopped = bool(res.get("stopped"))
    end = record.get("end") or {}
    first = next((i for i, st in enumerate(stats) if st.get("first")), None)
    return {"players": players, "first": first, "ender": end.get("end_triggered_by"), "conceded": res.get("conceded") if stopped else None, "synthetic": stopped,
            "available": POST_STATS_FULL if full else POST_STATS_AVAILABLE}


def unpack_prefix(prefix: list) -> list:
    """The steps stored by `fork_export.pack_prefix` as the viewer wants them: every state whole again."""
    steps, view = [], None
    for i, item in enumerate(prefix):
        step = {k: v for k, v in item.items() if k not in ("state", "patch")}
        view = item["state"] if "state" in item else jsonpatch.apply(view, item.get("patch"))
        step["state"] = dict(view)
        step["index"] = i
        steps.append(step)
    return steps


_TAKE_RANGE = re.compile(r"\b(takes .+?) in reputation range from the display\b")          # (the same as replay/merge.py `reword_take`: this module imports nothing of the replay)


_PERSON = "(Map 14 effect)"                   # (the end of the log line of Lagoon's person sponsor at the start of the game, live/bgalog.py `_deal_lines`)
_HAND = 8                                     # (engine/game.py HAND_DEAL: a ninth card is that sponsor, the last card of the hand)


def _deal_lines(steps: list, names: list, cards: dict) -> list:
    """The step that deals the starting hands line by line, like the replay of a BGA game (replay/view.py `_split_keep_and_draw`): the last draft keep, "A and B draw 8 cards and 2
    endgame cards", then on Lagoon the person sponsor of each player. The lines before the last are `sub` steps; the last one is the step itself.
    An Ark960 game recorded before 24 December 2026 was dealt its cards before the study time: its steps until the end of the draft get empty hands and the lines are written here."""
    def waits(st):                                                                        # (the study time of Ark960 or the draft is still going on)
        return (st.get("prompt") or {}).get("kind") == "study" or (st.get("draft") or {"stage": "done"}).get("stage") != "done"

    k = next((i for i, s in enumerate(steps) if len(s["state"].get("players") or []) == 2 and all(p.get("hand") for p in s["state"]["players"]) and not waits(s["state"])), 0)
    if k == 0 or steps[k].get("sub") or steps[k]["state"].get("phase") != "setup":
        return steps
    step, final = steps[k], steps[k]["state"]
    seats = final["players"]
    persons = [i for i, p in enumerate(seats) if str(p.get("map_id")) == "14" and len(p["hand"]) == _HAND + 1]
    before = steps[k - 1]["state"]
    if any(p.get("hand") for p in before["players"]):                                      # (dealt early: the deck as it was, the sponsors behind the hands: their place in it is not known any more)
        main = [c for p in seats for c in p["hand"][:_HAND]] + [seats[i]["hand"][-1] for i in persons] + list(final.get("main_deck") or [])
        ends = [c for p in seats for c in p.get("endgame_hand") or []] + list(final.get("endgame_deck") or [])
    else:
        main, ends = list(before.get("main_deck") or []), list(before.get("endgame_deck") or [])

    def dealt(st, hands, offers, egs):                                                     # `st` with these cards dealt and the others still in their decks
        gone, eg_gone = {c for h in hands for c in h}, {c for h in egs for c in h}
        deck, eg_deck = [c for c in main if c not in gone], [c for c in ends if c not in eg_gone]
        return {**st, "players": [{**p, "hand": list(hands[i]), "initial_offer": list(offers[i]), "endgame_hand": list(egs[i])} for i, p in enumerate(st["players"])],
                "main_deck": deck, "main_deck_size": len(deck), "main_deck_known": len(deck), "endgame_deck": eg_deck, "endgame_deck_size": len(eg_deck)}

    none = ([], [])
    out = [s if not any(p.get("hand") for p in s["state"]["players"]) else {**s, "state": dealt(s["state"], none, none, none)} for s in steps[:k]]
    lines = [x for x in str(step["label"] or "").split("\n") if x.strip()]
    keep = [x for x in lines if _PERSON not in x and not re.search(r"\bdraws? \d+ card", x)]
    draw = [x for x in lines if re.search(r"\bdraws? \d+ card", x)]
    if not draw:
        n = len(seats[0].get("endgame_hand") or [])
        draw = [f"{names[0]} and {names[1]} draw {_HAND} cards" + (f" and {n} endgame card{'' if n == 1 else 's'}" if n else "")]
    said = {i: next((x for x in lines if _PERSON in x and x.startswith(names[i] + " ")), None) or f"{names[i]} draws {(cards.get(seats[i]['hand'][-1]) or {}).get('name') or 'a person sponsor'} with <SPONSOR-PERSON> {_PERSON}" for i in persons}
    egs = [p.get("endgame_hand") or [] for p in seats]
    hands = lambda found: [p["hand"][:-1] if i in persons and i not in found else p["hand"] for i, p in enumerate(seats)]          # (the hands with the sponsors of `found`)
    parts = [("\n".join(keep), dealt(final, none, none, none), {})] if keep else []
    parts.append(("\n".join(draw), dealt(final, hands([]), hands([]), egs), {"log_only": True} if keep else {}))
    parts += [(said[i], dealt(final, hands(persons[:n + 1]), hands(persons[:n + 1]), egs), {"log_only": True, "merge_group": f"person{i}"}) for n, i in enumerate(persons)]
    for n, (label, state, more) in enumerate(parts):
        last = n == len(parts) - 1
        out.append({**step, "label": label, "state": final if last else state, **more, **({} if last else {"options": None, "actor": None, "sub": True}), **({"subNext": True} if n else {})})
    out += steps[k + 1:]
    return [{**s, "index": i} for i, s in enumerate(out)]


def _step(index: int, label: str, view: dict, options, actor, record: dict) -> dict:
    state = dict(view)
    state["main_deck_known"] = len(state.get("main_deck") or [])                        # (the whole draw pile order is in the record)
    label = _TAKE_RANGE.sub(r"\1 from reputation range", label) if isinstance(label, str) else label          # (a record written before 2026-12-11 says "in reputation range from the display")
    return {"index": index, "move_id": None, "label": label, "state": state, "engine": {"source": "engine", "status": "ok", "detail": ""}, "options": options, "actor": actor,
            "label_pov": None, "fork": False}


def _result(record: dict, players: list) -> list:
    res = record.get("result")
    if not res or not res.get("scores"):
        return []
    scores, winner = res["scores"], res.get("winner")
    return [{"id": p["id"], "name": p["name"], "score": scores[i], "rank": 1 if (winner == i or winner is None) else 2} for i, p in enumerate(players)]
