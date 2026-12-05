"""Load a BGA replay log into a `ParsedLog`.

Rules (details and evidence in docs/log_format.md):
- packets are chronological in `packet_id` order; events keep their order inside a packet;
- moves are grouped by `move_id`; a move with no non-noise event is state-only and is dropped (replay steps = kept moves);
- a public event whose private twin exists in the same move is dropped (the private one carries the card ids).
- dedicated Break boundaries are reconciled per game/move/type; the public representation takes precedence.
"""
import json
import re
from pathlib import Path
from typing import Any

from ark_nova.parser.animal_ignores import animal_ignore_evidence
from ark_nova.parser.model import Event, Move, ParsedLog, PlayerInfo
from ark_nova.parser.turns import extract_turns
from ark_nova.parser.sponsor_messages import accepted_protection_orders
from ark_nova.parser.breaks import BREAK_EVENTS, accepted_break_orders

NOISE = {
    "gameStateChange", "gameStateMultipleActiveUpdate", "updateReflexionTime", "midmessage", "wakeupPlayers",
    "simpleNote", "simpleNode", "newUndoableStep",
}
PUBLIC_TWIN_OF = {          # public event -> its private twin
    "drawCards": "pDrawCards",
    "discardCards": "pDiscardCards",
    "storeCard": "pStoreCard",
    "unstoreCard": "pUnstoreCard",
}
_PLAYER_CHANNEL = re.compile(r"^/player/p(\d+)$")


def data_key(card_id: str) -> str:
    from ark_nova import data
    return data.parse_bga_card_id(card_id)[0]


def load_json(path: str | Path) -> dict:
    return json.loads(Path(path).read_text("utf8"))


_DRAFT_CHOICES = ("updateInitialActionCardSelection", "updateInitialActionCardsKeep")


def _drop_retracted_draft_choices(by_move: dict) -> None:
    """In the action card draft a player can select a card, take the selection back (BGA sends the event again with `selection` null) or select
    another one until the round is over: only the last choice of each player in each round counts (pick 1 / pick 2 told by the cards passed so far,
    `previous`; the keep round). The earlier ones are dropped, so the replay shows one pick per player and round (953650099: Tsong Chen selects
    Mark Animals, takes it back twice, then selects it again)."""
    def round_of(e) -> tuple:
        a = e.args if isinstance(e.args, dict) else {}
        inner = a.get("args")
        pv = (inner.get("_private") if isinstance(inner, dict) else None) or a
        if e.type == "updateInitialActionCardsKeep":
            return (e.player, "keep")
        return (e.player, len(pv.get("previous") or []) if isinstance(pv, dict) else 0)
    last: dict = {}
    for mv in by_move.values():
        for e in mv.events:
            if e.type in _DRAFT_CHOICES and e.player is not None:
                last[round_of(e)] = e.order
    for mv in by_move.values():
        mv.events = [e for e in mv.events if not (e.type in _DRAFT_CHOICES and e.player is not None and last.get(round_of(e)) != e.order)]


def parse_log(raw: dict | str | Path) -> ParsedLog:
    """`raw` is the decoded JSON of a log file (or a path to it)."""
    if not isinstance(raw, dict):
        raw = load_json(raw)
    data = raw["data"]
    packets = data["logs"]
    break_orders = accepted_break_orders(packets)
    protection_orders = accepted_protection_orders(packets)

    table_id = int(packets[0]["table_id"]) if packets else 0
    players = [PlayerInfo(id=str(p["id"]), name=p.get("name", "")) for p in data.get("players", [])]
    if not players:      # e.g. a concede where BGA left the list empty: derive from the private channels
        seen = []
        for p in packets:
            m = _PLAYER_CHANNEL.match(p["channel"])
            if m and m.group(1) not in seen:
                seen.append(m.group(1))
        players = [PlayerInfo(id=i) for i in seen]

    by_move: dict[Any, Move] = {}
    order = 0
    result = None
    conceded = None
    final_scores: dict[str, int] = {}
    turn_markers: list[tuple[int, str]] = []
    move_ids = set()
    current_move_key = None
    for p in packets:
        mid = p["move_id"]
        key = int(mid) if mid is not None else current_move_key      # null move ids belong to the surrounding move
        if mid is not None:
            current_move_key = key
            move_ids.add(key)
        m = _PLAYER_CHANNEL.match(p["channel"])
        player = m.group(1) if m else None
        for e in p["data"]:
            order += 1
            t, a = e["type"], e["args"]
            if t in BREAK_EVENTS and order not in break_orders:
                continue  # a private/public copy or resend must not repeat Break processing
            if t == "gameStateChange" and isinstance(a, dict) and a.get("id") == 99 and isinstance(a.get("args"), dict):
                result = a["args"].get("result") or result
            if t == "playerConcedeGame" and isinstance(a, dict):
                conceded = str(a.get("player_id", conceded))
            if t == "finalScoring" and isinstance(a, dict):
                final_scores[str(a["player_id"])] = int(a["newScore"])
            if t == "gameStateChange" and isinstance(a, dict) and a.get("id") == 20 and player is None:
                turn_markers.append((order, str(a.get("active_player"))))
            elif t == "gameStateChange" and isinstance(a, dict) and a.get("id") == 35 and turn_markers and turn_markers[-1][1] != str(a.get("active_player")):
                turn_markers.append((order, str(a.get("active_player"))))          # (the turn of the other player starts without the usual state 20: 791967351, the second player's first turn)
            if t == "gameStateChange" and isinstance(a, dict) and a.get("id") == 20 and player and isinstance(a.get("args"), dict):
                statuses = (a["args"].get("_private") or {}).get("statuses")
                if isinstance(statuses, dict):
                    mv0 = by_move.get(key)
                    if mv0 is None:
                        mv0 = by_move[key] = Move(index=-1, move_id=key, time=int(p["time"]))
                    mv0.checks.append({"player": player, "hand_and_display": sorted(data_key(c) for c in statuses),
                                       "xtokens": a["args"].get("xtokens"), "active": str(a.get("active_player"))})
            if t == "gameStateChange" and isinstance(a, dict) and a.get("id") == 30 and player and isinstance(a.get("args"), dict):
                aa = a["args"]
                opts = aa.get("buildings")
                mv0 = by_move.get(key)
                if mv0 is None:
                    mv0 = by_move[key] = Move(index=-1, move_id=key, time=int(p["time"]))
                mv0.checks.append({"player": player, "active": str(a.get("active_player")), "build": {
                    "lvl": aa.get("lvl"), "source_id": aa.get("sourceId"), "max_size": aa.get("maxSize"), "free": aa.get("free"), "can_pass": aa.get("canPass"),
                    "types": aa.get("allBuildings"),
                    "options": {t2: sorted((d["pos"]["x"], d["pos"]["y"], r) for d in lst for r in d["rotations"])
                                for t2, lst in opts.items()} if isinstance(opts, dict) else {}}})
            if t == "gameStateChange" and player and isinstance(a, dict) and isinstance(a.get("args"), dict):
                ids = (a["args"].get("_private") or {}).get("cardIds") if isinstance(a["args"].get("_private"), dict) else None
                if isinstance(ids, list) and ids and all(isinstance(x, str) and re.match(r"P1\d\d", x) for x in ids):         # the base projects an Assertion offers (the player's private choice state)
                    mv0 = by_move.get(key)
                    if mv0 is None:
                        mv0 = by_move[key] = Move(index=-1, move_id=key, time=int(p["time"]))
                    mv0.offers.append({"player": player, "cards": list(ids)})
            if t == "gameStateChange" and isinstance(a, dict) and isinstance(a.get("args"), dict) and isinstance(a["args"].get("bonusesSpaces"), list) and a.get("active_player") is not None:
                mv0 = by_move.get(key)                      # the association prompt lists the notepad bonus spaces whose cube is still on them (replay/builder.py: `_apply_bonus_spaces`)
                if mv0 is None:
                    mv0 = by_move[key] = Move(index=-1, move_id=key, time=int(p["time"]))
                mv0.checks.append({"player": player, "active": str(a.get("active_player")), "order": order, "bonus_spaces": [int(x) for x in a["args"]["bonusesSpaces"] if isinstance(x, int)]})
            if t == "gameStateChange" and isinstance(a, dict) and a.get("id") == 91 and isinstance(a.get("args"), dict) and a.get("active_player") is not None:
                ch = a["args"].get("choices") or []
                ch = list(ch.values()) if isinstance(ch, dict) else ch
                inc = [(str(c["args"].get("type")).lower().replace("-", "").replace("_", ""), c["args"].get("n")) for c in ch
                       if isinstance(c, dict) and isinstance(c.get("args"), dict) and c["args"].get("sourceType") == "incomeBonusSpace" and c["args"].get("type")]
                if inc:                                     # the break's income prompt lists the notepad income spaces whose cube is gone, also the optional ones the player then skips (a free size-2 enclosure: 953775603 move 349)
                    mv0 = by_move.get(key)
                    if mv0 is None:
                        mv0 = by_move[key] = Move(index=-1, move_id=key, time=int(p["time"]))
                    mv0.checks.append({"player": player, "active": str(a.get("active_player")), "order": order, "income_offer": inc})
            if t == "midmessage" and isinstance(a, dict) and a.get("source") == "map bonus space" and "extra action" in str(e.get("log", "")) and a.get("player_id") is not None:
                mv0 = by_move.get(key)                      # "X gets an extra action (map bonus space)": the Determination space of maps 3 / 3a, sent right after the cleanup of the action that supported the project
                if mv0 is None:
                    mv0 = by_move[key] = Move(index=-1, move_id=key, time=int(p["time"]))
                mv0.checks.append({"player": player, "active": str(a["player_id"]), "order": order, "extra_action": True})
            if t in NOISE and order not in protection_orders and not (t == "midmessage" and "cannot have more than" in str(e.get("log", "")) and "x-tokens" in str(e.get("log", ""))):          # (the X token limit is kept: a bonus of X tokens that gained none shows only this line, 805030443 turn 74)
                continue
            mv = by_move.get(key)
            if mv is None:
                mv = by_move[key] = Move(index=-1, move_id=key, time=int(p["time"]))
            mv.events.append(Event(type=t, args=a, log=e.get("log", ""), player=player, packet_id=int(p["packet_id"]), order=order))

    _drop_retracted_draft_choices(by_move)
    moves = []
    for mv in by_move.values():
        if not mv.events:
            if moves:                       # a state-only move: the state did not change, its snapshots belong to the previous step
                moves[-1].checks.extend(mv.checks)
                moves[-1].offers.extend(mv.offers)
            continue
        types = {e.type for e in mv.events}
        mv.events = [e for e in mv.events if not (e.type in PUBLIC_TWIN_OF and PUBLIC_TWIN_OF[e.type] in types)]
        mv.index = len(moves)
        moves.append(mv)
    parsed = ParsedLog(table_id=table_id, players=players, moves=moves, total_move_ids=len(move_ids),
                     result=result, conceded=conceded, final_scores=final_scores, turn_markers=turn_markers, normal_turns=extract_turns(packets, break_orders))

    parsed.animal_ignores = animal_ignore_evidence(packets, {e.order: e for m in moves for e in m.events})
    return parsed
