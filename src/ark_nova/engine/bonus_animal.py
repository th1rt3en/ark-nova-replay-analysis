"""The placement bonuses of map T2 (Tournament 2): when the space is covered during the player's own turn, one animal of the hand may be played at once (owner 2026-12-23), and
- `play-animal-discount` {value: 6}: it costs that much money less (with every other discount, never below 0);
- `play-animal-appeal`: half of its printed appeal is gained on top, rounded down (as Shark Attack counts it);
- `play-animal-ignore`: one of its conditions is ignored (never the rock / water of the enclosure).

A break is nobody's turn: a bonus covered there (the free size-2 enclosure of the income) is lost for good. It is no Animals action: nothing of the Animals card counts (its strength, its
variant, Waza Small Animal Program) but its level, which an animal may ask for as a condition. What the animal does "after finishing" waits for the end of the action that is going on.
The bonus is the pending effect `bonus_animal` ({type, n}); it is optional, its move is `play_animal` with the effect's `index`.
"""
from ark_nova.engine import animals_action
from ark_nova.engine.actions import Action

TYPES = ("play-animal-discount", "play-animal-appeal", "play-animal-ignore")
KIND = "bonus_animal"


def lost(state, b: dict | None) -> bool:
    """The bonus is covered while it is nobody's turn (the income of a break): it gives nothing."""
    return bool(b) and b["type"] in TYPES and (state.current_action or {}).get("type") == "break"


def effect(b: dict, seat: int) -> dict:
    return {"kind": KIND, "source": "bonus", "type": b["type"], "n": int(b.get("value") or 1), "optional": True, "player": seat}


def _args(p) -> dict:
    """The play's arguments, as an Animals action has them: only the level of the player's own card."""
    return {"level": max((c.level for c in p.action_cards if c.type == "animals"), default=1), "strength": 0, "played": [], "variant": 0}


def legal(state, e: dict, i: int, seat: int) -> list:
    p = state.players[seat]
    level = _args(p)["level"]
    out = []
    for k in sorted(set(p.hand)):
        if not k.startswith("A") or not animals_action.conditions_met(state, seat, k, level, e) or animals_action.cost(state, seat, k, 0, e) > p.money:
            continue
        base = {"index": i, "card": k, "from_display": False}
        out += [Action(seat, "play_animal", {**base, "x": x, "y": y}) for x, y in animals_action.enclosure_options(state, seat, k)]
        if animals_action.flock_free(state, seat, k):
            out.append(Action(seat, "play_animal", {**base, "flock": True}))
    return out


def play(state, action: Action) -> None:
    from ark_nova.engine import effects
    p = state.players[action.player]
    pending = state.prompt.args["pending"]
    i = action.args.get("index")
    if not isinstance(i, int) or not 0 <= i < len(pending) or pending[i]["kind"] != KIND or pending[i].get("player", state.prompt.player) != p.seat:
        raise effects.IllegalEffect("no placement bonus that plays an animal")
    e = pending[i]
    if action not in legal(state, e, i, p.seat):
        raise effects.IllegalEffect(f"that animal cannot be played now: {action.args}")
    if state.current_action is None:                             # (after the action, e.g. a Marketing token used among its last effects: what the animal leaves for "after finishing" is collected here, `game._resume_after_effects`)
        state.current_action = {"seat": p.seat, "type": "window", "strength": 0, "after": [], "late": True}
    new = animals_action.put_into_zoo(state, action, _args(p), e)
    pending[i + 1:i + 1] = [{**x, "player": x.get("player", p.seat)} for x in new]
    effects._done(state, i)
