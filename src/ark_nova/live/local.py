"""Moves played in the browser (docs/live_local_moves_plan.md): the seat state the server sends each seat, and the prediction the page makes with it.

The page runs this same module in Pyodide (a Web Worker, `web/js/engine-worker.js`), so the server and the page play a move with the same code.

- `seat_state(state, seat)`: the engine state of a live game as `seat` may hold it. The random state and the seed (with its deck order) become a constant,
  the draft and the map offers are cut like the view's (`projection`), and then every card key anywhere in it (`CARD_KEY`, the checkpoint of the turn
  included) that the seat's own view and decision do not show becomes `?`: the other player's hand, the decks, the discard pile, the unused base projects,
  the cards under the other player's cards, a card revealed to the other player. A card exists once, so a key the seat sees gives nothing away
  wherever it lies. The decks are only `?` cards: the page knows their sizes (public, the view has them) and never their contents or their order
  (owner 2026-12-18: "The client should never have access to the state of the deck"); a move that reads them goes to the server. None while the game is not in its turns (the setup, the end): those moves go to the server.
- `predict(seat_state, action, seat, names)`: the move played on the seat state, or None when its result depends on what the seat does not know
  (the engine failed on a `?` card, the random state moved, a deck changed size, a `?` became visible to the seat, the decision passed to the other
  player, whose moves the page cannot know). Then the page sends the move to the server and waits.
"""
import json
import re
from typing import Any

from ark_nova.engine import ark960, turns
from ark_nova.engine.actions import Action
from ark_nova.engine.game import apply
from ark_nova.engine.state import GameState, Phase
from ark_nova.live import bgalog, projection
from ark_nova.replay import fork

HIDDEN = projection.HIDDEN
CARD_KEY = re.compile(r"[ASPF]\d{3}(?:_MW)?")
RNG = "1"                                                     # (the random state of every seat state: a draw cannot be predicted, and the page never tries)
PLAYING = (Phase.TURN, Phase.FINAL_TURNS, Phase.BREAK)


def warnings(state: GameState, act: Action, new: GameState) -> dict:
    """What the page asks the player before the move: it cannot be taken back, it spends the Ignore token, it spends the icon token."""
    reason = turns.irreversible(state, act, new) if state.phase in turns.PLAYING and act.kind not in ("confirm_turn", "undo_last", "restart_turn") \
        and act.player == (state.checkpoint or {}).get("seat", state.active_player) else ""          # (only the player who can take moves back is warned: the turn's player, in a break the one whose income it is)
    if not reason and _pending_kind(state, act) == "pilfer" and act.player != (state.checkpoint or {}).get("seat", state.active_player):
        reason = "the other player goes on with their turn"                         # (the victim's answer to a Pilfering: the turn's player has the game again, owner 2026-12-18)
    return {"irreversible": bool(reason), "reason": reason, "ignore_token": fork.ignore_token_info(state, act, new), "icon_token": fork.icon_token_info(state, act, new)}


def _keys(value: Any, out: set) -> set:
    if isinstance(value, str):
        if CARD_KEY.fullmatch(value):
            out.add(value)
    elif isinstance(value, list):
        for v in value:
            _keys(v, out)
    elif isinstance(value, dict):
        for k, v in value.items():
            _keys(k, out)
            _keys(v, out)
    return out


def _scrub(value: Any, seen: set) -> Any:
    if isinstance(value, str):
        return HIDDEN if CARD_KEY.fullmatch(value) and value not in seen else value
    if isinstance(value, list):
        return [_scrub(v, seen) for v in value]
    if isinstance(value, dict):
        return {(HIDDEN + str(i) if isinstance(k, str) and CARD_KEY.fullmatch(k) and k not in seen else k): _scrub(v, seen) for i, (k, v) in enumerate(value.items())}
    return value


PILES = ("main_deck", "endgame_deck", "main_discard", "endgame_discard", "base_projects_unused", "discard_order")
OTHER_PRIVATE = projection.OWNER_COUNT + ("initial_offer",)


def _quiet(d: dict, seat: int) -> dict:
    """What is hidden whatever the seat can see elsewhere: the piles (their sizes stay), the other player's hand, endgame cards, storage, pouched cards, initial
    offer and the cards under its cards, the random state, the seed and its deck order, the offers of the draft and of the map choice."""
    for k in PILES:
        if isinstance(d.get(k), list):
            d[k] = [HIDDEN] * len(d[k])
    for p in d.get("players") or []:
        if p.get("seat") != seat:
            for k in OTHER_PRIVATE:
                if isinstance(p.get(k), list):
                    p[k] = [HIDDEN] * len(p[k])
            if p.get("under"):
                p["under"] = {k: [HIDDEN] * len(v) if isinstance(v, list) else HIDDEN for k, v in p["under"].items()}          # (the key is the card in play, public; what lies under it is not)
    d["rng"] = RNG
    d["seed"] = {"tail_seed": 0, "main_order": [], "endgame_order": []}
    d["draft"] = projection._project_draft(d.get("draft"), seat)
    d["map_select"] = projection._project_map_select(d.get("map_select"), seat)
    return d


def seat_state(state: GameState, seat: int, view: dict | None = None, decision: dict | None = None) -> dict | None:
    if state.phase not in PLAYING or ark960.pre_draft(state):
        return None
    if view is None:
        view = projection.project(state, str(seat))
    if decision is None:
        decision = projection.decision(state, seat)
    seen = _keys(view, set()) | _keys(decision, set())
    d = _quiet(state.to_dict(), seat)
    cp = d.get("checkpoint")
    if isinstance(cp, dict) and isinstance(cp.get("state"), dict):
        cp["state"] = _quiet(cp["state"], seat)
    return _scrub(d, seen)


def _sizes(st: GameState) -> tuple:
    return (len(st.main_deck), len(st.endgame_deck))


def _shows_hidden(view: dict, seat: int) -> bool:
    """A `?` where the seat should see a real card: anywhere but the piles and the other player's masked lists (its hand, endgame cards, the cards under its cards)."""
    players = view.get("players") or []
    if '"?' in json.dumps([p for p in players if p.get("seat") == seat]):
        return True
    if '"?' in json.dumps({k: v for k, v in view.items() if k not in ("players", "main_deck", "endgame_deck", "main_discard")}):
        return True
    masked = projection.OWNER_COUNT + ("under", "endgame_card_lines", "endgame_card_pts", "endgame_cards", "initial_offer")
    return any('"?' in json.dumps({k: v for k, v in p.items() if k not in masked}) for p in players if p.get("seat") != seat)


SERVER_EFFECTS = ("assertion", "dominance")      # (whether the move can be taken back, and the question before it, depend on the other player's hand: turns._opponent_holds_base_project)


def _pending_kind(st: GameState, act: Action) -> str:
    if act.kind not in ("choose_effect", "skip_effect") or st.prompt is None:
        return ""
    pending = st.prompt.args.get("pending") or []
    i = act.args.get("index", -1)
    return str(pending[i].get("kind", "")) if isinstance(i, int) and 0 <= i < len(pending) and isinstance(pending[i], dict) else ""


def predict(sd: dict, action: dict, seat: int, names: list) -> dict | None:
    """The move on the seat state: {state, view, decision, label, warnings}, or None (the move must go to the server)."""
    try:
        st = GameState.from_dict(sd)
        act = Action(int(action.get("player", -1)), str(action.get("kind", "")), dict(action.get("args") or {}))
        if act.player != seat or not fork.is_legal(st, act) or _pending_kind(st, act) in SERVER_EFFECTS:
            return None
        new = apply(st, act)
        if new.rng != st.rng or _sizes(new) != _sizes(st) or new.phase not in PLAYING:
            return None
        view = projection.project(new, str(seat))
        mine = projection.decision(new, seat)
        if mine is None or _shows_hidden(view, seat) or '"?' in json.dumps(mine) or projection.decision(new, 1 - seat) is not None:          # (the decision passed to the other player, both decide now, or a card the seat cannot know became visible: in the view, or in the choice, e.g. Adapt's reveal of the endgame deck)
            return None
        view["to_act"] = [seat]
        label = bgalog.texts(st, act, new, names).get(str(seat), "")
        return {"state": _scrub(new.to_dict(), _keys(view, set()) | _keys(mine, set())), "view": view, "decision": mine, "label": label, "warnings": warnings(st, act, new)}
    except Exception:                                                         # noqa: BLE001  (a `?` card the engine could not read, or anything else: the server decides)
        return None
