"""What each viewer of a live game may see: the projection of a state for seat 0, seat 1 or a spectator (docs/live_game_plan.md section 4, the visibility sheet
`data_manual/planning/visibility.json`).

The replay shows everything because the log does. A live viewer gets `state_view` (the JSON the board is drawn from) with the secrets taken out:

- `server_only` (never leaves the server): the seed and the random state, the order and the contents of the draw pile and of the endgame deck (only their sizes are
  public), the discard pile, the base projects not in play, the opponent's legal actions;
- `owner_count`: the owner's hand, endgame hand, stored and pouched cards are listed for the owner; the opponent and spectators get as many `?` cards (the viewer
  draws `?` as a card back); the final scoring turns the kept endgame cards over: they are public in the finished game (not after a concession, which scores no card);
- `owner_only`: the initial offer of the owner;
- `until_revealed`: the action card draft and the map offers (the opponent's side stays hidden until the choice is made), the endgame discard, the seed (shown at
  the end of the game);
- the open prompt keeps its kind and player: the arguments (which can name drawn cards) are not part of the view, the acting seat gets its own `decision`;
  only a project's bonus choice keeps the project's key and slot (public: the card lies on the board) so every viewer draws the cube on the bonus space until it is chosen.
"""
from typing import Any

from ark_nova.engine import animal_abilities, ark960, gamestats
from ark_nova.engine.game import legal_actions
from ark_nova.engine.game import HAND_DEAL
from ark_nova.engine.game import _FREE_ACTIONS
from ark_nova.engine.state import GameState, Phase
from ark_nova.replay import fork, from_record, mapstats
from ark_nova.replay.options import step_options
from ark_nova.replay.view import state_view

HIDDEN = "?"
ROLES = ("0", "1", "spectator")
OWNER_COUNT = ("hand", "endgame_hand", "stored", "pouched")


def _mask(cards: list) -> list:
    return [HIDDEN] * len(cards)


def _mask_deep(value: Any) -> Any:
    """Every card key of a nested structure becomes `?` (the cards under another card)."""
    if isinstance(value, list):
        return [HIDDEN if isinstance(v, str) else _mask_deep(v) for v in value]
    if isinstance(value, dict):
        return {k: _mask_deep(v) for k, v in value.items()}
    return value


def project(state: GameState, role: str) -> dict:
    """The state as `role` ("0", "1" or "spectator") may see it."""
    if role not in ROLES:
        raise ValueError("role must be 0, 1 or spectator")
    seat = None if role == "spectator" else int(role)
    v = state_view(state)
    over = state.phase is Phase.OVER
    scored = over and state.result is not None and state.result.conceded is None          # (the final scoring took place: the kept endgame cards were turned over)
    v["main_deck"], v["endgame_deck"] = [], []                              # (only the sizes stay: main_deck_size, endgame_deck_size)
    v["main_discard"] = []
    v.pop("discard_order", None)                                            # (a fork's order of the discard pile: never in a live game, and never shown)
    v.pop("main_discard_size", None)
    v.pop("endgame_discard", None)
    v.pop("base_projects_unused", None)
    for p in v["players"]:
        mine = p["seat"] == seat
        undo = p.pop("initial_undo", None)
        if undo:                                                            # (the starting hand is chosen, the other player still chooses: the choice can be taken back, so no card has left the hand yet for anybody;
            p["hand"] = list(undo["hand"])                                  #  the owner's page draws a trash can on the cards given up, web/js/dock.js)
            if mine:
                p["initial_out"] = list(undo["cards"])
        if not mine and str(p.get("map_id")) == "14" and len(p.get("hand") or []) == HAND_DEAL + 1 and not ark960.pre_draft(state):
            p["found_person"] = p["hand"][-1]                               # (Map 14: the person sponsor searched out of the deck is public; it is the last card of the dealt hand)
        for k in OWNER_COUNT:
            if not mine and not (scored and k == "endgame_hand"):
                p[k] = _mask(p.get(k) or [])
        if not mine:
            if not scored:
                p["endgame_card_lines"] = []
                p["endgame_card_pts"] = {}
                p["endgame_cards"] = None                                   # (the points of the hidden endgame cards would give them away)
            p["initial_offer"] = []
            p["under"] = _mask_deep(p.get("under") or {})
    if ark960.pre_draft(state):                                             # Ark960, before the end of the action card draft: nothing is dealt yet; a game that began before 24 December 2026 has its cards, they are not known yet (the base projects and the
        for p in v["players"]:                                              # 5 / 8 / 16 track rewards are: they are known from the start by the rules, owner 2026-12-21)
            v["main_deck_size"] += len(p.get("hand") or [])                 # Sent as not dealt yet, as it is now: the page plays the deal (and Lagoon's search) when
            v["endgame_deck_size"] += len(p.get("endgame_hand") or [])      # the draft is over, the moment the log names it (bgalog.py `_deal_lines`).
            p["hand"], p["endgame_hand"], p["initial_offer"] = [], [], []
            p["endgame_cards"] = None
    pr = v.get("prompt")
    if pr:
        v["prompt"] = {"kind": pr["kind"], "player": pr["player"]}
        pj = (pr.get("args") or {}).get("project") if pr["kind"] == "association_tasks" else None
        if isinstance(pj, dict) and pj.get("step") == "bonus":           # (public: the project and its slot are on the board; the page keeps the cube off the slot until the bonus is chosen, frames.js `cubeHeld`)
            v["prompt"]["args"] = {"project": {"key": pj.get("key"), "step": "bonus", "slot": pj.get("slot")}}
        if animal_abilities.pilfer_victim(state) is not None:
            v["prompt"]["args"] = {"pilfer": True}                           # (public: the start is in the log; the waiting bar says what the other player decides, web/js/play.js)
    v["draft"] = _project_draft(v.get("draft"), seat)
    v["map_select"] = _project_map_select(v.get("map_select"), seat)
    v["viewer"] = role
    if over:
        v["seed"] = {"tail_seed": state.seed.tail_seed}                      # (revealed to both players at the end of the game)
        res = state.result
        stats = gamestats.final(state)
        v["end"] = {"scores": list(res.scores) if res else [], "winner": res.winner if res else None, "conceded": res.conceded if res else None,
                    "post_stats": from_record.post_stats({"stats": stats, "end": {"end_triggered_by": getattr(state, "end_triggered_by", None)}}),
                    "map_stats": mapstats.from_engine(stats, [str(p.map_id) for p in state.players])}          # (the results table of the page, web/js/results.js, as for a replay)
    return v


def _project_draft(d: dict | None, seat: int | None) -> dict | None:
    """The draft until it is over: a seat sees its own offers, picks and choice; of the other seat only whether it has chosen."""
    if not d:
        return d
    if d["stage"] == "done":
        return {"stage": "done", "kept": d["kept"], "picked": d["picked"], "offers": [[], []], "choice": [None, None], "auto": d.get("auto"), "pool": []}
    out = {"stage": d["stage"], "chosen": [c is not None for c in d["choice"]], "pool": [], "auto": [None, None]}
    for key, empty in (("offers", []), ("picked", []), ("kept", [])):
        out[key] = [d[key][s] if s == seat else list(empty) for s in (0, 1)]
    out["choice"] = [d["choice"][s] if s == seat else None for s in (0, 1)]
    return out


def _project_map_select(m: dict | None, seat: int | None) -> dict | None:
    if not m or m.get("stage") == "done":
        return m
    return {"mode": m["mode"], "stage": m["stage"], "pool": m["pool"], "chosen": [c is not None for c in m["chosen"]],
            "offers": [m["offers"][s] if s == seat else [] for s in (0, 1)]}


def hide_map(view: dict) -> dict:
    """The view of a table that has not started (Ark960: the map is shown when the game starts) without its map: no map ids, no layouts, no start buildings."""
    v = dict(view)
    v["players"] = [{**p, "map_id": "", "bonus_layout": None, "ark960": None, "buildings": []} for p in v["players"]]
    v["config"] = {**(v.get("config") or {}), "maps": []}
    v["map_select"] = None
    return v


def decision(state: GameState, seat: int) -> dict | None:
    """What `seat` may do now: the summary the bar is drawn from and the encoded legal actions of that seat (None when it has nothing to decide)."""
    try:
        actions = [a for a in fork.encode_actions(state) if a["player"] == seat]
    except NotImplementedError:
        return None
    if not actions:
        return None
    return {"seat": seat, "prompt": state.prompt.kind if state.prompt else None, "options": step_options(state, seat), "actions": actions}


def seats_to_act(decisions: dict) -> list:
    """The seats that must decide now (their clock runs, the waiting bar names them): `decisions` = {seat: decision or None}. A seat whose only moves are free actions
    (`game._FREE_ACTIONS`: a stored card back into the hand on map 11, the harbor sale, a notepad token ...) does not count: on map 11 a stored card can be taken back during
    the other player's part of the break, which ran both clocks and named both players (p2612200003). Safeguard: when no seat has another move, every seat with a decision counts."""
    have = [s for s in (0, 1) if decisions.get(s)]
    real = [s for s in have if any(a.get("kind") not in _FREE_ACTIONS for a in decisions[s]["actions"])]
    return real or have


def views(state: GameState, labels: dict | None = None) -> dict:
    """The three views to store with a move: `{role: {"view": ..., "decision": ... (a seat that may act), "label": the text of the move as that viewer may read it}}`."""
    out: dict = {}
    for role in ROLES:
        item: dict = {"view": project(state, role)}
        if labels and labels.get(role):
            item["label"] = labels[role]
        if role != "spectator":
            d = decision(state, int(role))
            if d is not None:
                item["decision"] = d
        out[role] = item
    from ark_nova.live import local                                         # (live/local.py imports this module)
    for s in (0, 1):                                                         # the seat's own copy of the engine state: the page plays the moves that need nothing hidden itself (docs/live_local_moves_plan.md)
        sd = local.seat_state(state, s, out[str(s)]["view"], out[str(s)].get("decision"))
        if sd is not None:
            out[str(s)]["seat_state"] = sd
    to_act = seats_to_act({s: out[str(s)].get("decision") for s in (0, 1)})          # who has something to decide (not only free actions) (both at once in the setup and in the discards of a break; one when only one has to discard)
    for item in out.values():
        item["view"]["to_act"] = to_act
    return out


PLAYER_ONLY = ("decision", "seat_state")                                                 # (the options of a seat: what only the player uses, never pushed to a caster)


def caster_view(all_views: dict, label: str | None = None) -> dict:
    """The view of the casters of a tournament game (docs/casting_plan.md 7.1): both seat views as their players get them (with the lines of the move as each player
    reads them), without what only a player uses (and the move's line in the third person, `label`, when given). Never stored: `LiveService.cast_view` makes it from
    the two stored seat views, and the Table object makes the same for the caster sockets that showed a valid cast ticket (cloudflare/src/table.ts `casterState`)."""
    out: dict = {"seats": {r: {k: v for k, v in all_views[r].items() if k not in PLAYER_ONLY} for r in ("0", "1")}}
    if label:
        out["label"] = label
    reveal = caster_reveal(all_views)
    if reveal:
        out["reveal"] = reveal
    return out


REVEAL_KINDS = ("reveal", "scavenge")


def caster_reveal(all_views: dict) -> dict | None:
    """The cards a seat must choose from now, for the casters' lightbox (owner 2026-12-21): Hunter / Perception / Scuba Dive / Scavenging (the revealed cards),
    Assertion (the base projects on offer), Adapt / Resistance (the endgame cards that can go), Horse Whisperer (the Petting Zoo animals of the discard pile, and the whole `pile`). Only the
    cards the seat itself sees in its choice, never its options or moves. The Table object makes the same (cloudflare/src/table.ts `casterReveal`)."""
    for r in ("0", "1"):
        d = (all_views.get(r) or {}).get("decision") or {}
        acts = [a.get("args") or {} for a in d.get("actions") or [] if isinstance(a, dict) and a.get("kind") == "choose_effect"]
        for e in (d.get("options") or {}).get("effects") or []:
            if not isinstance(e, dict):
                continue
            k = e.get("kind")
            if k in REVEAL_KINDS and isinstance(e.get("cards"), list) and e["cards"]:
                return {"seat": int(r), "kind": k, "filter": e.get("filter"), "cards": list(e["cards"])}
            mine = [x for x in acts if x.get("index") == e.get("index")]
            if k == "assertion":
                cards = list(dict.fromkeys(x["card"] for x in mine if isinstance(x.get("card"), str)))
                if cards:
                    return {"seat": int(r), "kind": "assertion", "cards": cards}
            elif k == "adapt":
                pool = list(dict.fromkeys(c for x in mine if isinstance(x.get("discard"), list) for c in x["discard"] if isinstance(c, str)))
                if pool:
                    return {"seat": int(r), "kind": "adapt", "cards": pool, "points": e.get("pts") if isinstance(e.get("pts"), dict) else None}
            elif k == "search_discard":
                cards = list(dict.fromkeys(x["card"] for x in mine if isinstance(x.get("card"), str)))
                if cards:
                    return {"seat": int(r), "kind": "horse", "cards": cards, "pile": list(e.get("pile") or [])}          # (the player sees the whole pile now)
    return None


def legal_for(state: GameState, seat: int) -> list:
    return [a for a in legal_actions(state) if a.player == seat]
