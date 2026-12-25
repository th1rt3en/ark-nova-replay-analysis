"""The opening of a game that was played before: "Scavenging" (owner 2026-12-23), two players play an existing game again from its start.

`new_game(options)` with `options["opening"]` starts here. The opening is plain JSON (it travels in the options of a live table and in its record, so the game replays through
the usual `new_game` + actions) and says which game it is:

- `{"kind": "log", ...}`: a game of BGA, read off its log (`live/scavenging.py`): the maps, the base projects, the conservation bonuses, the action cards in their first order,
  what each player was offered first in the action card draft (`offers`, None: no draft) and the known order of the decks. The action cards are drafted again and every player
  keeps the cards they like: the same offers and the same dealt cards, not the same choices.
- `{"kind": "moves", "setup": [...]}`: a game of this site: its own options and seed make the same game again, `setup` are its map choices.

The order of the decks is a secret of the table like its seed: it goes into `GameState.seed` (never into the config, which the players' pages may hold: live/local.py).
"""
from ark_nova.engine.actions import Action
from ark_nova.engine.state import ActionCardChoice, ActionCardState, GameConfig, GameState, SeedSpec


def without_opening(options: dict) -> dict:
    return {k: v for k, v in options.items() if k != "opening"}


def begin(options: dict, player_ids: list, tail_seed: int) -> GameState:
    op = options.get("opening")
    kind = op.get("kind") if isinstance(op, dict) else None
    if kind == "moves":
        return _again(options, op, player_ids, tail_seed)
    if kind == "log":
        return _from_log(options, op, player_ids, tail_seed)
    raise ValueError("unknown opening")


def _again(options: dict, op: dict, player_ids: list, tail_seed: int) -> GameState:
    from ark_nova.engine.game import apply, new_game
    st = new_game(without_opening(options), player_ids, tail_seed)
    for a in op.get("setup") or []:
        st = apply(st, Action(int(a["player"]), str(a["kind"]), dict(a.get("args") or {})))
    return st


def _from_log(options: dict, op: dict, player_ids: list, tail_seed: int) -> GameState:
    from ark_nova.engine import draft, map_select
    from ark_nova.engine.game import start_game
    mw = bool(options.get("marine_worlds_flag", True))
    offers = op.get("offers")
    # (the variants the original players kept stay out of the config of a drafted game: they are not the choice of the players of this one)
    cards = [[ActionCardChoice(str(t), 0 if offers else int(v)) for t, v in seat] for seat in op["action_cards"]]
    config = GameConfig(marine_worlds=mw, player_ids=list(player_ids), maps=[str(m) for m in op["maps"]], base_projects=list(op["base_projects"]), game_mode="original", action_cards=cards,
                        conservation_bonuses=op["conservation_bonuses"], draft_action_cards=bool(offers), confirm_turns=bool(options.get("confirm_turns", False)),
                        strict_actions=bool(options.get("strict_actions", False)), peaceful=bool(options.get("peaceful", False)))
    map_select.check_given(config, config.maps, played_before=True)
    state = start_game(config, SeedSpec(tail_seed=tail_seed, main_order=list(op["main_order"]), endgame_order=list(op["endgame_order"])))
    if offers:
        first = [[str(v) for v in seat] for seat in offers]
        dealt = first[0] + first[1]
        if [len(x) for x in first] != [draft.DEAL, draft.DEAL] or len(set(dealt)) != len(dealt) or not set(dealt) <= set(draft.all_variants()):
            raise ValueError("the offers of the action card draft are not valid")
        state.draft["offers"] = first
        state.draft["pool"] = [v for v in draft.all_variants() if v not in dealt]
        for p in state.players:                                       # (their order is shown when the draft is over, `draft._finish`)
            p.action_cards = [ActionCardState(type=t) for t in draft.ACTION_TYPES]
    return state
