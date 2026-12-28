"""Engine entry points. Setup is implemented; the turn rules arrive in phase 2-4 of the plan.

API (all pure, no I/O):
    initial_state(config, seed) -> GameState        decks built, players created, nothing dealt
    start_game(config, seed)    -> GameState        + initial deal and map start effects; waiting for the initial discards
    legal_actions(state)        -> list[Action]     for the current phase
    apply(state, action)        -> GameState        returns a new state; raises IllegalAction
"""
import contextlib
import contextvars
import copy
import dataclasses
from itertools import combinations

from ark_nova import data
from ark_nova.data import map_quirks
from ark_nova.engine import ark960, gamestats, ruleset, turns, draft, map_select, map_rules, breaks, endgame, icons, marks, sponsor_variants, venom, animals_action, association, bonus_animal, bonuses, build_action, card_programs, cards_action, effects, sponsors_action, tracks, recorder, order
from ark_nova.engine.board import board, board_of, neighbours
from ark_nova.engine.actions import Action
from ark_nova.engine.cards import ensure_main_deck, search_deck
from ark_nova.engine.rng import Rng, build_deck
from ark_nova.engine.state import (
    ActionCardChoice, ActionCardState, Building, DISPLAY_SIZE, GameConfig, GameState, Phase, PlayerState, Prompt, Result, SeedSpec,
    STATE_VERSION, Token, clone, played,
)

ACTION_TYPES = ("animals", "association", "build", "cards", "sponsors")
HAND_DEAL = 8
ENDGAME_DEAL = 2
INITIAL_DISCARD = 4
START_MONEY = 25
MAX_X_TOKENS = 5
BREAK_AT = 9          # the break starts when the break token reaches this position (2 players)


class IllegalAction(Exception):
    pass


def deck_cards(deck: str, marine_worlds: bool, promo: bool = False) -> list[str]:
    """Card keys of one of the three decks ('main', 'endgame', 'base_project') for a game. `promo`: with the promo cards (`GameConfig.promo_cards`), which are inactive otherwise."""
    keys = []
    for key, card in data.cards_by_key().items():
        if card["deck"] != deck or not (card["active"] or (promo and card["source"] == "promo")):
            continue
        if card["source"] == "marine_worlds" and not marine_worlds:
            continue
        keys.append(key)
    return sorted(keys)


PLACEHOLDER_ID = 9000                # token ids from here are the engine's own (a replay swaps them for BGA's ids when it meets them)


def _initial_tokens(seat: int) -> list[Token]:
    """Association workers: 3 in the supply, 1 in reserve (BGA `setupPlayer`)."""
    return [Token(PLACEHOLDER_ID + 10 * seat + i, "worker", loc) for i, loc in enumerate(["supply_1", "supply_2", "supply_3", "reserve"])]


def _initial_buildings(map_id: str, seat: int) -> list[Building]:
    """Map 13 (Drawing Board) starts with a free 2-space enclosure on the two centre spaces; map A with an idle 3-space enclosure and a kiosk
    (`start_buildings` of the map's geometry)."""
    out = [Building(id=PLACEHOLDER_ID + 100 + seat, type="size-2", x=4, y=5, rotation=0)] if map_id == "13" else []
    for i, b in enumerate(data.map_by_id(map_id)["geometry"].get("start_buildings", [])):
        out.append(Building(id=1 + 2 * seat + i, type=b["type"], x=b["x"], y=b["y"], rotation=b["rotation"]))      # (BGA numbers them 1, 2 for the first player and 3, 4 for the second)
    return out


def _standard_action_cards(tail_seed: int) -> list:
    """The standard action cards of a new game: Animals always starts at strength 1 (base game rule), the other four are shuffled for each player (a stream of its own, so the decks keep their order)."""
    rng = Rng(tail_seed + 7919)
    out = []
    for _ in range(2):
        rest = [x for x in ACTION_TYPES if x != "animals"]
        rng.shuffle(rest)
        out.append([ActionCardChoice(x) for x in ["animals"] + rest])
    return out


def initial_state(config: GameConfig, seed: SeedSpec) -> GameState:
    """Decks built and players created; nothing is dealt yet."""
    if len(config.player_ids) != 2 or len(config.maps) not in (0, 2):
        raise ValueError("exactly 2 players are supported")
    base = deck_cards("base_project", config.marine_worlds)
    if len(config.base_projects) != 3 or len(set(config.base_projects)) != 3 or not set(config.base_projects) <= set(base):
        raise ValueError("base_projects must be 3 distinct base projects valid for this game")
    rng = Rng(seed.tail_seed)
    if config.draft_action_cards and not config.marine_worlds:
        raise ValueError("the action card draft belongs to Marine Worlds")
    if config.action_cards:
        choices = config.action_cards
    elif config.draft_action_cards:                            # the order of the action cards is only drawn when the draft is over (`draft._finish`)
        choices = [[ActionCardChoice(x) for x in ACTION_TYPES] for _ in range(2)]
    else:
        choices = _standard_action_cards(seed.tail_seed)
    state = GameState(
        version=STATE_VERSION,
        config=config,
        seed=seed,
        rng=0,
        main_deck=build_deck(deck_cards("main", config.marine_worlds, config.promo_cards), seed.main_order, rng),
        endgame_deck=build_deck(deck_cards("endgame", config.marine_worlds), seed.endgame_order, rng),
        conservation_options={th: list(bs) for th, bs in (config.conservation_bonuses or {}).items()},
        board_tokens=association.initial_board(config.marine_worlds),
        base_projects=list(config.base_projects),
        base_projects_unused=[k for k in base if k not in config.base_projects],
        players=[
            PlayerState(seat=i, map_id=config.maps[i] if config.maps else "", money=START_MONEY, appeal=i, reputation=1,      # 0 / 1 appeal for the first / second player
                        action_cards=[ActionCardState(type=c.type, variant=c.variant) for c in choices[i]],
                        tokens=_initial_tokens(i), buildings=_initial_buildings(config.maps[i], i) if config.maps else [])
            for i in range(2)
        ],
    )
    state.rng = rng.state
    return state


def start_game(config: GameConfig, seed: SeedSpec) -> GameState:
    """A new game: the map selection first when the config has no `maps`, then the action card draft when `config.draft_action_cards` (Marine Worlds),
    then the initial deal."""
    state = initial_state(config, seed)
    if not config.maps:
        map_select.begin(state)
        return state
    continue_setup(state)
    return state


def continue_setup(state: GameState) -> None:
    """The maps are known: the action card draft (Marine Worlds) or the initial deal comes next. Ark960: the study time comes first (`engine/ark960.py`)."""
    if state.config.game_mode == ark960.MODE:
        ark960.begin_study(state)
    elif state.config.draft_action_cards:
        draft.begin(state)
    else:
        deal_initial(state)


def assign_maps(state: GameState, maps: list) -> None:
    """The maps that were selected: the zoos get their map (and its starting buildings)."""
    state.config = dataclasses.replace(state.config, maps=list(maps))
    for i, p in enumerate(state.players):
        p.map_id = maps[i]
        p.buildings = _initial_buildings(maps[i], i)


def new_game(options: dict, player_ids: list, tail_seed: int = 0) -> GameState:
    """A new game from the options of the lobby: `{"game_mode": "original" | "random-mirrored" | "free-select" (default random-mirrored),
    "marine_worlds_flag": true | false (default true), "maps_to_exclude": [3, "3a", 11, "T1"] (default []), "map_options": {"pack1": bool, "pack2": bool, "bdw": bool, "alt": "off" | "include" | "replace"} (default: the maps 1-8), "bdw_maps": the old flag of the BDW maps = map_options.bdw, "promo_cards": true | false (default false: Capybara and Promotion Team in the deck), "peaceful": true | false (default false: the hostile abilities, see GameConfig.peaceful), "maps": [map of seat 0, map of seat 1] (chosen before the table, by a tournament's map procedure: `map_select.begin_given`)}`. The 3 base projects are drawn at random; a Marine
    Worlds game drafts the action cards after the maps. "rules": the ruleset of the game (engine/ruleset.py, default none)."""
    unknown = set(options) - {"game_mode", "marine_worlds_flag", "maps_to_exclude", "confirm_turns", "strict_actions", "custom_map", "bdw_maps", "map_options", "peaceful", "promo_cards", "maps", "rules", "ark_choose", "opening"}
    if unknown:
        raise ValueError(f"unknown options {sorted(unknown)}")
    if options.get("opening") is not None:                                # (a game that was played before, played again from its start: engine/opening.py)
        from ark_nova.engine import opening
        return opening.begin(options, player_ids, tail_seed)
    mw = bool(options.get("marine_worlds_flag", True))
    rng = Rng(tail_seed + 104729)
    base = deck_cards("base_project", mw)
    rng.shuffle(base)
    mode = options.get("game_mode", map_select.DEFAULT_MODE)
    if mode not in map_select.MODES:
        raise ValueError(f"game_mode must be one of {list(map_select.MODES)}")
    config = GameConfig(marine_worlds=mw, player_ids=list(player_ids), maps=[], base_projects=sorted(base[:3]), game_mode=mode, conservation_bonuses=bonuses.draw_conservation_bonuses(Rng(tail_seed + 31337), mw),
                        maps_to_exclude=[str(m) for m in options.get("maps_to_exclude") or []], draft_action_cards=mw, confirm_turns=bool(options.get("confirm_turns", False)), strict_actions=bool(options.get("strict_actions", False)),
                        custom_map=options.get("custom_map"), map_options=map_select.normalize(options.get("map_options"), bool(options.get("bdw_maps", False))),
                        peaceful=bool(options.get("peaceful", False)), promo_cards=bool(options.get("promo_cards", False)), rules=ruleset.normalize(options.get("rules")), ark_choose=bool(options.get("ark_choose", False)) and mode == ark960.MODE)
    if options.get("maps") is not None:
        map_select.check_given(config, options["maps"])
        state = initial_state(config, SeedSpec(tail_seed=tail_seed))
        map_select.begin_given(state, options["maps"])
        return state
    return start_game(config, SeedSpec(tail_seed=tail_seed))


def deal_initial(state: GameState) -> None:
    """Initial deal (seat order: the first player gets the top cards), map start effects, then wait for the initial discards."""
    deal_cards(state)
    start_initial_discard(state)


def after_draft(state: GameState) -> None:
    """The action card draft is over (Ark960 without Marine Worlds: the study time): the initial deal. An Ark960 game that began before 24 December 2026 was dealt its cards before the
    study time: it keeps them."""
    if any(p.hand for p in state.players):
        start_initial_discard(state)
    else:
        deal_initial(state)


def deal_cards(state: GameState) -> None:
    for p in state.players:
        p.hand = [state.main_deck.pop(0) for _ in range(HAND_DEAL)]
        p.endgame_hand = [state.endgame_deck.pop(0) for _ in range(ENDGAME_DEAL)]
    for p in state.players:                       # Map 14: find a person sponsor at the start of the game
        if p.map_id == "14":
            found = search_deck(state.main_deck, ("person", None))
            if found:
                p.hand.append(found)
    for p in state.players:                       # the whole hand (8 cards, 9 with a Map 14 sponsor) is offered for the discard
        p.initial_offer = list(p.hand)


def start_initial_discard(state: GameState) -> None:
    state.phase = Phase.SETUP
    state.prompt = Prompt(kind="initial_discard", player=0, args={"count": INITIAL_DISCARD})


def harbor_ready(state: GameState, seat: int, hand: bool = True) -> bool:
    """Maps 4 / 4a, Commercial Harbor: once during the player's own turn (at any time) one hand card can be discarded for 3 money, while the
    harbor is connected (a building on the adjacent space (0, 11)). The turn is not over when the action card is back on slot 1 (the engine already passes
    it on): the sale is still possible until the next player acts (`turn_window`; BGA: 27 of the 35 sales of the sample logs come then), in live play until
    the turn is confirmed (the turn waits at `confirm_turn`, the player is still the active one). A break is nobody's turn: never during a break or while
    it waits to start (BGA: none of the 35 sales), except by the player whose turn triggered it, at that turn's Confirm."""
    p = state.players[seat]
    own = state.active_player == seat                      # the turn is running; otherwise it has just ended and the next player has not acted yet
    ca = state.current_action or {}
    if ca.get("type") == "break" or (state.prompt is not None and state.prompt.kind in ("break_window", "final_window")):
        initiator = ca.get("seat") if ca.get("type") == "break" else state.prompt.player
        if not (initiator == seat and p.flags.get("turn_window") and not p.flags.get("post_break") and not state.config.confirm_turns):
            return False                                   # (a break is nobody's turn: before, `turn_window` offered the sale to both players during the break's income and discards)
        # the player whose turn triggered the break: the turn is not over until it is confirmed (BGA: the Sell button stays at the turn's Confirm, before the break).
        # Live play waits at `confirm_turn` before the break starts; a fork has already started it, so the sale is offered to that player only (the page shows it
        # in the turn's Confirm gate only); it changes nothing in the break (no rule of the break reads the card or the 3 money; the hand limit is counted again)
    turn = state.turn if own else state.turn - 1
    return (state.phase in (Phase.TURN, Phase.FINAL_TURNS) and (own or (bool(p.flags.get("turn_window")) and not p.flags.get("post_break") and not state.config.confirm_turns)) and p.map_id in ("4", "4a") and (bool(p.hand) or not hand)
            and p.flags.get("harbor_turn", -1) != turn
            and any((0, 11) in build_action.footprint(b.type, b.x, b.y, b.rotation) for b in p.buildings if build_action.knows_shape(b.type)))


def _harbor_sell(state: GameState, action: Action) -> None:
    p = state.players[action.player]
    card = action.args.get("card")
    if not harbor_ready(state, p.seat) or card not in p.hand:
        raise IllegalAction("the Commercial Harbor cannot sell that card now")
    p.hand.remove(card)
    state.main_discard.append(card)
    p.flags["harbor_turn"] = state.turn if state.active_player == p.seat else state.turn - 1
    _gain(state, p.seat, money=3, s2_bonus=False)          # (the sale is no money of the Sponsors action: 765101523 turn 42)
    gamestats.not_income(state, p.seat, 3)                 # (the replay's table counts a sale as money gained, not as income)
    gamestats.map_count(state, p.seat, "harbor_money", 3)
    ca = state.current_action
    if (ca and ca.get("seat") == p.seat and ca.get("type") == "sponsors" and ca.get("variant") == 2 and state.prompt is not None
            and state.prompt.kind == "sponsors_play" and not state.prompt.args.get("played") and not state.prompt.args.get("broke")):
        ca["s2_done"] = True                                # a sale before the action's first step uses up the Sponsors (2) bonus: no bonus follows (605229700 turns 49 and 73)
    venom.pay_late(state, p.seat)                          # (a Venom that the player could not pay at the end of the turn is taken after the sale)
    if state.prompt is not None and state.prompt.kind == "cards_discard" and state.prompt.player == p.seat and len(p.hand) < state.prompt.args["count"]:
        state.prompt.args["count"] = len(p.hand)             # the sale was one of the cards that had to be discarded: only the cards that are left are owed
        if not p.hand:
            _end_turn(state)
    if state.prompt is not None and state.prompt.kind == "effects":          # a sale in the break window can satisfy the hand limit
        pend = state.prompt.args["pending"]
        for i, e in enumerate(pend):
            if e["kind"] == "break_discard" and e.get("player") == p.seat:
                e["n"] = len(p.hand) - breaks.hand_limit(p)
                if e["n"] <= 0:
                    effects._done(state, i)
                break


def free_buttons(state: GameState, seat: int) -> list[dict]:
    """The buttons of the free actions of `seat` beside the move bar (the viewer's right dock, owner 2026-12-08): what is shown and whether it can be used now
    (`on`; shown but not `on` = paled out). Shown on the player's own turn, or whenever usable: the notepad tokens owned (Marketing, Extra Shift), map 11's Unstore,
    map T1's discard (unlocked, not used this turn, while the action card is chosen), the Commercial Harbor's sale (maps 4 / 4a: connected, not used this turn).
    Only for the viewer: no rule reads it."""
    pr = state.prompt
    if pr is None or state.phase not in (Phase.TURN, Phase.FINAL_TURNS):
        return []
    p = state.players[seat]
    ca = state.current_action or {}
    own = (state.active_player == seat and pr.player == seat and ca.get("type") != "break"
           and pr.kind not in ("break_window", "final_window"))
    out = []
    usable = {a.args.get("token") for a in bonuses.token_actions(state, p)}
    for t in dict.fromkeys(t.type for t in p.tokens if t.type in bonuses._TOKEN_EFFECT):
        if own or t in usable:
            out.append({"kind": "token", "token": t, "on": t in usable})
    if p.map_id == "11":
        on = bool(p.stored) and bonuses.unstore_window(state, p)
        if own or on:
            out.append({"kind": "unstore", "on": on})
    if (pr.kind == "choose_action_card" and pr.player == seat and not pr.args.get("xback") and p.map_id == "T1"
            and p.flags.get("bonus_used", 0) & 1 and not p.flags.get("t1_used")):
        out.append({"kind": "t1", "on": bool(p.hand)})
    if harbor_ready(state, seat, hand=False):
        out.append({"kind": "harbor", "on": bool(p.hand)})
    return out


_LEGAL_MEMO: contextvars.ContextVar = contextvars.ContextVar("legal_memo", default=None)
_APPLYING: contextvars.ContextVar = contextvars.ContextVar("ark_nova_applying", default=0)          # (depth of `apply` calls in progress: the state being built changes between the checks, nothing is kept then; per request, like `_CHECKING`)


@contextlib.contextmanager
def legal_memo():
    """Inside it `legal_actions` of a state object is worked out once (the live service asks for the moves of the same position about 5 times per move:
    the check, the bar of each seat, the step's options). Only for callers that change no state while it runs; the engine's own inner calls are never kept."""
    if _LEGAL_MEMO.get() is not None:
        yield
        return
    token = _LEGAL_MEMO.set({})
    try:
        yield
    finally:
        _LEGAL_MEMO.reset(token)


def legal_actions(state: GameState) -> list[Action]:
    """Legal actions for the current prompt (in setup: for both players), plus the free actions of the zoo map and, in live play, taking the turn back."""
    memo = _LEGAL_MEMO.get()
    if memo is None or _APPLYING.get() or _CHECKING.get() or _STOP_CHECK.get():
        return _legal_actions(state)
    hit = memo.get(id(state))
    if hit is None or hit[0] is not state:
        hit = (state, _legal_actions(state))                # (the state is kept so its id is not reused while the memo lives)
        memo[id(state)] = hit
    return list(hit[1])


def _legal_actions(state: GameState) -> list[Action]:
    acts = _legal_all(state)
    stopped = animals_stopped(state, acts) + venom_stopped(state, acts)
    return [a for a in acts if a not in stopped] if stopped else acts


def venom_stopped(state: GameState, acts: list[Action] | None = None) -> list[Action]:
    """The moves refused because the 2 money for Venom could not be paid after them (engine/venom.py `stopped`; a game played in the page only)."""
    if state.prompt is None or not played(state.config) or _STOP_CHECK.get() or _CHECKING.get() or not venom.owes(state.players[state.active_player]):
        return []
    memo = None if _APPLYING.get() else _LEGAL_MEMO.get()                    # (inside `legal_memo` the search runs once per position: `legal_actions` and the page's list of moves both ask)
    key = ("venom", id(state))
    if memo is not None and key in memo and memo[key][0] is state:
        return list(memo[key][1])
    token = _STOP_CHECK.set(_STOP_CHECK.get() + 1)
    try:
        out = venom.stopped(state, acts if acts is not None else _legal_all(state))
    finally:
        _STOP_CHECK.reset(token)
    if memo is not None:
        memo[key] = (state, out)
    return list(out)


def venom_unpaid(state: GameState) -> bool:
    """The turn cannot be confirmed: 2 money for Venom are due and not there (only Undo and Restart are left)."""
    if state.prompt is None or state.prompt.kind != "confirm_turn" or _STOP_CHECK.get() or not venom.owes(state.players[state.prompt.player]):
        return False
    token = _STOP_CHECK.set(_STOP_CHECK.get() + 1)
    try:
        return venom.unpaid(state)
    finally:
        _STOP_CHECK.reset(token)


_STOP_CHECK: contextvars.ContextVar = contextvars.ContextVar("ark_nova_stop_check", default=0)          # (depth of the check below in progress, per request: a module-wide counter was shared by the API's worker threads, so a check of one table switched off the check of another, Marine Worlds browser audit 2026-12-15)


def animals_stopped(state: GameState, acts: list[Action] | None = None) -> list[Action]:
    """The moves refused because the Animals action under way could not play an animal (owner 2026-12-10, BGA's rule): in a game played in the page, before the first
    animal and while no animal can be played, every move that cannot be taken back (a card drawn from the deck, cards revealed ...) is refused; the page shows
    "Action stopped" for them (replay/fork.py `encode_actions`, `blocked`). Moves that can be taken back stay: the player tries them or takes the turn back."""
    from ark_nova.engine import animals_action
    if not played(state.config) or _STOP_CHECK.get() or state.current_action is None or state.current_action.get("type") != "animals":
        return []
    a = animals_action.action_args(state)
    if a is None or a.get("played"):
        return []
    seat = state.current_action.get("seat", state.prompt.player)
    if animals_action.can_play_any(state, seat):
        return []
    token = _STOP_CHECK.set(_STOP_CHECK.get() + 1)
    try:
        out = []
        for x in (acts if acts is not None else _legal_all(state)):
            if x.player != seat or x.kind in ("undo_last", "restart_turn"):
                continue
            try:
                after = apply(state, x)
            except (IllegalAction, NotImplementedError):
                continue
            if turns.irreversible(state, x, after):
                out.append(x)
        return out
    finally:
        _STOP_CHECK.reset(token)


def _legal_all(state: GameState) -> list[Action]:
    acts = _prompt_actions(state) + turns.rewind_actions(state)
    if state.prompt is not None and state.phase in (Phase.TURN, Phase.FINAL_TURNS):
        for p in state.players:
            acts = acts + bonuses.token_actions(state, p)
            if p.stored and bonuses.unstore_window(state, p):
                acts = acts + [Action(p.seat, "unstore", {"card": c}) for c in dict.fromkeys(p.stored)]
            if state.prompt.kind == "choose_action_card" and state.prompt.player == p.seat and not state.prompt.args.get("xback") and map_rules.t1_discard_possible(p):
                acts = acts + [Action(p.seat, "t1_discard", {"card": c}) for c in sorted(set(p.hand))]          # (map T1: once a turn a hand card is discarded for +1 strength of the action card chosen next, a move of its own as BGA logs it)
            if harbor_ready(state, p.seat):
                acts = acts + [Action(p.seat, "harbor_sell", {"card": c}) for c in dict.fromkeys(p.hand)]
            if state.phase in (Phase.TURN, Phase.FINAL_TURNS) and not state.config.confirm_turns and venom.can_pay(state, p) and state.prompt.player == p.seat:
                acts = acts + [Action(p.seat, "pay_venom", {})]          # the "pay Venom" button: at any time of the own turn
        pr = state.prompt
        fin = _CARD_FINISH.get(pr.kind)
        if fin is not None and not any(a.player == pr.player and a.kind not in _FREE_ACTIONS and a.kind not in ("undo_last", "restart_turn") for a in acts) \
                and not (pr.kind == "animals_play" and played(state.config) and not pr.args.get("played") and turns.rewind_actions(state)) \
                and not (pr.kind == "association_tasks" and strict_actions(state) and not pr.args.get("done")
                         and any(a.player == pr.player and a.kind == "use_token" and a.args.get("token") == "bonus-extra-shift" for a in acts)):
            acts = acts + [Action(pr.player, fin, {})]            # nothing but free actions is left (they were used up without making a move): the action can be ended, as at the table
            # (strict: an Association action chosen with no free worker must use the Extra Shift token to take one back; live play can still take the choice back)
    base = _revealed_first(state, acts)
    out = order.guard(state, order.focus_filter(state, base), apply)        # (a game played in the page: a building's placement bonuses first, and no move that leaves a sponsor's building without a place, engine/order.py)
    if not played(state.config) or _decides(state, out):                    # (a replay: both filters change nothing)
        return out
    if _decides(state, base):
        return base                                                         # (a safety net: these two rules only order the moves, they never leave the player without one; if they would, the moves come back unfiltered)
    pr = state.prompt                                                       # (nothing at all: a sponsor's building without a place, which effects.legal never skips in a game played in the page; only if the
    return base + [Action(pr.player, "skip_effect", {"index": i}) for i, e in enumerate(pr.args.get("pending") or [])          #  check of engine/order.py ever failed: the game goes on instead of freezing)
                   if e["kind"] == "build" and e.get("player", pr.player) == pr.player]


def _decides(state: GameState, acts: list[Action]) -> bool:
    """The player of an effects prompt has a move besides the free actions and taking the turn back (anything else: True)."""
    pr = state.prompt
    if pr is None or pr.kind != "effects":
        return True
    if any(e.get("kind") == "pilfer" and e.get("started") for e in pr.args.get("pending") or []):
        return True                                                         # (a started Pilfering: the victim decides, the turn's player waits)
    return any(a.player == pr.player and a.kind not in _FREE_ACTIONS and a.kind not in turns.FREE_KINDS for a in acts)


def _revealed_first(state: GameState, acts: list[Action]) -> list[Action]:
    """Live play: the cards a Hunter / Perception / Scuba Dive revealed lie on top of the draw pile until the choice is made. Until then the only moves of their player are
    that choice and taking the turn back: a second reveal or a card from the deck would read the same cards (or, once one is kept, the next ones, never revealed: a peek
    that could be taken back; live audit 4 December 2026, two Hunters of one animal). The other seat's own decisions (a scoring card discard) are not held up."""
    pr = state.prompt
    if not state.config.confirm_turns or pr is None or pr.kind != "effects":
        return acts
    open_ = {i: e.get("player", pr.player) for i, e in enumerate(pr.args.get("pending") or []) if e.get("kind") == "reveal" and e.get("revealed")}
    waiting = {e["to"] for e in pr.args.get("pending") or [] if e.get("kind") == "pilfer" and e.get("started")}
    if waiting:                                                             # (a started Pilfering: the player of the animal resolves nothing more until the victim has answered, owner 2026-12-21)
        acts = [a for a in acts if a.player not in waiting]
    if not open_:
        return acts
    seats = set(open_.values())
    return [a for a in acts if a.player not in seats or a.kind in turns.FREE_KINDS
            or (a.kind == "choose_effect" and open_.get(a.args.get("index")) == a.player)]


def _prompt_actions(state: GameState) -> list[Action]:
    if state.phase is Phase.SETUP and state.map_select is not None and state.map_select["stage"] != "done":
        return map_select.legal(state)
    if state.phase is Phase.SETUP and state.study is not None and not all(state.study["ready"]):
        return ark960.legal_study(state)
    if state.phase is Phase.SETUP and state.draft is not None and state.draft["stage"] != "done":
        return draft.legal(state)
    if state.phase is Phase.SETUP:
        return [Action(p.seat, "initial_discard", {"cards": list(c)})
                for p in state.players if p.initial_offer
                for c in combinations(p.initial_offer, INITIAL_DISCARD)] + [Action(p.seat, "undo_initial", {}) for p in state.players if p.initial_undo]
    pr = state.prompt
    if pr is None:
        return []
    if pr.kind == "final_window":
        return [Action(pr.player, "finish_game", {})]
    if pr.kind == "break_window":
        return [Action(pr.player, "start_break", {})]
    if pr.kind == "confirm_turn":
        return [] if venom_unpaid(state) else [Action(pr.player, "confirm_turn", {})]
    p = state.players[pr.player]
    if pr.kind == "choose_action_card":
        only = pr.args.get("only")
        may_skip = p.x_tokens < MAX_X_TOKENS                      # putting a card back for an X token is not allowed with 5 X tokens (the rules; BGA too): not "back without the token"
        if pr.args.get("xback"):                                 # a Multiplier after an X-back: only another X-back (an action and an X-back never mix), or Pass (skip_extra)
            return [Action(p.seat, "skip_action", {"type": pr.args["type"]}) for _ in [0] if may_skip] + [Action(p.seat, "skip_extra", {})]
        if pr.args.get("hypnosis"):                              # one of the first 3 cards of the other player
            cs = [Action(p.seat, "choose_action_card", {"type": c.type, "spend": k, "hypnosis": True})
                  for c in state.players[1 - p.seat].action_cards[:3] for k in range(0, p.x_tokens + 1)]
            hyp = (_with_moves(state, cs) if played(state.config) else cs)          # (the opponent's Animals card only when an animal can be played with it: owner 2026-12-10)
            hyp = hyp + [Action(p.seat, "skip_action", {"type": c.type, "hypnosis": True}) for c in state.players[1 - p.seat].action_cards[:3] if may_skip]       # (put it back on slot 1 for an X token)
            if hyp and played(state.config):                     # a game played in the page: once Hypnosis is used, an action (or an X-back) must be taken; passing it is the Pass of the effect (owner 2026-12-10)
                return hyp
            return hyp + [Action(p.seat, "skip_extra", {})]
        chosen =[Action(p.seat, "choose_action_card", {"type": c.type, "spend": k})
                  for c in p.action_cards if only is None or c.type in only for k in range(0, p.x_tokens + 1)]
        chosen = _with_moves(state, chosen)                       # an action card without any legal move cannot be chosen (it can still be put back: `skip_action`)
        if only is not None:                                     # a second action: Action: X can be declined (not put back for an X token), Determination can put any action back
            if pr.args.get("optional"):
                return chosen + [Action(p.seat, "skip_extra", {})]
            backs = [Action(p.seat, "skip_action", {"type": c.type}) for c in p.action_cards if c.type in only if may_skip]
            if (chosen or backs) and played(state.config):         # Determination: the second action must be taken (or an X-back) in a game played in the page (owner 2026-12-10)
                return chosen + backs
            return chosen + [Action(p.seat, "skip_extra", {})] + backs
        return chosen + [Action(p.seat, "skip_action", {"type": c.type}) for c in p.action_cards if may_skip]          # (a turn always has a card to play: Cards, or Sponsors' break for money; a Multiplier on the card: another X-back follows, `_end_turn`)
    if pr.kind == "cards_take":
        acts = []
        a = pr.args
        top = 0 if venom.blocked(state, p.seat) else min(a["remaining"], len(state.main_deck) + len(state.main_discard))      # (an empty draw pile is reshuffled from the discard pile when the cards are drawn)
        for k in ([top] if cards_action.deck_only(a["level"]) and top else range(1, top + 1)):          # (an unupgraded Cards action draws all its cards at once)
            acts.append(Action(p.seat, "take_cards", {"mode": "deck", "count": k}))
        reach = [c for c in state.display[:cards_action.reputation_range(p.reputation)] if c]
        if not cards_action.deck_only(a["level"]):
            acts += [Action(p.seat, "take_cards", {"mode": "range", "card": c}) for c in reach]
        if a["snap"] and a["taken"] == a.get("snapped", 0) and a.get("snaps_left", 1) > 0:       # snapping ignores the reputation range (verified on the logs)
            snaps = [Action(p.seat, "take_cards", {"mode": "snap", "card": c}) for c in dict.fromkeys(state.display) if c]
            if a.get("snapped"):                                 # a second snap: nothing else is possible any more (or none: the action ends)
                return snaps + [Action(p.seat, "skip_snap", {})]
            acts += snaps
        elif a.get("snapped"):
            return []
        return acts
    if pr.kind == "build_place":
        return _build_actions(state, p)
    if pr.kind == "sponsors_play":
        return _sponsor_actions(state, p)
    if pr.kind == "effects":
        return effects.legal(state, p)
    if pr.kind == "animals_play":
        return animals_action.legal(state, p)
    if pr.kind == "association_tasks":
        return association.legal(state, p)
    if pr.kind == "cards_discard":
        return [Action(p.seat, "discard_cards", {"cards": list(c)}) for c in combinations(sorted(set(p.hand)), min(pr.args["count"], len(p.hand)))]      # (never more cards than the hand holds: a sale or a played sponsor may have used them)
    raise NotImplementedError(f"prompt {pr.kind!r} is not implemented yet")


def _sponsor_actions(state: GameState, p) -> list[Action]:
    a = state.prompt.args
    acts = [Action(p.seat, "play_sponsor", {"card": k, "from_display": d})
            for k, d in sponsors_action.playable(state, p.seat, a["level"], a["left"], p.money)
            if (a["level"] >= 2 or not a["played"]) and not a.get("broke")]
    if not a["played"] and not a.get("broke"):
        acts.append(Action(p.seat, "sponsor_break", {}))
    else:
        acts.append(Action(p.seat, "finish_sponsors", {}))
    return acts + sponsor_variants.legal(state, p)


BUILD_EXTRA_COST = {1: 3, 2: 2}       # Pavilion / Kiosk Build: the additional pavilion / kiosk costs 3 at level I, 2 at level II
TERRAIN_COST = 2                       # Terrain Build, level I: covering a rock / water space costs 2 more; level II: it gives 2 money
EXTRA_TYPE = {1: "pavilion", 2: "kiosk"}


def _build_rules(p, a) -> dict:
    rules = dict(_player_rules(p))
    if a.get("variant") == 4 and not a.get("terrain_used"):
        rules["terrain_hexes"] = 1
    return rules


def _engineer_cost(a, t: str) -> int:
    """Engineer repeats a kind that was built; the additional kiosk / pavilion of Build variant 1 / 2 was paid at the extra price, so its copy is too."""
    return BUILD_EXTRA_COST[a["level"]] if t == a.get("extra_type") and t not in a["placed"] else build_action.cost(t)


def _build_actions(state: GameState, p, only=None) -> list[Action]:
    """The building placements (and `finish_build`); `only` limits the types that are looked at (a quick check whether any move exists)."""
    a = state.prompt.args
    bd = board_of(p)
    mine = [(b.type, b.x, b.y, b.rotation) for b in p.buildings]
    rules = _build_rules(p, a)
    variant = a.get("variant", 0)
    acts = []
    for t, size in build_action.SIZES.items():
        if only is not None and t not in only:
            continue
        if t in build_action.AQUARIUMS and not state.config.marine_worlds:      # aquariums belong to Marine Worlds
            continue
        if t in build_action.UNIQUE and any(b.type == t for b in p.buildings):
            continue
        again = variant == 3 and a["level"] >= 2 and t.startswith("size-")        # +1 Build, level II: several identical standard enclosures
        normal = size <= a["remaining"] and (t not in a["placed"] or again) and not (a["level"] < 2 and a["placed"])
        extra = variant in EXTRA_TYPE and EXTRA_TYPE[variant] == t and not a.get("extra_used")
        engineer = ("S217" in p.sponsors and not a.get("engineer_used") and (t in a["placed"] or t == a.get("extra_type")) and (t.startswith("size-") or t in ("kiosk", "pavilion")))      # Engineer: 1 more of the same kind at the normal cost
        if not normal and not extra and not engineer:
            continue
        for x, y, k in build_action.valid_placements(bd, mine, t, a["level"], rules):
            if p.map_id == "BDW3":                                # the fee of the map; a Water / Rock Build of level II pays one space
                tcost = map_rules.terrain_fee(p, t, build_action.footprint(t, x, y, k), 1 if variant == 4 and a["level"] >= 2 and not a.get("terrain_used") else 0)
            else:
                tcost = TERRAIN_COST if _covers_terrain(bd, t, x, y, k) and variant == 4 and a["level"] == 1 and "S219" not in p.sponsors else 0
            if normal and build_action.cost(t) + tcost <= p.money:
                acts.append(Action(p.seat, "place_building", {"type": t, "x": x, "y": y, "rotation": k}))
            if extra and BUILD_EXTRA_COST[a["level"]] <= p.money:
                acts.append(Action(p.seat, "place_building", {"type": t, "x": x, "y": y, "rotation": k, "extra": True}))
            if engineer and _engineer_cost(a, t) + tcost <= p.money:
                acts.append(Action(p.seat, "place_building", {"type": t, "x": x, "y": y, "rotation": k, "engineer": True}))
    if a["placed"] or a.get("extra_used"):
        acts.append(Action(p.seat, "finish_build", {}))
    return acts


def _covers_terrain(bd, t: str, x: int, y: int, k: int) -> bool:
    return any(bd.terrain[c] != "plain" for c in build_action.footprint(t, x, y, k) if c in bd.terrain)


def apply(state: GameState, action: Action) -> GameState:
    """Returns a new state. Raises IllegalAction for an illegal action and NotImplementedError for rules not written yet."""
    token = _APPLYING.set(_APPLYING.get() + 1)
    try:
        return _apply_top(state, action)
    finally:
        _APPLYING.reset(token)


def _apply_top(state: GameState, action: Action) -> GameState:
    if action.kind in turns.FREE_KINDS:                    # live play: take the turn back
        return turns.rewind(state, action)
    if action.kind == "undo_initial":                      # live play: the choice of the starting hand is taken back (nothing is counted for it)
        return _undo_initial(state, action)
    if action.kind == "concede":                           # a player gives up: the game is over at once (not among the legal actions: the live service offers it)
        return _concede(state, action)
    if action.kind == "skip_turn":                         # BGA: a player ran out of time and is kicked, the turn passes with nothing done (replays; not among the legal actions)
        if state.prompt is None or state.prompt.kind != "choose_action_card" or state.prompt.player != action.player or state.phase not in (Phase.TURN, Phase.FINAL_TURNS):
            raise IllegalAction("a turn can only be skipped before an action card is chosen")
        new = clone(state)
        new.prompt = None
        _finish_turn_now(new, action.player, kicked=True)
        return new
    scores = gamestats.scores(state)
    booked = [st["booked"] for st in state.stats] or [0] * len(state.players)
    carried = len(getattr(state, "auto_gains", ()))
    new = _apply(state, action)
    venom.at_confirm(new)
    if hasattr(new, "auto_gains"):                       # (the gains of sponsors that pay at once, for the log of this step only: they are not part of the saved state)
        new.auto_gains = new.auto_gains[carried:]
    gamestats.account_points(new, scores, booked, state.current_action)
    gamestats.card_flow(state, new)
    turns.track(state, action, new)
    return new


def _concede(state: GameState, action: Action) -> GameState:
    if state.phase is Phase.OVER or not 0 <= action.player < len(state.players):
        raise IllegalAction("the game cannot be conceded now")
    new = clone(state)
    gamestats.ensure(new)
    new.phase = Phase.OVER
    new.prompt = None
    new.current_action = None
    new.checkpoint = None
    sc = endgame.scores(new)
    new.result = Result(scores=sc, winner=1 - action.player if len(sc) == 2 else None, conceded=action.player)
    return new


def _apply(state: GameState, action: Action) -> GameState:
    new = clone(state)
    gamestats.ensure(new)
    if new.phase is Phase.SETUP and action.kind == "choose_map":
        try:
            map_select.apply(new, action)
        except map_select.MapSelectError as ex:
            raise IllegalAction(str(ex)) from None
        return new
    if new.phase is Phase.SETUP and action.kind in ("study_ready", "study_unready"):
        try:
            ark960.apply_study(new, action)
        except ark960.Ark960Error as ex:
            raise IllegalAction(str(ex)) from None
        return new
    if new.phase is Phase.SETUP and action.kind in ("draft_pick", "draft_keep"):
        try:
            draft.apply(new, action)
        except draft.DraftError as ex:
            raise IllegalAction(str(ex)) from None
        return new
    if new.phase is Phase.SETUP and action.kind == "initial_discard":
        _initial_discard(new, action)
        if new.players[action.player].initial_undo:
            new.players[action.player].initial_undo["stats"] = copy.deepcopy(state.stats)          # (the counters before the choice)
        return new
    if action.kind == "use_token":                        # a free action with a token of the notepad
        bonuses.use_token(new, action)
        return new
    if action.kind == "harbor_sell":                     # a free action of the zoo map, possible at any time of the player's own turn
        _harbor_sell(new, action)
        return new
    if action.kind == "pay_venom":                       # the player pays for Venom when they like during their turn
        venom.pay_now(new, action.player)
        return new
    if action.kind == "t1_discard":                      # map T1: a hand card for +1 strength of the next action card (once in the turn); the +1 waits in the flag `t1_bonus` until the card is chosen
        p = new.players[action.player]
        pr_ = new.prompt
        if pr_ is None or pr_.kind != "choose_action_card" or pr_.player != action.player or pr_.args.get("xback") or not map_rules.t1_discard_possible(p) or action.args.get("card") not in p.hand:
            raise IllegalAction("no Map T1 discard now")
        p.hand.remove(action.args["card"])
        new.main_discard.append(action.args["card"])
        p.flags["t1_used"] = 1
        p.flags["t1_bonus"] = 1
        gamestats.map_count(new, p.seat, "t1_discards")
        return new
    if action.kind == "unstore":                         # map 11 (Caves): a stored card goes back into the hand, a free action during the player's own turn
        p = new.players[action.player]                   # (`cards`: several stored cards at once, one move as BGA makes it, its pUnstoreCard carries a list (owner 2026-12-10); `legal_actions` offers one per card)
        keys = action.args.get("cards") if "cards" in action.args else [action.args.get("card")]
        rest = list(p.stored)
        if not isinstance(keys, list) or not keys or not bonuses.unstore_window(new, p):
            raise IllegalAction("that card cannot be taken out of the storage now")
        for k in keys:
            if k not in rest:
                raise IllegalAction("that card cannot be taken out of the storage now")
            rest.remove(k)
        for k in keys:
            p.stored.remove(k)
            p.hand.append(k)
        return new
    pr = new.prompt
    if pr is not None and pr.kind == "effects" and action.player != pr.player and any(e.get("player") == action.player for e in pr.args["pending"]):
        pass                                             # the other player has an effect to resolve too (endgame card discard)
    elif pr is None or action.player != pr.player:
        raise IllegalAction("it is not this player's decision")
    handler = _TURN_HANDLERS.get((pr.kind, action.kind))
    if handler is None:
        raise IllegalAction(f"{action.kind} is not possible while the prompt is {pr.kind}")
    had_focus = pr.kind == "effects" and any(e.get("focus") and e.get("player", pr.player) == action.player for e in pr.args["pending"])
    resolving = pr.kind == "effects" and action.kind in order.RESOLVES
    focus_before = order.ids(new) if had_focus or resolving else None
    try:
        handler(new, action)
    except effects.IllegalEffect as ex:
        raise IllegalAction(str(ex))
    if focus_before is not None and (had_focus or new.prompt is pr):
        order.tag_new(new, focus_before, cards=had_focus)                     # (what an effect leads to is decided first, in a view of its own: a placement bonus's Store -> the Store effect, a Marketing -> the sponsor's effects,
        # a conservation gain -> the 2 conservation choice; only while the same effects prompt goes on: a prompt opened after the last effect, a break's incomes, gets nothing; engine/order.py)
    late = (new.current_action or {}).get("late_token") if (new.current_action or {}).get("type") == "break" else None
    if late is not None and not (new.prompt is not None and new.prompt.kind == "effects" and any(e.get("player") == late for e in new.prompt.args["pending"])):
        new.current_action.pop("late_token")                # the token of the first player is done: its gaps are refilled now (927726814 turn 60)
        _refill_display(new)
    icons.sync_all(new)
    return new


# ---- turn: choosing an action card, the Cards action, end of turn -----------------------------------------------------

def _choose_action_card(state: GameState, action: Action) -> None:
    p = state.players[action.player]
    flush_refill(state)
    for q in state.players:
        venom.pay_late(state, q.seat)
        q.flags.pop("turn_window", None)
        q.flags.pop("post_break", None)
    args = state.prompt.args
    spend = int(action.args.get("spend", 0))
    hypnosis = bool(action.args.get("hypnosis"))               # Hypnosis: an action card of the other player at strength 1-3
    if hypnosis and not args.get("hypnosis"):
        raise IllegalAction("no hypnosis now")
    owner = state.players[1 - p.seat] if hypnosis else p
    idx = next((i for i, c in enumerate(owner.action_cards) if c.type == action.args["type"]), None)
    if idx is None or (hypnosis and idx > 2):
        raise IllegalAction("no such action card")
    if not 0 <= spend <= p.x_tokens:
        raise IllegalAction("cannot spend that many X tokens")
    card = owner.action_cards[idx]
    if hypnosis and not map_quirks.hypnosis_runs_variant(state.config.table_id, card.type, card.variant):         # (older BGA tables: a hypnotised card does its plain action only, except for the variants that always ran)
        card = dataclasses.replace(card, variant=0)
    only = args.get("only")
    if only is not None and card.type not in only:
        raise IllegalAction(f"the second action must be one of {only}")
    supported = ((card.type == "cards" and card.variant in cards_action.SUPPORTED_VARIANTS)
                 or (card.type == "sponsors")
                 or (card.type == "association")
                 or (card.type == "build")
                 or (card.type == "animals"))
    if not supported:
        raise NotImplementedError(f"action card {card.type} variant {card.variant} is not implemented yet")
    if args.get("repeat"):                                      # Multiplier: the action once more, using up a token
        if "Multiplier" not in card.tokens:
            raise IllegalAction("no Multiplier token left")
        card.tokens.remove("Multiplier")
    t1 = 1 if p.flags.pop("t1_bonus", 0) else 0                 # map T1: the +1 of the discard made before (`t1_discard`), for this action only
    penalty = venom.strength_penalty(card)
    if args.get("repeat"):                                      # a Multiplier repetition: the Constriction token stays on the card until the last one (the logs discard it after the chain, 656418283 turn 57)
        penalty = p.flags.get("repeat_penalty", 0)
    if "Multiplier" in card.tokens:
        p.flags["repeat_penalty"] = penalty
    else:
        p.flags.pop("repeat_penalty", None)
    strength = max(1, idx + 1 + map_rules.strength_bonus(owner, idx + 1) + spend + t1 - penalty)              # Constriction: -2 strength (on a hypnotised card too)
    if not hypnosis:
        venom.remove_tokens(p, card, state=state)
    p.x_tokens -= spend
    gamestats.xtokens(state, p.seat, -spend)
    if spend:
        recorder.mark(state, "xspend")                        # (fork / sandbox: a board per log line, recorder.py)
    gamestats.count(state, p.seat, "actions", sub=card.type)
    carry = args.get("carry") or {}
    state.current_action = {"seat": p.seat, "type": card.type, "variant": card.variant, "level": card.level,
                            "slot": idx + 1, "strength": strength, "after": list(carry.get("after") or []), "extra": carry.get("extra"),
                            "appeal_start": [q.appeal for q in state.players]}
    if hypnosis:
        state.current_action.update(owner=owner.seat, hypnosis=True, extra=carry.get("extra"))          # (the next extra action of the animals that were played goes on after the hypnotised one: 627743200 turn 61)
    if card.type == "build":
        state.prompt = Prompt(kind="build_place", player=p.seat, args={
            "level": card.level, "remaining": strength + (1 if card.variant == 3 else 0), "placed": [], "variant": card.variant})
        return
    if card.type == "association":
        association.open_action(state, p.seat, card.level, strength, card.variant)
        return
    if card.type == "animals":
        animals_action.open_action(state, p.seat, card.level, strength, card.variant)
        return
    if card.type == "sponsors":
        state.prompt = Prompt(kind="sponsors_play", player=p.seat, args={
            "level": card.level, "strength": strength, "left": sponsors_action.budget(card.level, strength), "played": [],
            "variant": card.variant})
        return
    cards_action.open_action(state, p, card, strength)


def advance_break(state: GameState, seat: int, n: int) -> None:
    """The break token moves; reaching the last space gives the player an X token at once (the break itself starts after the turn)."""
    before = state.break_position
    state.break_position = min(BREAK_AT, before + n)
    if n > 0:
        gamestats.count(state, seat, "advances", n)
        recorder.mark(state, "break")                        # (fork / sandbox: a board per log line, recorder.py)
    if before < BREAK_AT <= state.break_position:
        _gain(state, seat, x_tokens=1)


def _pay(state: GameState, p, n: int, kind: str | None = None) -> None:
    p.money -= n
    gamestats.spent(state, p.seat, n, kind)


def _gain(state: GameState, seat: int, *args, **kwargs) -> None:
    _gain_now(state, seat, *args, **kwargs)
    recorder.mark(state, "gain")                              # (fork / sandbox: a board per log line, recorder.py)


def _gain_now(state: GameState, seat: int, money: int = 0, appeal: int = 0, x_tokens: int = 0, reputation: int = 0,
          conservation: int = 0, s2_bonus: bool = True, source: str | None = None) -> None:
    """Resource gains with the track rules: appeal 113 and X tokens 5 (gains above a limit are lost), reputation up to 15 with the
    track bonuses on the way (excess reputation becomes appeal), conservation up to 41 (the 2/5/8/10 choices are not implemented)."""
    p = state.players[seat]
    ca = state.current_action
    if s2_bonus and money > 0 and ca and ca.get("seat") == seat and ca.get("type") == "sponsors" and ca.get("variant") == 2 and not ca.get("s2_done"):
        ca["s2_done"] = True                                # Money Sponsors (2): the first money of the action comes with extra money
        money += sponsor_variants.S2_BONUS[ca["level"]]
    p.money += money
    gamestats.money(state, seat, money)
    appeal_before = p.appeal
    p.appeal = tracks.clamp_appeal(p.appeal + appeal)
    gamestats.sponsor_points(state, seat, source, p.appeal - appeal_before)          # (`source`: the sponsor that gives the gain)
    x_before = p.x_tokens
    p.x_tokens = min(MAX_X_TOKENS, p.x_tokens + x_tokens)
    gamestats.xtokens(state, seat, p.x_tokens - x_before)
    if conservation:
        old = p.conservation
        p.conservation = tracks.clamp_conservation(old + conservation)
        gamestats.sponsor_points(state, seat, source, p.conservation - old)
        for t in tracks.BONUS_THRESHOLDS:
            if old < t <= p.conservation:
                bonuses.threshold_reached(state, seat, t)
    if reputation:
        old = p.reputation
        p.reputation = min(bonuses.reputation_cap(p), old + reputation)
        for step in range(old + 1, p.reputation + 1):
            bonus = tracks.REPUTATION_BONUSES.get(step, {})
            if played(state.config):                                # (a game played in the page: the X token / conservation of the track are buttons "[icon] Reputation", owner 2026-12-10)
                for res_, key_ in (("xtoken", "xtoken"), ("conservation", "conservation")):
                    if bonus.get(key_):
                        bonuses.defer(state, {"kind": "gain", "source": "reputation track", "res": res_, "n": bonus[key_], "label": "Reputation bonus", "optional": False, "player": seat})
            else:
                _gain(state, seat, x_tokens=bonus.get("xtoken", 0), conservation=bonus.get("conservation", 0))
            if bonus.get("upgrade"):
                bonuses.defer(state, {"kind": "upgrade", "player": seat, "source": "reputation track", "optional": False})
            if bonus.get("worker"):
                if state.config.confirm_turns:                      # live play and the sandbox: a button of its own, "Gain a worker"
                    bonuses.defer(state, {"kind": "gain_worker", "player": seat, "source": "reputation track", "optional": False})
                else:
                    bonuses.hire_worker(state, seat)
            if bonus.get("take"):
                bonuses.defer(state, {"kind": "take", "source": "reputation track", "optional": False, "player": seat})
        if old + reputation > bonuses.reputation_cap(p) == tracks.MAX_REPUTATION:      # beyond the end of the track: 1 appeal per point lost
            excess = old + reputation - tracks.MAX_REPUTATION                         # (at 9 until the Cards action is upgraded nothing is paid: logs)
            if state.conservation_options.get("99"):                                  # Marine Worlds: one point may be traded for the bonus on 16 reputation
                bonuses.defer(state, {"kind": "rep_bonus", "player": seat, "optional": True, "source": "maxing out reputation"})
                excess -= 1
            if excess and played(state.config):                       # (the appeal for the points beyond 15: a button "[appeal] Reputation", owner 2026-12-10)
                bonuses.defer(state, {"kind": "gain", "source": "reputation track", "res": "appeal", "n": excess, "label": "Reputation bonus", "optional": False, "player": seat})
            elif excess:
                _gain(state, seat, appeal=excess)


def _place_building(state: GameState, action: Action) -> None:
    p = state.players[action.player]
    a = state.prompt.args
    t, x, y, k = action.args["type"], int(action.args["x"]), int(action.args["y"]), int(action.args["rotation"])
    if t not in build_action.SIZES:
        raise NotImplementedError(f"building type {t} is not implemented yet")
    if t in build_action.AQUARIUMS and not state.config.marine_worlds:
        raise IllegalAction("aquariums need Marine Worlds")
    if Action(p.seat, "place_building", dict(action.args)) not in _build_actions(state, p):
        if t in build_action.UNIQUE and any(b.type == t for b in p.buildings):
            raise IllegalAction(f"only one {t} per player")
        raise IllegalAction(f"{t} cannot be placed at {(x, y, k)} (or not enough size / money, or the type was used in this action)")
    for name, why in card_programs.UNSUPPORTED_IN_BUILD.items():
        if name in p.sponsors:
            raise NotImplementedError(f"Build action with {why}")
    bd = board_of(p)
    variant = a.get("variant", 0)
    if action.args.get("extra"):                          # the additional pavilion / kiosk of Pavilion / Kiosk Build
        _pay(state, p, BUILD_EXTRA_COST[a["level"]], "buildings")
        a["extra_used"] = True
        a["extra_type"] = t
    elif action.args.get("engineer"):                     # Engineer: one more building of a kind that was built, at the normal cost (the strength is not used)
        _pay(state, p, _engineer_cost(a, t), "buildings")
        a["engineer_used"] = True
    else:
        _pay(state, p, build_action.cost(t), "buildings")
        a["remaining"] -= build_action.SIZES[t]
        a["placed"].append(t)
    fee = None
    if p.map_id == "BDW3":                                # Enigma Isle: the map pays for terrain; Water / Rock Build level I adds nothing, level II makes one space free and gives 2 money
        free = 1 if variant == 4 and a["level"] >= 2 and not a.get("terrain_used") and _covers_terrain(bd, t, x, y, k) else 0
        fee = map_rules.terrain_fee(p, t, build_action.footprint(t, x, y, k), free)
        if free:
            a["terrain_used"] = True
            _gain(state, p.seat, money=2)
    elif variant == 4 and _covers_terrain(bd, t, x, y, k) and not ("S219" in p.sponsors and a["level"] == 1):  # Terrain Build: 2 more at level I (not with the Diversity Researcher, who may build over water and rock anyway: 854263310 turn 37), level II: gain 2 money
        first_terrain = not a.get("terrain_used")
        a["terrain_used"] = True
        if a["level"] == 1:
            _pay(state, p, TERRAIN_COST, "buildings")
        elif first_terrain:
            _gain(state, p.seat, money=2)                  # (level II pays the 2 money once in the action: 801481122 turn 60)
    _put_building(state, p.seat, t, x, y, k, terrain_fee=fee)
    more = [x for x in _build_actions(state, p) if x.kind == "place_building"]
    if a["level"] < 2 and a["placed"]:                    # level I: one building, only the additional one of Pavilion / Kiosk Build may follow (the extra one may also come first)
        more = [x for x in more if x.args.get("extra") or x.args.get("engineer")]
    if not more and harbor_ready(state, p.seat):           # Commercial Harbor: a sale (3 money) may pay for one more building, the player ends the action (869053695 turn 41)
        p.money += 3
        later = [x for x in _build_actions(state, p) if x.kind == "place_building"]
        if a["level"] < 2 and a["placed"]:
            later = [x for x in later if x.args.get("extra") or x.args.get("engineer")]
        p.money -= 3
        if later:
            _open_effects(state, p.seat, [], {"kind": "prompt", "prompt_kind": "build_place", "args": a})
            return
    if not more:
        if not _open_effects(state, p.seat, [], {"kind": "prompt", "prompt_kind": "build_place", "args": a, "recheck": True}):
            _end_turn(state)                                # (the money of a placement bonus may allow one more building: checked after its effects)
    elif _open_effects(state, p.seat, [], {"kind": "prompt", "prompt_kind": "build_place", "args": a}):
        return                                              # a card of the placement bonus is taken before the next building


def _player_rules(p) -> dict:
    """Placement rules that come from the player's own cards: Diversity Researcher builds over water and rock and ignores their requirements."""
    rules = {"overbuild": True} if "S219" in p.sponsors else {}
    if p.map_id == "BDW3":                                       # Enigma Isle: anything may go on water and rock (for 1 money a space, `map_rules.terrain_fee`)
        rules["terrain_ok"] = True
    crane = map_rules.crane_hex(p)
    if crane is not None:                                        # Construction Yard: a building may also touch the crane
        rules["crane"] = crane
    return rules


PLACEMENT_VIA_BONUSES = ("bonus-sponsor", "Worker", "upgrade-card", "Partner-Zoo", "appeal", "Fac")


def apply_placement_bonus(state: GameState, seat: int, b: dict, at_once: bool = False, origin: str | None = None) -> None:
    """The effect of one placement bonus that is gained (covered by a building, or chosen with the Archeologist). `origin`: the words of a card take's source in the
    prompt ("Archaeologist"; none = "placement bonus"), text only (bonuses.py `apply_bonus` has the same key)."""
    if b["type"] in bonus_animal.TYPES:                            # map T2: an animal of the hand is played at once; covered in a break the bonus is lost
        if not bonus_animal.lost(state, b):
            bonuses.defer(state, bonus_animal.effect(b, seat))
        return
    _gain(state, seat, money=b["value"] if b["type"] == "money" else 0, x_tokens=b["value"] if b["type"] == "xtoken" else 0,
          reputation=b["value"] if b["type"] == "reputation" else 0)
    if b["type"] == "extra-shift" or (b["type"] == "Worker" and state.players[seat].map_id == "11"):      # Extra Shift takes a worker back from the association board (the hex of map 11, 13 of 13 in the logs, and custom maps). `Worker` on map 11 is the old name of the hex; the notepad Worker hires
        bonuses.defer(state, {"kind": "extra_shift", "source": "map11", "optional": False, "player": seat})
    elif b["type"] == "Worker":                                     # the Worker hex of map A hires a new worker (817617353 turn 38)
        if played(state.config):                                    # (a game played in the page: a button "Worker", owner 2026-12-10; none left: nothing)
            if bonuses.worker_tokens(state.players[seat], "supply_"):
                bonuses.defer(state, {"kind": "gain_worker", "source": "map", "optional": False, "player": seat})
        else:
            bonuses.apply_bonus(state, seat, {"Worker": 1})
    elif b["type"] in PLACEMENT_VIA_BONUSES:                        # the same effects as the conservation / notepad bonuses
        bonuses.apply_bonus(state, seat, {b["type"]: b["value"]})
    if b["type"] == "Mark" and state.current_action is not None and (at_once or state.current_action.get("type") == "break"):      # (a Mark that the Archaeologist picked is marked at once: 801014048 turn 54; in the break there is no end of the action)
        bonuses.defer(state, {"kind": "mark", "source": "map", "optional": False, "player": seat})
    elif b["type"] == "Mark" and state.current_action is not None:  # map 13 / T1: a Mark (the animal ability), resolved at the end of the action (the logs: dozens of Build turns on maps 13 / T1 / 12)
        state.current_action.setdefault("after", []).append({"kind": "mark", "source": "map13", "optional": False})
    if b["type"] == "Scavenging":                                   # map T1: Scavenging 3 (the animal ability)
        from ark_nova.engine import animal_abilities
        for eff in animal_abilities.effects_for(state, seat, "map", "Scavenging", b["value"]):
            bonuses.defer(state, {**eff, "player": seat})
    if b["type"] == "kiosk":                                        # maps 7 / 7a: a free kiosk (the placement rules apply)
        bonuses.defer(state, {"kind": "build", "source": "bonus", "type": "kiosk", "rules": {}, "optional": True, "double": False, "player": seat})
    if b["type"] == "pavilion":                                     # BDW2: a free pavilion (the placement rules apply)
        bonuses.defer(state, {"kind": "build", "source": "bonus", "type": "pavilion", "rules": {}, "optional": True, "double": False, "player": seat})
    if b["type"] == "Digging":                                      # map 10 (Rescue Station): digging, or rescuing an animal (the type keeps its old name: "Digging" = the rescue-enabled one)
        bonuses.defer(state, {"kind": "digging", "source": "map10", "n": b["value"], "optional": False, "rescue": True, "player": seat})
    if b["type"] == "digging-plain":                                # an ordinary Digging X (custom maps): no rescue
        bonuses.defer(state, {"kind": "digging", "source": "map", "n": b["value"], "optional": False, "player": seat})
    if b["type"] == "wave":                                         # map 14: a Wave effect: the first card of the display goes and the display is replenished
        bonuses.defer(state, {"kind": "wave", "source": "map14", "optional": False, "player": seat})
    if b["type"] == "shark-attack":                                 # map 14: Shark Attack 1
        bonuses.defer(state, {"kind": "shark", "source": "map14", "n": b["value"], "optional": True, "player": seat})
    if b["type"] == "adapt":                                        # map 12: Adapt
        bonuses.defer(state, {"kind": "adapt", "source": "map12", "player": seat, "optional": False, "draw": b["value"], "n": b["value"]})
    if b["type"] == "Multiplier":                                   # map 4: a Multiplier token on an action card
        bonuses.defer(state, {"kind": "multiplier", "optional": False, "player": seat})
    if b["type"] == "store":                                        # map 11: a card of the hand may be stored
        bonuses.defer(state, {"kind": "store", "source": "map11", "optional": True, "player": seat})
    if b["type"] == "take-in-range-or-deck":                        # a card from the deck or the reputation range: must be taken, BGA offers no Pass (owner 2026-12-10, BGA screenshot of 960926490);
        for _ in range(b["value"]):                                 # a replay may still pass it (946201490 turn 30 logs no card after the bonus)
            bonuses.defer(state, {"kind": "take", "source": "bonus", "optional": not played(state.config), "player": seat, **({"origin": origin} if origin else {})})
    elif b["type"] == "Clever" and (state.current_action is None or state.current_action.get("type") == "break"):     # a free enclosure of the income covers it: at once (also a building placed by an effect after the action: 755745398 turn 21)
        bonuses.defer(state, {"kind": "slot1", "source": "bonus", "optional": True, "cost": 0, "player": seat})
    elif b["type"] == "Clever" and state.current_action is not None:   # any action card may go to slot 1 at the end of the action
        state.current_action.setdefault("after", []).append({"kind": "slot1", "source": "bonus", "optional": True})


def reposition_building(state: GameState, seat: int, b, x: int, y: int, k: int) -> None:
    """BDW2 (the crane): the occupied enclosure `b` moves to (x, y, k). Only the spaces it was not on before pay their placement bonuses and count for the Hydrologist / Geologist / Archeologist; it keeps its animal."""
    p = state.players[seat]
    bd = board_of(p)
    before = [(o.type, o.x, o.y, o.rotation) for o in p.buildings]
    old = set(build_action.footprint(b.type, b.x, b.y, b.rotation))
    b.x, b.y, b.rotation = x, y, k
    cells = build_action.footprint(b.type, x, y, k)
    new = [c for c in cells if c not in old]
    p.flags.setdefault("built_now", []).append(b.id)                     # (its spaces were not covered before this turn's move: the Hydrologist / Geologist count them)
    gains = [] if "S280" in p.sponsors else build_action.placement_bonuses(bd, new)
    if len(gains) > 1:
        for g_ in gains:
            bonuses.defer(state, {"kind": "pbonus", "bonus": g_, "optional": False, "player": seat})
    else:
        for g_ in gains:
            apply_placement_bonus(state, seat, g_)
    if "S221" in p.sponsors and "S280" not in p.sponsors:               # Archeologist: a border space with a bonus that is gained gives one more free placement bonus
        for _ in range(sum(1 for c in new if c in bd.border for g_ in bd.bonuses.get(c, []) if g_)):
            bonuses.defer(state, {"kind": "archaeologist", "source": "S221", "optional": False, "player": seat})
    hydrologist_geologist(state, seat, new)
    now = [(o.type, o.x, o.y, o.rotation) for o in p.buildings]
    if not build_action.covers_map(bd, before) and build_action.covers_map(bd, now) and not p.flags.get("full_map_paid"):
        _gain(state, seat, appeal=build_action.full_map_appeal(bd.map_id))                   # (BDW2: the bonus is paid once)
        p.flags["full_map_paid"] = True


def hydrologist_geologist(state: GameState, seat: int, cells) -> None:
    """Hydrologist / Geologist: 1 money for every space of a building just placed that is next to a water / rock space. A water / rock space that a
    building of an earlier turn covers is gone, except under an underwater tunnel (a building put back by Reconstruction pays too)."""
    p = state.players[seat]
    bd = board_of(p)
    for sponsor, terrain in (("S241", "water"), ("S242", "rock")):
        if sponsor in p.sponsors:
            now = p.flags.get("built_now", [])[-1:]            # (only the building just placed: a space covered by an earlier building of the same turn is gone too, 665019532 turn 17)
            covered = {c for b in p.buildings if b.id not in now and b.type != "underwater-tunnel" for c in build_action.footprint(b.type, b.x, b.y, b.rotation)}
            _gain(state, seat, money=sum(any(bd.terrain.get(n) == terrain and n not in covered for n in neighbours(c)) for c in cells))


def _put_building(state: GameState, seat: int, t: str, x: int, y: int, k: int, double: bool = False, terrain_fee: int | None = None) -> None:
    """A building goes on the map (paid or free is decided by the caller): placement bonuses (twice with `double`), pavilion appeal,
    the Landscape Gardener's X token, the +7 for covering the whole map."""
    p = state.players[seat]
    bd = board_of(p)
    cells = build_action.footprint(t, x, y, k)
    fee = map_rules.terrain_fee(p, t, cells) if terrain_fee is None else terrain_fee             # BDW3: every building on water / rock pays for it, a free one too
    if fee:
        _pay(state, p, fee, "buildings")
    gains = [] if "S280" in p.sponsors else build_action.placement_bonuses(bd, cells) * (2 if double else 1)      # Reconstruction: no bonuses
    gains = [b for b in gains if not bonus_animal.lost(state, b)]          # (map T2: covered in a break)
    for b in gains:
        if b is None or b["type"] not in ("money", "xtoken", "reputation", "take-in-range-or-deck", "Clever", "conceal", "Digging", "digging-plain", "extra-shift", "Mark", "store", "wave", "shark-attack", "adapt", "Multiplier", "Scavenging", "kiosk", "pavilion") + PLACEMENT_VIA_BONUSES + bonus_animal.TYPES:
            raise NotImplementedError(f"placement bonus {b and b['type']} is not implemented yet")
    before = [(b.type, b.x, b.y, b.rotation) for b in p.buildings]
    areas_before = map_rules.quarters_done(p)
    first_aquarium = t in ("small-aquarium", "large-aquarium") and not any(b.type in ("small-aquarium", "large-aquarium") for b in p.buildings)
    p.buildings.append(Building(id=max([b.id for b in p.buildings], default=0) + 1, type=t, x=x, y=y, rotation=k))
    gamestats.count(state, seat, "kiosks" if t == "kiosk" else "pavilions" if t == "pavilion" else "unique" if t in build_action.UNIQUE_SHAPES else "enclosures")
    p.flags.setdefault("built_now", []).append(p.buildings[-1].id)          # (Hydrologist / Geologist: spaces covered in this turn still count)
    recorder.mark(state, "build")                        # (fork / sandbox: a board per log line, recorder.py)
    if t in ("reptile-house", "large-bird-aviary") or first_aquarium:      # animals played before may move into the new enclosure
        bonuses.defer(state, {"kind": "move_in", "building": [x, y], "optional": True, "player": seat})
    arch_n = sum(1 for c in cells if c in bd.border for b in bd.bonuses.get(c, []) if b and not bonus_animal.lost(state, b)) if "S221" in p.sponsors and "S280" not in p.sponsors else 0          # (the Excavation Site's doubling is for the building's own bonuses: the Archeologist's one is not doubled, 650000006 turn 19)
    focus_before = order.ids(state)                                    # (a game played in the page: what the placement makes is resolved with it, engine/order.py)
    if len(gains) > 1 or (gains and arch_n):                            # several placement bonuses under one building (or one and the Archeologist's extra one): the player chooses the order (each is an effect of its own: an upgrade from the Archeologist's pick may lift the cap of 9 reputation first, 647695434 turn 44)
        for b in gains:
            bonuses.defer(state, {"kind": "pbonus", "bonus": b, "optional": False, "player": seat})
    else:
        for b in gains:
            apply_placement_bonus(state, seat, b)
    for _ in range(sum(1 for c in cells if c in map_rules.hollywood_hexes(p))):      # maps 8 / 8a: covering an H reveals cards until the first sponsor, which joins the hand (an effect of its own: the order with the other draws is the player's)
        bonuses.defer(state, {"kind": "search_sponsor", "optional": False, "player": seat})
    if "S221" in p.sponsors and "S280" not in p.sponsors:               # Archeologist: every border space with a bonus that is gained gives one more free placement bonus of the player's choice
        for _ in range(arch_n):
            bonuses.defer(state, {"kind": "archaeologist", "source": "S221", "optional": False, "player": seat})
    hydrologist_geologist(state, seat, cells)
    for name in sorted(map_rules.quarters_done(p) - areas_before):          # map 13: a completely covered area pays its bonus at once
        map_rules.quarter_bonus(state, seat, name)
    order.tag_new(state, focus_before)
    if t in build_action.AQUARIUMS:                                     # an aquarium is a water icon played into the zoo (Aquarium sponsor: 2 appeal)
        from collections import Counter
        for eff in effects.fire_icon_counter(state, seat, Counter({"Water": 1})):
            bonuses.defer(state, eff)
    if t == "pavilion":
        _gain(state, seat, appeal=1)
        if "S276" in p.sponsors and state.current_action is not None and not state.current_action.get("gardener"):
            state.current_action["gardener"] = True                     # Landscape Gardener: 1 X token per action
            _gain(state, seat, x_tokens=1)
    if bd.map_id not in build_action.NO_FULL_MAP_BONUS and not build_action.covers_map(bd, before)             and build_action.covers_map(bd, before + [(t, x, y, k)])             and not (bd.map_id == "BDW2" and p.flags.get("full_map_paid")):
        _gain(state, seat, appeal=build_action.full_map_appeal(bd.map_id))
        p.flags["full_map_paid"] = True                                                      # (BDW2: the bonus is paid once, a repositioned enclosure cannot earn it again)


def _put_sponsor_tokens(state: GameState, p, k: str) -> None:
    """Breeding Cooperation / Breeding Program: 2 player cubes on the card; Okapi Stable: 3."""
    if k in association.SPONSOR_TOKENS or k == "S253":
        ids = [t.id for q in state.players for t in q.tokens] + [t.id for t in state.board_tokens]
        for i in range(3 if k == "S253" else 2):
            p.tokens.append(Token(max(ids, default=0) + 1 + i, "token", association.token_location(k)))


def _play_sponsor(state: GameState, action: Action) -> None:
    p = state.players[action.player]
    a = state.prompt.args
    k, from_display = action.args["card"], bool(action.args.get("from_display"))
    if a["played"] and a["level"] < 2:
        raise IllegalAction("a level I Sponsors action plays exactly one sponsor")
    if (k, from_display) not in sponsors_action.playable(state, p.seat, a["level"], a["left"], p.money):
        raise IllegalAction(f"{k} cannot be played now")
    if sponsors_action.has_unimplemented_effect(k):
        raise NotImplementedError(f"the effect of sponsor {k} is not implemented yet")
    card = data.cards_by_key()[k]
    if from_display:
        i = state.display.index(k)
        _pay(state, p, i + 1, "range")                            # the folder number is paid on top
        state.display[i] = None
    else:
        p.hand.remove(k)
    p.sponsors.append(k)
    gamestats.count(state, p.seat, "sponsors_played")
    _put_sponsor_tokens(state, p, k)
    recorder.mark(state, "sponsor")  # (fork / sandbox: a board per log line, recorder.py)
    a["left"] -= sponsors_action.level_for(state, p.seat, k)
    a["played"].append(k)
    own = sponsors_action.own_gain(k)
    printed = card_programs.PRINTED_OVERRIDE[k] if k in card_programs.PRINTED_OVERRIDE else {"appeal": card.get("appeal") or 0, "reputation": card.get("reputation") or 0,
                                                      "conservation": card.get("conservationPoint") or 0}
    rep_ = printed.get("reputation", 0) + own.get("reputation", 0)
    deferred = []
    if rep_ and printed.get("conservation", 0) + own.get("conservation", 0) and p.reputation + rep_ > bonuses.reputation_cap(p):
        deferred = [{"kind": "gain", "source": k, "res": "reputation", "n": rep_, "optional": False}]          # BGA pays the conservation first and the reputation after its choices: the upgrade of Cards at 2 lifts the cap of 9 (730117368 turn 23)
        rep_ = 0
    appeal_ = printed.get("appeal", 0) + own.get("appeal", 0)
    if k == "S256" and appeal_:                                              # Water Playground: BGA pays its appeal after the building and what the building opens (a Marketing sponsor with an appeal ceiling: 790873577 turn 37)
        deferred.append({"kind": "gain", "source": k, "res": "appeal", "n": appeal_, "optional": False})
        appeal_ = 0
    cons_ = printed.get("conservation", 0) + own.get("conservation", 0)
    if played(state.config):                                                  # a game played in the page: the printed reputation / appeal / conservation are effects with a button, in any order
        deferred = printed_gain_effects(k, rep_ + sum(e["n"] for e in deferred if e["res"] == "reputation"), appeal_ + sum(e["n"] for e in deferred if e["res"] == "appeal"), cons_)
        rep_ = appeal_ = cons_ = 0                                            # with the card's other effects (owner 2026-12-07); money and X tokens are paid at once
    _gain(state, p.seat, money=own.get("money", 0), x_tokens=own.get("xtoken", 0),
          appeal=appeal_, reputation=rep_,
          conservation=cons_)
    pending = effects.on_play(state, p.seat, k) + deferred
    if not _open_effects(state, p.seat, pending, {"kind": "sponsors_play", "args": a}):
        _after_sponsor(state, p.seat)


def printed_gain_effects(k: str, reputation: int, appeal: int, conservation: int) -> list:
    """A sponsor's printed reputation / appeal / conservation as pending effects (a game played in the page)."""
    return [{"kind": "gain", "source": k, "res": res, "n": n, "optional": False} for res, n in (("reputation", reputation), ("appeal", appeal), ("conservation", conservation)) if n]


def play_sponsor_outside_action(state: GameState, seat: int, k: str) -> list:
    """A sponsor played by an effect (Marketing): into the zoo with its printed gains; returns its pending effects."""
    p = state.players[seat]
    card = data.cards_by_key()[k]
    p.hand.remove(k)
    p.sponsors.append(k)
    gamestats.count(state, seat, "sponsors_played")
    _put_sponsor_tokens(state, p, k)
    recorder.mark(state, "sponsor")  # (fork / sandbox: a board per log line, recorder.py)
    in_break = (state.current_action is not None and (state.current_action.get("type") == "break" or (state.current_action.get("type") == "window" and p.flags.get("post_break"))))
    if in_break and state.prompt is not None and state.prompt.kind == "effects" and any(e["kind"] == "break_discard" for e in state.prompt.args["pending"]):
        in_break = False                                          # the hand limit is not settled yet: BGA has not started the break (the income comes with the others: 811076698 turn 61)
    own = sponsors_action.own_gain(k)
    printed = card_programs.PRINTED_OVERRIDE[k] if k in card_programs.PRINTED_OVERRIDE else {"appeal": card.get("appeal") or 0, "reputation": card.get("reputation") or 0,
                                                      "conservation": card.get("conservationPoint") or 0}
    rep_, appeal_, cons_ = printed.get("reputation", 0) + own.get("reputation", 0), printed.get("appeal", 0) + own.get("appeal", 0), printed.get("conservation", 0) + own.get("conservation", 0)
    gains = []
    if played(state.config):                                                  # (a game played in the page: these are effects with a button, see `_play_sponsor`)
        gains, rep_, appeal_, cons_ = printed_gain_effects(k, rep_, appeal_, cons_), 0, 0, 0
    _gain(state, seat, money=own.get("money", 0), x_tokens=own.get("xtoken", 0), appeal=appeal_, reputation=rep_, conservation=cons_, source=k)
    out = effects.on_play(state, seat, k) + gains
    if in_break:                                                  # played during the break (a placement bonus of the income): its instant effect and its income both count, resolved right now
        out = out + breaks.income_effects(k, seat)
    return out


def _after_sponsor(state: GameState, seat: int) -> None:
    a = state.prompt.args
    p = state.players[seat]
    if sponsor_variants.has_side(a) and sponsor_variants.legal(state, p):               # a side action may still follow: the player ends the action
        return
    if a.get("side_used") and not a["played"] and not a.get("broke"):          # a side action (a Trade) came first: the sponsor or the break is still to be chosen (836560387 turn 24)
        return
    if a["level"] < 2 or not sponsors_action.playable(state, seat, a["level"], a["left"], p.money):
        _end_turn(state)


def _open_effects(state: GameState, seat: int, pending: list, resume: dict) -> bool:
    """Open the prompt `effects` for the pending effects plus the conservation thresholds reached meanwhile; False when there are none."""
    pending = list(pending) + bonuses.drain(state)
    if not pending:
        return False
    effects.open_prompt(state, seat, pending, resume)
    return True


def _resume_after_effects(state: GameState) -> None:
    resume = state.prompt.args["resume"]
    seat = resume["seat"] if resume["kind"] == "end" else state.prompt.player
    kind = resume["kind"]
    if kind == "end" and (state.current_action or {}).get("late"):       # map T2: an animal was played among the last effects of the action: its "after finishing" effects follow, then its extra action
        ca, state.current_action = state.current_action, None
        if ca.get("extra"):
            resume["extra"] = _join_extra(resume.get("extra"), ca["extra"])
        if ca.get("after"):
            effects.open_prompt(state, seat, ca["after"], resume)
            return
    if kind == "end" and resume.get("again"):
        _end_turn(state)
    elif kind == "end":
        _after_action(state, seat, resume.get("extra"))
    elif kind == "restore":                                        # a token used after the turn: the waiting prompt of the next player comes back
        later = (state.current_action or {}).get("after")
        if later and (state.current_action or {}).get("pre_card"):
            state.current_action["after"] = []                       # the token was used before the card is chosen: the Clever comes at the end of the action that follows (901779082 turn 48)
            resume["args"].setdefault("carry", {}).setdefault("after", []).extend(later)
            later = None
        if later:                                                  # (a Clever of the placement bonus of a sponsor played with the token)
            state.current_action["after"] = []
            effects.open_prompt(state, seat, later, resume)
            return
        pre_card = bool((state.current_action or {}).get("pre_card"))
        gained = (state.current_action or {}).get("extra")                 # (map T2: the animal of a placement bonus covered in this window gives an extra action)
        state.current_action = None
        if gained and pre_card:                                            # before the action card is chosen: the extra action comes after the action
            carry = resume["args"].setdefault("carry", {})
            carry["extra"] = _join_extra(carry.get("extra"), gained)
        elif gained and resume["prompt_kind"] == "confirm_turn":           # after the action: it is taken now, the turn's Confirm follows it
            _after_action(state, resume["player"], gained)
            return
        if pre_card and not state.config.confirm_turns and any(c is None for c in state.display):          # the token was used before the card is chosen: the gaps stay where they are (the folder numbers of the cards that follow count them) and the new cards come at the end of the turn (885456549 turn 71, 765376473 turn 61)
            pass
        else:
            _refill_display(state)
        state.prompt = Prompt(kind=resume["prompt_kind"], player=resume["player"], args=resume["args"])
    elif kind == "prompt":                                         # an effects step before a prompt that was waiting (Digging cards)
        state.prompt = Prompt(kind=resume["prompt_kind"], player=seat, args=resume["args"])
        if resume.get("recheck"):                                  # the last building has been placed: another one only if the effects made it possible
            p = state.players[seat]
            more = [x for x in _build_actions(state, p) if x.kind == "place_building"]
            if resume["args"]["level"] < 2 and resume["args"]["placed"]:
                more = [x for x in more if x.args.get("extra") or x.args.get("engineer")]
            if p.seat == seat and state.prompt.kind == "build_place" and not more:
                _end_turn(state)
    elif kind == "sponsors_play":
        state.prompt = Prompt(kind="sponsors_play", player=seat, args=resume["args"])
        _after_sponsor(state, seat)
    elif kind == "break":
        state.prompt = None                                        # (the finished effects prompt must not take the income effects that arise now)
        breaks.run(state, resume["initiator"], resume["step"])
    elif kind == "final_scoring":
        _score_game(state)
    elif kind == "animals_play":
        state.prompt = Prompt(kind="animals_play", player=seat, args=resume["args"])
        animals_action.after_step(state, seat)
    elif kind == "association_tasks":
        state.prompt = Prompt(kind="association_tasks", player=seat, args=resume["args"])
        association.after_step(state, seat)
    else:
        raise NotImplementedError(f"resume {kind}")


def _finish_sponsors(state: GameState, action: Action) -> None:
    if not state.prompt.args["played"] and not state.prompt.args.get("broke"):
        raise IllegalAction("play a sponsor first (or take the break option)")
    _end_turn(state)


def _sponsor_break(state: GameState, action: Action) -> None:
    a = state.prompt.args
    if a["played"]:
        raise IllegalAction("the break option replaces playing sponsors")
    x = a["strength"]
    advance_break(state, action.player, x)
    _gain(state, action.player, money=x * (2 if a["level"] >= 2 else 1))
    if sponsor_variants.has_side(a):
        a["broke"] = True                                     # the side actions of the variant may still follow
        if sponsor_variants.legal(state, state.players[action.player]):
            return
        a["broke"] = False
    _end_turn(state)


def _finish_build(state: GameState, action: Action) -> None:
    if not state.prompt.args["placed"] and not state.prompt.args.get("extra_used") and any(a.kind == "place_building" for a in _build_actions(state, state.players[action.player])):
        raise IllegalAction("build at least one building first")
    _end_turn(state)


_FREE_ACTIONS = {"harbor_sell", "unstore", "use_token", "pay_venom", "t1_discard", "undo_initial"}      # free actions beside any prompt (the Commercial Harbor sale, a stored card back into the hand, a token of the notepad): each can lead to a move, none is a move of the card itself
_FINISHING = {"finish_animals", "finish_build", "finish_sponsors", "finish_association", "skip_effect",
              "undo_last", "restart_turn", "confirm_turn"}               # (live play: taking the turn back is no move of the card; before 2026-11-25 it made every card choosable)
_CARD_FINISH = {"animals_play": "finish_animals", "build_place": "finish_build", "association_tasks": "finish_association", "sponsors_play": "finish_sponsors"}


def strict_actions(state: GameState) -> bool:
    """An action card must do something (GameConfig.strict_actions; always in live play)."""
    return bool(state.config.confirm_turns or state.config.strict_actions)


def _with_moves(state: GameState, chosen: list) -> list:
    """The choices of an action card that leave a legal move. More strength never takes a move away, so one check per card decides all its spends when it
    is positive; a card without moves at the highest spend has none at all."""
    out, known = [], {}
    for a in chosen:
        key = (a.args["type"], bool(a.args.get("hypnosis")))
        if key not in known:
            same = [x for x in chosen if (x.args["type"], bool(x.args.get("hypnosis"))) == key]
            lowest, highest = same[0], same[-1]
            if _has_moves(state, lowest):
                known[key] = {"all": True}
            elif not _has_moves(state, highest):
                known[key] = {"all": False}
            else:
                known[key] = {"each": {x.args["spend"]: _has_moves(state, x) for x in same}}
        k = known[key]
        if k.get("all", False) or ("each" in k and k["each"].get(a.args["spend"])):
            out.append(a)
    return out


_CHECKING: contextvars.ContextVar = contextvars.ContextVar("ark_nova_has_moves", default=0)          # (depth of _has_moves calls in progress: a free action can lead back to the action card choice, whose own check would start again forever. Per request, like `_STOP_CHECK`)


def _has_moves(state: GameState, action: Action) -> bool:
    """Whether the action card, chosen like this, would leave the player a legal move (a Cards action always does, a Sponsors action can always break)."""
    if (action.args.get("hypnosis") and not (action.args["type"] == "animals" and played(state.config))) or action.args["type"] == "cards":          # (the opponent's Animals card through Hypnosis: checked like the own, owner 2026-12-10)
        return True
    if _CHECKING.get():                                          # (a check inside a check: the card counts as playable, no deeper look)
        return True
    token = _CHECKING.set(_CHECKING.get() + 1)
    try:
        return _has_moves_inner(state, action)
    finally:
        _CHECKING.reset(token)


def _has_moves_inner(state: GameState, action: Action) -> bool:
    try:
        new = apply(state, action)
    except (IllegalAction, NotImplementedError):
        return True
    pr = new.prompt
    strict_animals = strict_actions(state)
    if strict_animals and action.args["type"] == "animals" and played(state.config):
        # a game played in the page (owner 2026-12-10, BGA's rule): level II at strength 5 always (the reputation comes first; what it opens is checked move by move after it,
        # `animals_stopped`); otherwise only when an animal can be played now (the single-animal choice of Ignore Animals included)
        from ark_nova.engine import animals_action
        aa = animals_action.action_args(new) or {}
        if aa.get("level", 1) >= 2 and aa.get("strength", 0) >= 5:
            return True
        return animals_action.can_play_any(new, new.current_action.get("seat", action.player) if new.current_action else action.player)
    if strict_animals and action.args["type"] == "animals" and pr is not None and pr.kind == "effects":
        # effects of the action's start come first (the reputation of a level II strength 5 action reached a bonus): the card can be chosen only when an animal can be
        # played already (with the reputation range of that +1), not in the hope that the bonus brings one (self-play chose Animals only to collect the bonus, 2026-11-20)
        from ark_nova.engine import animals_action
        p = new.players[pr.player]
        level = next((c.level for c in p.action_cards if c.type == "animals"), 1)
        return bool(animals_action.playable(new, p.seat, level)) or any(k.startswith("A") for k in p.stored)
    if pr is None or pr.kind not in ("animals_play", "build_place", "sponsors_play", "association_tasks"):
        return True                                           # effects of the card's start (a bonus, a threshold) or something this check does not know
    if pr.kind == "build_place":                              # a quick look at the cheapest buildings first: a free place for one of them is a move
        p = new.players[pr.player]
        if any(x.kind == "place_building" for x in _build_actions(new, p, ("size-1", "pavilion", "kiosk"))):
            return True
    acts = [a for a in legal_actions(new) if a.player == pr.player]
    if pr.kind == "animals_play" and strict_animals:   # live play: an animal has to be played (Ignore Animals alone is no move: nothing could be played); the logs of BGA have such turns
        return any(a.kind == "play_animal" for a in acts)
    if any(a.kind not in _FINISHING and a.kind not in _FREE_ACTIONS for a in acts):
        return True
    # only free actions are left: the card can still be played when one of them leads to a move (a sale that pays an animal, a stored animal back into the hand, a token that gives workers)
    return any(_leads_to_move(new, a, 2) for a in [a for a in acts if a.kind in _FREE_ACTIONS][:8])


def _leads_to_move(state: GameState, action: Action, depth: int) -> bool:
    """Whether, after this free action (and the choices of the effect it opens, `depth` steps deep), the prompt of the card has a move that is not a free action or the end of the action."""
    try:
        new = apply(state, action)
    except (IllegalAction, NotImplementedError):
        return False
    pr = new.prompt
    if pr is None:
        return False
    acts = [a for a in legal_actions(new) if a.player == pr.player]
    if pr.kind in _CARD_FINISH:
        return any(a.kind not in _FINISHING and a.kind not in _FREE_ACTIONS for a in acts)
    if depth <= 0:
        return False
    return any(_leads_to_move(new, a, depth - 1) for a in [a for a in acts if a.kind not in _FREE_ACTIONS][:8])


def _skip_action(state: GameState, action: Action) -> None:
    """Decline to perform an action (an X-back): 1 X token (never with 5). The card goes to slot 1 at the end (`_end_turn`): while a Multiplier lies on it
    and the player has fewer than 5 X tokens, the player may X-back it once more first (prompt `xback`, BGA), using up one Multiplier each time, or Pass;
    a Multiplier that was not used stays on the card."""
    p = state.players[action.player]
    if action.args.get("hypnosis"):
        _put_back_hypnotised(state, action)
        return
    idx = next((i for i, c in enumerate(p.action_cards) if c.type == action.args["type"]), None)
    if idx is None:
        raise IllegalAction("no such action card")
    card = p.action_cards[idx]
    pr = state.prompt
    again = pr is not None and pr.args.get("xback")
    if again:                                                  # the Multiplier repetition of an X-back: it uses up a token
        if pr.args.get("type") != card.type or "Multiplier" not in card.tokens:
            raise IllegalAction("no Multiplier X-back of this card")
        card.tokens.remove("Multiplier")
    carry = (pr.args.get("carry") or {}) if pr is not None and pr.kind == "choose_action_card" else {}       # (an X-back of a second action (Determination) keeps what waits behind it: the next extra action, the first action's Clever)
    x_before = p.x_tokens
    p.x_tokens = min(MAX_X_TOKENS, p.x_tokens + 1)
    gamestats.xtokens(state, p.seat, p.x_tokens - x_before)
    recorder.mark(state, "gain")  # (fork / sandbox: a board per log line, recorder.py)
    gamestats.count(state, p.seat, "passes")
    venom.remove_tokens(p, card, state=state)
    state.current_action = {"seat": p.seat, "type": card.type, "slot": idx + 1, "strength": 0, "skipped": True,
                            **({"after": carry["after"]} if carry.get("after") else {}), **({"extra": carry["extra"]} if carry.get("extra") else {})}
    _end_turn(state)


def _put_back_hypnotised(state: GameState, action: Action) -> None:
    """Hypnosis, declined: the opponent's card (one of the first 3) goes to its owner's slot 1 without being performed, its Venom / Constriction
    tokens go, and the hypnotiser gets 1 X token (at most 5). No Multiplier token is used. The turn goes on as after an extra action."""
    args = state.prompt.args
    if not args.get("hypnosis"):
        raise IllegalAction("no hypnosis now")
    p = state.players[action.player]
    owner = state.players[1 - p.seat]
    idx = next((i for i, c in enumerate(owner.action_cards[:3]) if c.type == action.args["type"]), None)
    if idx is None:
        raise IllegalAction("no such action card")
    x_before = p.x_tokens
    p.x_tokens = min(MAX_X_TOKENS, p.x_tokens + 1)
    gamestats.xtokens(state, p.seat, p.x_tokens - x_before)
    gamestats.count(state, p.seat, "passes")
    recorder.mark(state, "gain")  # (fork / sandbox: a board per log line, recorder.py)
    _to_slot_1(owner, idx, hypnosis=True)
    carry = args.get("carry") or {}
    state.current_action = None
    if carry.get("after"):                                       # the Clever of the first action is still to come
        effects.open_prompt(state, p.seat, list(carry["after"]), {"kind": "end", "seat": p.seat, "extra": carry.get("extra")})
        return
    _after_action(state, p.seat, carry.get("extra"))


def _take_cards(state: GameState, action: Action) -> None:
    p = state.players[action.player]
    a = state.prompt.args
    mode = action.args["mode"]
    if mode == "deck":
        k = int(action.args["count"])
        if not 1 <= k <= a["remaining"]:
            raise IllegalAction("cannot draw that many cards")
        if cards_action.deck_only(a["level"]) and k != a["remaining"] and k != len(state.main_deck) + len(state.main_discard):
            raise IllegalAction("an unupgraded Cards action draws all its cards from the deck at once")
        ensure_main_deck(state, k)
        if k > len(state.main_deck):
            raise NotImplementedError("the draw pile and the discard pile together hold fewer cards than this needs (the discard pile is reshuffled into the draw pile, but both are nearly empty): drawing fewer cards is not implemented")
        if venom.blocked(state, p.seat):
            raise IllegalAction("pay for Venom before drawing cards")
        venom.settle(state, p.seat)
        p.hand += [state.main_deck.pop(0) for _ in range(k)]
        a["remaining"] -= k
        a["taken"] += k
        recorder.mark(state, "take")  # (fork / sandbox: a board per log line, recorder.py)
    elif mode in ("range", "snap"):
        card = action.args["card"]
        reach = state.display if mode == "snap" else state.display[:cards_action.reputation_range(p.reputation)]
        if card not in reach:
            raise IllegalAction("that card is not available (reputation range applies to drawing, not to snapping)")
        if mode == "range":
            if cards_action.deck_only(a["level"]) or a["remaining"] < 1:
                raise IllegalAction("cannot take a card from the display now")
            a["remaining"] -= 1
            a["taken"] += 1
        else:
            if not a["snap"] or a["taken"] != a.get("snapped", 0) or a.get("snaps_left", 1) <= 0:
                raise IllegalAction("cannot snap now")
            a["snapped"] = a.get("snapped", 0) + 1
            a["snaps_left"] = a.get("snaps_left", 1) - 1
            a["remaining"] = a["snaps_left"]                     # a second snap (Snap cards, level II, strength 5) is still to come
            a["discard"] = 0
            a["taken"] = a["snapped"]
        state.display[state.display.index(card)] = None
        marks.taken(state, card)
        p.hand.append(card)
        recorder.mark(state, "take")  # (fork / sandbox: a board per log line, recorder.py)
        if mode == "range":
            gamestats.count(state, p.seat, "from_range")
        else:
            gamestats.count(state, p.seat, "snapped")
            gamestats.count(state, p.seat, "manual_snaps")
    else:
        raise IllegalAction(f"unknown mode {mode!r}")
    if a["remaining"] == 0:
        if a["discard"]:
            state.prompt = Prompt(kind="cards_discard", player=p.seat, args={"count": a["discard"]})
        else:
            _end_turn(state)


def _skip_snap(state: GameState, action: Action) -> None:
    """Snap cards, level II, strength 5: the second snap is not taken, the action is over."""
    a = state.prompt.args
    if not (a.get("snapped") and a.get("snaps_left", 0) > 0):
        raise IllegalAction("no second snap to give up")
    _end_turn(state)


def _discard_for_cards(state: GameState, action: Action) -> None:
    p = state.players[action.player]
    cards = list(action.args["cards"])
    if len(cards) != min(state.prompt.args["count"], len(p.hand)):
        raise IllegalAction("discard the required number of cards")
    for c in cards:
        if c not in p.hand:
            raise IllegalAction(f"{c} is not in hand")
        p.hand.remove(c)
        state.main_discard.append(c)
    gamestats.count(state, p.seat, "discarded", len(cards))
    recorder.mark(state, "discard")  # (fork / sandbox: a board per log line, recorder.py)
    _end_turn(state)


WAVE_SPONSORS = {"S266", "S270", "S277", "S279"}       # Marine Worlds sponsors with a Wave icon (the card data only has it on animals; found in the logs)


def is_wave(key: str) -> bool:
    return bool(data.cards_by_key()[key].get("wave")) or key in WAVE_SPONSORS


def flush_refill(state: GameState) -> None:
    """The display refill that waited for the free actions after the turn (a token used after the action)."""
    for q in state.players:
        if q.flags.pop("refill_pending", None):
            _refill_display(state)


def _refill_display(state: GameState) -> None:
    """Close the gaps (cards move towards slot 1) and add new cards at the end. Marine Worlds: every Wave card that is revealed removes the
    leftmost card of the display (to the discard pile), and the display is refilled again. `manual_display` (the sandbox): only the gaps are closed."""
    if state.config.manual_display:
        cards = [c for c in state.display if c]
        state.display = cards + [None] * (DISPLAY_SIZE - len(cards))
        recorder.mark(state, "refill")
        return
    while True:
        cards = [c for c in state.display if c]
        missing = DISPLAY_SIZE - len(cards)
        ensure_main_deck(state, missing)
        if missing > len(state.main_deck):
            raise NotImplementedError("the draw pile and the discard pile together hold fewer cards than this needs (the discard pile is reshuffled into the draw pile, but both are nearly empty): drawing fewer cards is not implemented")
        new = [state.main_deck.pop(0) for _ in range(missing)]
        cards += new
        waves = sum(1 for k in new if is_wave(k))
        if waves:
            state.display = list(cards)                                  # (the display with the Wave card, for the recorder: the final display is set just below)
            recorder.mark(state, "refill")  # (fork / sandbox: a board per log line, recorder.py)
            for _ in range(waves):                                           # (one card after the other, each with its board: "X is removed from the display by the wave" is a line per card)
                marks.discard(state, cards[0])
                cards = cards[1:]
                state.display = cards + [None] * (DISPLAY_SIZE - len(cards))
                recorder.mark(state, "wave_out")  # (fork / sandbox: a board per log line, recorder.py)
        state.display = cards + [None] * (DISPLAY_SIZE - len(cards))
        if not waves:
            state.display = cards
            recorder.mark(state, "refill")                     # (fork / sandbox: a board per log line, recorder.py)
            return


def _end_turn(state: GameState) -> None:
    """Action finished: conservation thresholds reached are resolved first, then (Multiplier tokens left on the card: the action may be done
    once more) the used card goes to slot 1 (the cards below move up), the display is refilled, the turn passes."""
    ca = state.current_action
    seat = ca["seat"]
    if _open_effects(state, seat, [], {"kind": "end", "seat": seat, "again": True}):
        return
    owner = state.players[ca.get("owner", seat)]
    card = next(c for c in owner.action_cards if c.type == ca["type"])
    after = ca.get("after") or []
    extra = ca.get("extra")
    if ca.get("skipped") and not ca.get("hypnosis") and "Multiplier" in card.tokens and owner.x_tokens < MAX_X_TOKENS:
        state.current_action = None                               # an X-back with a Multiplier on the card: the player may X-back it once more (BGA), or Pass; the card stays until then
        state.prompt = Prompt(kind="choose_action_card", player=seat, args={
            "only": [card.type], "optional": True, "repeat": True, "xback": True, "type": card.type, "carry": {"after": after, "extra": extra}})
        return
    if not ca.get("hypnosis") and not ca.get("skipped") and card.tokens.count("Multiplier") > ca.get("fresh_multiplier", 0):
        now = [x for x in after if x.get("kind") == "take" and x.get("source") == "S228"]          # (the snap of Waza Small Animal Program belongs to this action, before the repeat: 821934642 turn 29)
        if now:
            ca["after"] = [x for x in after if x not in now]
            if _open_effects(state, seat, now, {"kind": "end", "seat": seat, "again": True}):
                return
            after = ca["after"]
        state.current_action = None
        state.prompt = Prompt(kind="choose_action_card", player=seat, args={
            "only": [card.type], "optional": True, "repeat": True, "type": card.type, "carry": {"after": after, "extra": extra}})
        return
    _complete(state, seat, owner, card.type, after, extra)


def _to_slot_1(owner, i: int, hypnosis: bool) -> None:
    """The card at index i goes to slot 1 (the cards before it move down). A hypnotised card of the other player loses its Venom / Constriction
    tokens too, without counting as the owner's Venom removal."""
    if hypnosis:
        venom.remove_tokens(owner, owner.action_cards[i], owner_paid=False)
    owner.action_cards = [owner.action_cards[i]] + owner.action_cards[:i] + owner.action_cards[i + 1:]


def _complete(state: GameState, seat: int, owner, card_type: str, after: list, extra) -> None:
    i = next(i for i, c in enumerate(owner.action_cards) if c.type == card_type)
    _to_slot_1(owner, i, bool(state.current_action is not None and state.current_action.get("hypnosis")))
    state.current_action = None
    recorder.mark(state, "card_back")                          # (fork / sandbox: a board per log line, recorder.py)
    venom.end_of_action(state, seat)                 # (BGA takes the Venom money at the end of an action that an extra action of another card follows: 51 of 69 logs; a Multiplier repetition is the same action and pays at its end)
    if after and any(x.get("kind") == "donation" for x in after):          # (Publications' donation at the end of the action, page only: not offered when it cannot be paid, a Commercial Harbor sale included)
        from ark_nova.engine import association
        pl = state.players[seat]
        after = [x for x in after if x.get("kind") != "donation" or association.donation_cost(state, pl) <= pl.money + (3 if harbor_ready(state, seat) else 0)]
    if after:                                        # effects that wait for the end of the action (Expert on Africa, marks)
        effects.open_prompt(state, seat, after, {"kind": "end", "seat": seat, "extra": extra})
        return
    _after_action(state, seat, extra)


def _after_action(state: GameState, seat: int, extra, carried=None) -> None:
    """Determination / Action: X of an animal: a second action of any (or the named) action card before the turn ends; Hypnosis: an
    action card of the other player."""
    if extra:
        more = extra.get("more") or []                              # several animals with an extra action: one after the other
        nxt = {**more[0], "more": more[1:]} if more else None
        carry = {"carry": {"after": carried or [], **({"extra": nxt} if nxt else {})}} if (carried or nxt) else {}
        if extra.get("hypnosis"):
            state.prompt = Prompt(kind="choose_action_card", player=seat, args={"hypnosis": True, "optional": True, **carry})
        else:
            state.prompt = Prompt(kind="choose_action_card", player=seat, args={"only": list(extra["types"]), "optional": bool(extra["optional"]),
                                                                                "determination": not extra["optional"], **carry})
        return
    _finish_turn(state, seat)


def _go_extra(state: GameState, action: Action) -> None:
    """The extra action (Determination / Action: X) comes before the Clever / Boost that is still pending (BGA lets the player order them): those wait
    for the end of the extra action."""
    resume = state.prompt.args["resume"]
    if resume.get("kind") != "end" or not resume.get("extra") or (state.prompt.args["pending"] and not effects.extra_can_go_first(state.prompt.args["pending"])):
        raise IllegalAction("no extra action to go to")
    carried = list(state.prompt.args["pending"])
    state.prompt = None
    _after_action(state, action.player, resume["extra"], carried)


def add_extra(state: GameState, new: dict) -> None:
    """An animal / bonus gives an extra action: the first one is the next action, further ones wait behind it."""
    state.current_action["extra"] = _join_extra(state.current_action.get("extra"), new)


def _join_extra(cur: dict | None, new: dict) -> dict:
    if cur is None:
        return new
    cur.setdefault("more", []).append(new)
    return cur


def _skip_extra(state: GameState, action: Action) -> None:
    args = state.prompt.args
    if not args.get("optional") and not args.get("determination"):
        raise IllegalAction("the second action is not optional")
    if args.get("repeat"):                                       # no more Multiplier repetitions: the action is over
        p = state.players[action.player]
        carry = args.get("carry") or {}
        _complete(state, p.seat, p, args["type"], carry.get("after") or [], carry.get("extra"))
        return
    carry = args.get("carry") or {}
    if carry.get("after"):                                       # the Clever of the first action is still to come
        effects.open_prompt(state, action.player, list(carry["after"]), {"kind": "end", "seat": action.player, "extra": carry.get("extra")})
        return
    if carry.get("extra"):                                       # the next extra action
        _after_action(state, action.player, carry["extra"])
        return
    _finish_turn(state, action.player)


def _finish_turn(state: GameState, seat: int) -> None:
    """The last effect of the turn is done. A live game waits for the player to confirm (and meanwhile to take the turn back), a replay passes the turn at once."""
    if state.config.confirm_turns and state.phase in (Phase.TURN, Phase.FINAL_TURNS):
        state.prompt = Prompt(kind="confirm_turn", player=seat, args={})
        return
    _finish_turn_now(state, seat)


def _confirm_turn(state: GameState, action: Action) -> None:
    if venom_unpaid(state):
        raise IllegalAction("you need 2 money for Venom")
    _finish_turn_now(state, action.player)


def _finish_turn_now(state: GameState, seat: int, kicked: bool = False) -> None:
    state.players[seat].flags.pop("t1_used", None)
    state.players[seat].flags.pop("t1_bonus", None)
    state.players[seat].flags.pop("built_now", None)
    if not kicked:                                           # (a kicked player pays no Venom: 749781422 turn 67)
        venom.finish_turn(state, seat)
    if not state.config.confirm_turns and bonuses.token_uses(state, state.players[seat]) and state.break_position < BREAK_AT and not endgame.last_turn_done(state, seat):
        state.players[seat].flags["refill_pending"] = 1       # a sponsor played with a notepad token after the action: BGA refills the display after it (744430246 turn 43)
    else:
        _refill_display(state)
    state.turn += 1
    if not any(st.get("turns") for st in gamestats.ensure(state)):
        gamestats.count(state, seat, "first")                 # (the player of the first turn)
    gamestats.count(state, seat, "turns")
    state.players[seat].flags["turn_window"] = 1         # (Commercial Harbor: the sale may still be made until the next player acts)
    state.active_player = 1 - seat
    endgame.check_trigger(state, [seat, 1 - seat], True, 1 - seat)
    if endgame.last_turn_done(state, seat) and state.break_position < BREAK_AT:       # no break after the last turn, unless that turn brought it (BGA plays it: 801093493)
        if not state.config.confirm_turns and bonuses.token_uses(state, state.players[seat]):                  # a token of the notepad may still be used before the game is scored (logs)
            state.prompt = Prompt(kind="final_window", player=seat, args={})
            return
        _end_game(state)
        return
    if state.break_position >= BREAK_AT:
        if not state.config.confirm_turns and bonuses.token_uses(state, state.players[seat]):          # a token of the notepad is used before the break starts: BGA's log shows the sponsor and its draws first (667652408 turn 36)
            state.prompt = Prompt(kind="break_window", player=seat, args={})
            return
        breaks.start(state, seat)
        return
    state.prompt = Prompt(kind="choose_action_card", player=state.active_player)


def _finish_game(state: GameState, action: Action) -> None:
    """The last turn is over and nothing is left to do with a token: the game is scored."""
    _end_game(state)


def _end_game(state: GameState) -> None:
    """The last turn is over: the endgame cards are discarded down to one (when nobody reached 10 conservation), then the final scoring."""
    state.phase = Phase.SCORING
    state.current_action = None
    if not state.endgame_discard_done:
        state.endgame_discard_done = True
        pending = [{"kind": "endgame_discard", "player": p.seat, "optional": False} for p in state.players if len(p.endgame_hand) > 1]
        if pending:
            effects.open_prompt(state, pending[0]["player"], pending, {"kind": "final_scoring"})
            return
    _score_game(state)


def _score_game(state: GameState) -> None:
    state.final_gains = endgame.final_scoring(state)          # (for the log of this step only, live/bgalog.py: not part of the saved state, like `auto_gains`)
    endgame.finish(state)


_TURN_HANDLERS = {
    ("choose_action_card", "choose_action_card"): _choose_action_card,
    ("choose_action_card", "skip_action"): _skip_action,
    ("choose_action_card", "skip_extra"): _skip_extra,
    ("final_window", "finish_game"): _finish_game,
    ("break_window", "start_break"): lambda st, act: breaks.start(st, act.player),
    ("confirm_turn", "confirm_turn"): _confirm_turn,
    ("cards_take", "take_cards"): _take_cards,
    ("cards_take", "skip_snap"): lambda st, act: _skip_snap(st, act),
    ("build_place", "place_building"): _place_building,
    ("build_place", "finish_build"): _finish_build,
    ("cards_discard", "discard_cards"): _discard_for_cards,
    ("sponsors_play", "play_sponsor"): _play_sponsor,
    ("sponsors_play", "finish_sponsors"): _finish_sponsors,
    ("sponsors_play", "sponsor_side"): lambda st, act: sponsor_variants.apply(st, act),
    ("sponsors_play", "sponsor_break"): _sponsor_break,
    ("animals_play", "play_animal"): lambda st, act: animals_action.play(st, act),
    ("animals_play", "animals_single"): lambda st, act: animals_action.choose_single(st, act),
    ("animals_play", "finish_animals"): lambda st, act: animals_action.finish(st, act),
    ("association_tasks", "association_task"): lambda st, act: association.do_task(st, act),
    ("association_tasks", "choose_slot"): lambda st, act: association.choose_slot(st, act),
    ("association_tasks", "choose_bonus"): lambda st, act: association.choose_bonus(st, act),
    ("association_tasks", "choose_release"): lambda st, act: association.choose_release(st, act),
    ("association_tasks", "donate"): lambda st, act: association.donate(st, act),
    ("association_tasks", "finish_association"): lambda st, act: association.finish(st, act),
    ("association_tasks", "self_clever"): lambda st, act: association.self_clever(st, act),
    ("association_tasks", "take_instead"): lambda st, act: association.take_instead(st, act),
    ("effects", "play_animal"): lambda st, act: bonus_animal.play(st, act),
    ("effects", "place_building"): lambda st, act: effects.resolve_build(st, act),
    ("effects", "take_cards"): lambda st, act: effects.resolve_take(st, act),
    ("effects", "choose_effect"): lambda st, act: effects.resolve_choice(st, act),
    ("effects", "skip_effect"): lambda st, act: effects.skip(st, act),
    ("effects", "go_extra"): lambda st, act: _go_extra(st, act),
}


def _initial_discard(state: GameState, action: Action) -> None:
    p = state.players[action.player]
    cards = list(action.args["cards"])
    if not p.initial_offer:
        raise IllegalAction("this player has already discarded")
    if len(cards) != INITIAL_DISCARD or len(set(cards)) != INITIAL_DISCARD or not set(cards) <= set(p.initial_offer):
        raise IllegalAction(f"discard exactly {INITIAL_DISCARD} of the cards in hand")
    if state.config.confirm_turns and not state.config.one_player:          # (live play: the choice can be taken back until the other player has chosen too)
        p.initial_undo = {"hand": list(p.hand), "cards": list(cards)}
    for c in cards:
        p.hand.remove(c)
    state.main_discard.extend(cards)
    p.initial_offer = []
    if all(not q.initial_offer for q in state.players):     # both done: fill the display, first player starts
        for q in state.players:
            q.initial_undo = None
        state.display = [state.main_deck.pop(0) for _ in range(DISPLAY_SIZE)]
        state.phase = Phase.TURN
        state.active_player = 0
        state.prompt = Prompt(kind="choose_action_card", player=0)
    else:
        waiting = next(q.seat for q in state.players if q.initial_offer)
        state.prompt = Prompt(kind="initial_discard", player=waiting, args={"count": INITIAL_DISCARD})


def _undo_initial(state: GameState, action: Action) -> GameState:
    """The position is exactly the one before the player's initial discard (the record drops both steps, live/stepdata.py)."""
    state = clone(state)
    p = state.players[action.player]
    if state.phase is not Phase.SETUP or not p.initial_undo:
        raise IllegalAction("there is no choice of the starting hand to take back")
    for c in p.initial_undo["cards"]:
        state.main_discard.remove(c)
    p.hand = list(p.initial_undo["hand"])
    p.initial_offer = list(p.hand)
    state.stats = p.initial_undo["stats"]
    p.initial_undo = None
    state.prompt = Prompt(kind="initial_discard", player=next(q.seat for q in state.players if q.initial_offer), args={"count": INITIAL_DISCARD})
    return state
