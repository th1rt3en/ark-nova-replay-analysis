"""Confirm, undo and restart for live play (`GameConfig.confirm_turns`; docs/live_game_plan.md 5.3 and 5.4).

A live turn does not pass by itself: after the player's last effect the engine waits at the prompt `confirm_turn`; the player may then `confirm_turn` (the turn passes: display
refill, break, the next player) or take back what they did. Everything stays a pure function of the state:

- `GameState.checkpoint` = `{"turn", "seat", "state": <the state when the checkpoint was made>, "actions": [the actions since]}`. It is made when a player's turn starts, and
  made again after every action that cannot be taken back (`irreversible`: cards were drawn or shuffled, or a secret choice was made; the rules of
  `data_manual/planning/reversibility.json`). It is dropped when the turn is confirmed.
- `undo_last` = the checkpoint state with all its actions but the last applied again (the engine is deterministic, so this is exactly the state before that action);
  `restart_turn` = the checkpoint state. Both are ordinary actions of the player, so a stored game replays through them without special cases, and the history is never deleted.
- A move after an irreversible one cannot reach back past it: the checkpoint is the state right after it.
- The other player's moves are never taken back: a move of the seat whose turn it is not, and a move that gives the other seat something to decide (the scoring card
  discard of both players, a Pilfering), end the undo. So does a move that opens an effect whose choices name hidden cards (Adapt: the scoring cards to draw; Horse
  Whisperer: the petting zoo animals in the discard pile), else the player could look at them and take the move back.
"""
import copy

from ark_nova.engine.actions import Action
from ark_nova.engine.state import GameState, Phase

PLAYING = (Phase.TURN, Phase.FINAL_TURNS)
SECRET_EFFECTS = ("pilfer", "tutor", "wave", "waza", "ability_draw")      # effects whose choice shows hidden information
SHOWN_CHOICES = ("adapt", "search_discard", "scavenge", "assertion")      # effects whose cards are known as soon as they are open (the opening ends the undo): the choice among them teaches nothing and can be taken back
FREE_KINDS = ("undo_last", "restart_turn")


def irreversible(before: GameState, action: Action, after: GameState) -> str:
    """Why the turn cannot be taken back past this action (cards drawn or shuffled, a secret choice), '' when it can."""
    if action.kind == "choose_effect" and before.prompt is not None:
        pending = before.prompt.args.get("pending") or []
        i = action.args.get("index", -1)
        e = pending[i] if isinstance(i, int) and 0 <= i < len(pending) else {}
        if e.get("kind") == "reveal" and action.args.get("reveal"):
            return "cards are revealed from the deck"
        if e.get("kind") == "pilfer" and action.args.get("start"):
            started = any(x.get("kind") == "pilfer" and x.get("started") for x in ((after.prompt.args.get("pending") or []) if after.prompt is not None else []))
            return "the other player has to answer the Pilfering now" if started else ""          # (not hit: nothing is learned, it can be taken back)                                  # (Hunter / Perception / Scuba Dive: the player learns the cards)
        if e.get("kind") == "reveal" and e.get("revealed") and before.rng == after.rng:
            return ""                                                                  # (the choice among the revealed cards: nothing new is learned, it can be taken back)
        if e.get("kind") in SHOWN_CHOICES and action.args.get("reveal"):               # Adapt / Resistance, Horse Whisperer, Scavenging, Assertion: the move that shows the cards (effects.py `SHOWN_FIRST`)
            if e.get("kind") == "assertion":
                return "it shows which base project the opponent took with Assertion" if _opponent_holds_base_project(before, action.player) else ""
            return "cards of a hidden pile are shown"
    shown = action.kind == "choose_effect" and before.rng == after.rng and _pending_kind(before, action) in SHOWN_CHOICES          # (Adapt / Resistance take their scoring cards off the deck with the discard, but they were listed since the opening)
    if not shown and (before.rng != after.rng or len(before.main_deck) != len(after.main_deck) or len(before.endgame_deck) != len(after.endgame_deck)):
        return "cards are drawn from a deck"
    if action.kind in ("choose_effect", "skip_effect") and before.prompt is not None:
        pending = before.prompt.args.get("pending") or []
        i = action.args.get("index", -1)
        kind = str(pending[i].get("kind", "")) if isinstance(i, int) and 0 <= i < len(pending) else ""
        if action.kind == "skip_effect" and kind == "search_discard":
            return ""                                                                  # (Horse Whisperer with no Petting Zoo animal in the discard pile: nothing is learned)
        if any(w in kind for w in SECRET_EFFECTS):
            return "a hidden choice is made (" + kind.replace("_", " ") + ")"
        if kind == "dominance" and action.kind == "choose_effect" and _opponent_holds_base_project(before, action.player):
            return "it shows which base project the opponent took with Dominance"          # (Dominance tells only when it is applied whether the Primates project is still there)
    born = _new_effects(before, after)                                             # (an Adapt / Horse Whisperer / Scavenging / Assertion that opens shows nothing yet: its own reveal move ends the undo, above)
    if before.checkpoint is None:
        return ""                                                                    # (no turn to take back: the setup, a break discard)
    if before.config.one_player:
        return ""                                                                    # (a fork / the sandbox: the same person decides for both seats, the other seat's decision can be taken back with the turn; owner 2026-12-09)
    owner = before.checkpoint.get("seat", before.active_player)                    # (the player whose moves can be taken back: the turn's, or in a break the one whose income it is)
    if action.player != owner:
        return "it is the other player's choice"                                     # (the scoring card discard, a Pilfering: the player whose turn it is never takes it back)
    if any(e.get("player") is not None and e.get("player") != owner and not (e.get("kind") == "pilfer" and before.config.confirm_turns) for e in born):          # (live play: a Pilfering waits for its own start move)
        return "the other player has to decide now"                                  # (the scoring card discard of both players, a Pilfering: a choice that is not the turn's player's to undo)
    return ""


SHOWING_EFFECTS = ("adapt", "search_discard", "scavenge")      # effects whose cards are named once they are revealed (their reveal move ends the undo)


def _pending_kind(state: GameState, action: Action) -> str:
    pr = state.prompt
    pending = (pr.args.get("pending") or []) if pr is not None else []
    i = action.args.get("index", -1)
    return str(pending[i].get("kind", "")) if isinstance(i, int) and 0 <= i < len(pending) else ""


def _new_effects(before: GameState, after: GameState) -> list:
    """The pending effects of `after`'s prompt that were not pending before the action (by kind, player and source). Only public facts decide whether an effect is
    there (the play of a card, a track space), so the reason never hints at a hidden card."""
    def pending(st):
        pr = st.prompt
        return list((pr.args.get("pending") or []) if pr is not None and pr.kind == "effects" else [])
    seen: dict = {}
    for e in pending(before):
        k = (e.get("kind"), e.get("player"), e.get("source"))
        seen[k] = seen.get(k, 0) + 1
    out = []
    for e in pending(after):
        k = (e.get("kind"), e.get("player"), e.get("source"))
        if seen.get(k, 0):
            seen[k] -= 1
        else:
            out.append(e)
    return out


def _opponent_holds_base_project(state: GameState, seat: int) -> bool:
    """The other player has taken a base project into their hand (Assertion / Dominance): the unused projects an Assertion lists, or whether the Primates project is
    still there, would tell what it was."""
    held = set(state.base_projects) | set(state.base_projects_unused)
    from ark_nova import data
    base = {k for k, c in data.cards_by_key().items() if k.startswith("P") and c.get("deck") == "base_project"}
    return any(k in base and k not in held for k in state.players[1 - seat].hand)


def make_checkpoint(state: GameState, seat: int | None = None, in_break: bool = False) -> dict:
    d = copy.deepcopy(state.to_dict())                        # (a copy: `to_dict` shares the prompt's lists and dicts with the state, which later moves change in place)
    d["checkpoint"] = None                                    # (the checkpoint does not hold the one before it)
    return {"turn": state.turn, "seat": state.active_player if seat is None else seat, "state": d, "actions": [], **({"break": True} if in_break else {})}


def _in_break(state: GameState) -> bool:
    return (state.current_action or {}).get("type") == "break"


def _income_seat(state: GameState) -> int | None:
    """The player whose break income has just been laid out (their appeal income is still pending), else None."""
    pr = state.prompt
    if not _in_break(state) or pr is None or pr.kind != "effects":
        return None
    return next((e.get("player", pr.player) for e in pr.args.get("pending") or [] if e.get("kind") == "income_appeal"), None)


def _dict(action: Action) -> dict:
    return {"player": action.player, "kind": action.kind, "args": copy.deepcopy(action.args)}


def track(old: GameState, action: Action, new: GameState) -> None:
    """After an action: keep the checkpoint of the turn up to date (`new` is changed)."""
    if not new.config.confirm_turns:
        return
    if action.kind == "confirm_turn":
        new.checkpoint = None
    elif new.checkpoint is not None and new.phase in PLAYING and old.phase in PLAYING:
        if irreversible(old, action, new):
            new.checkpoint = make_checkpoint(new, new.checkpoint.get("seat"), in_break=bool(new.checkpoint.get("break")))          # (the same owner: the turn's player, or the one whose break income it is)
        else:
            new.checkpoint["actions"].append(_dict(action))
    if new.checkpoint is not None and new.checkpoint.get("break") and not _in_break(new):
        new.checkpoint = None                                 # the break is over: its income cannot be taken back any more
    s = _income_seat(new)
    if new.phase in PLAYING and s is not None and s != _income_seat(old) and not (new.checkpoint is not None and new.checkpoint.get("break") and new.checkpoint.get("seat") == s):
        new.checkpoint = make_checkpoint(new, s, in_break=True)          # a player's break income starts: it can be taken back until it is done (owner 2026-12-05: the take menu of Science Lab and the like)
    pr = new.prompt
    if new.phase in PLAYING and new.checkpoint is None and pr is not None and pr.kind == "choose_action_card" and not pr.args and new.current_action is None:
        new.checkpoint = make_checkpoint(new)                 # a turn starts


def rewind_actions(state: GameState) -> list[Action]:
    """`undo_last` and `restart_turn` of the player whose turn it is, when there is something to take back."""
    cp = state.checkpoint
    pr = state.prompt
    if not state.config.confirm_turns or cp is None or not cp["actions"] or pr is None or state.phase not in PLAYING or pr.player != cp.get("seat", state.active_player):
        return []
    return [Action(pr.player, "undo_last", {}), Action(pr.player, "restart_turn", {})]


def rewind(state: GameState, action: Action) -> GameState:
    """The state after `undo_last` / `restart_turn`: rebuilt from the checkpoint."""
    from ark_nova.engine.game import IllegalAction, apply
    if action not in rewind_actions(state):
        raise IllegalAction("there is nothing to take back")
    cp = state.checkpoint
    st = GameState.from_dict(cp["state"])
    st.checkpoint = {**{k: v for k, v in cp.items() if k not in ("state", "actions")}, "state": copy.deepcopy(cp["state"]), "actions": []}          # (a break's checkpoint keeps its `break` mark)
    if action.kind == "undo_last":
        for a in cp["actions"][:-1]:
            st = apply(st, Action(int(a["player"]), a["kind"], dict(a.get("args") or {})))
    return st
