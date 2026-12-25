"""Sandbox mode: one player alone at the board, who plays by the rules of the engine and changes anything on the table at any time (rebuilt 22 December 2026, the user's order).

Like a fork the server keeps nothing: the engine state and the sandbox data (`meta`) travel with every step. There is no opponent: the engine needs two seats, so the other one is
an empty seat that never gets a turn (`solo`: the turn comes back at once; what the rules still ask of it, e.g. its income in a break, is answered silently) and that the page does not show.
The game starts with an empty hand and an empty display (the display is never replenished from the deck, `config.manual_display`: its cards move up, the player fills the empty folders), the base projects and the bonuses of the conservation / reputation track drawn; all of it can be changed.

`meta`: {"controller": 0, "bot": 1, "initial": {"5": [bonus, bonus], "8": [bonus, bonus], "99": [bonus]}  (the places of the bonuses: a taken one leaves its place empty on the track),
         "endless": True while 100 points were set by hand (the game does not end because of an edit)}.

The edits (`edit`) change the state directly: money, points, reputation, cards and buildings are set, not gained, so no bonus follows; adding a partner zoo or a university goes through the
engine, so the bonuses of its space follow as pending effects. An animal put into the zoo only brings its icons; a sponsor put into the zoo is played by the engine, without cost and
conditions: its effects follow.
"""
import copy
import random

from ark_nova import data
from ark_nova.names import nice_name
from ark_nova.engine import association, bonuses, build_action, cards as deck, card_programs, effects, endgame, game, icons, marks, recorder, sponsors_action, turns
from ark_nova.engine.actions import Action
from ark_nova.engine.board import board_of
from ark_nova.engine.game import IllegalAction, apply, deck_cards, legal_actions
from ark_nova.engine import map_select
from ark_nova.engine.map_select import MARINE_WORLDS_MAPS
from ark_nova.engine.rng import Rng
from ark_nova.engine.state import Building, GameConfig, GameState, Phase, Prompt, SeedSpec, Token
from ark_nova.data.map_support import UNSUPPORTED_MAPS
from ark_nova.replay import fork as forking
from ark_nova.replay.view import card_catalog, map_view  # noqa: F401 (map_view is used by the API too)

# the 16 bonuses that the 5 and 8 conservation spaces (and the 16 reputation space) draw two (one) of at random, as seen in the logs; the 5 money option is always there
BONUS_POOL = bonuses.CONSERVATION_POOL                      # (the engine draws from the same list at the start of a game)


def bonus_pool(marine_worlds: bool) -> list:
    """The pool of a game: Marketing is the token in Marine Worlds and the instant one in the base game (bonuses.draw_conservation_bonuses)."""
    drop = "bonus-sponsor" if marine_worlds else "bonus-sponsor-gray"
    return [b for b in BONUS_POOL if drop not in b]
COLORS = ["#b91b1b", "#1863a5"]
UNIVERSITIES = ("fac-rep-hand", "fac-science-rep", "fac-science-science")
MAX_BOT_MOVES = 60
FIELDS = {"money": (0, 999), "x_tokens": (0, 5), "appeal": (0, 113), "conservation": (0, 41), "reputation": (0, 15)}
FIELD_NAMES = {"money": "money", "x_tokens": "X tokens", "appeal": "appeal", "conservation": "conservation", "reputation": "reputation"}
SPONSOR_OF = {t: k for k, (t, _) in card_programs.UNIQUE_BUILD.items() if t not in build_action.SIZES}      # a sponsor's own building -> its card (a kiosk / pavilion / enclosure that a sponsor gives is an ordinary one)
MW_BUILDINGS = ("small-aquarium", "large-aquarium")


class SandboxError(ValueError):
    pass


def available_maps(marine_worlds: bool = True, map_options: dict | None = None) -> list[dict]:
    """The maps the options allow (1-8, plus the packs / alternative maps / BDW maps of `map_options`, engine/map_select.py), whether or not the game has Marine Worlds (the sandbox lets the
    controller use any of them)."""
    allowed = set(map_select.allowed_ids(map_options))
    out = [{"id": m["id"], "name": m["name"], "marine_worlds": m["id"] in MARINE_WORLDS_MAPS} for m in data.maps()
           if m.get("geometry") and m["id"] not in UNSUPPORTED_MAPS and m["id"] in allowed]
    out += [{"id": m["id"], "name": m["name"], "marine_worlds": False, "bdw": True} for m in data.bdw_maps() if m["id"] in allowed]
    if data.drafts_on() and map_select.normalize(map_options).get("bdw"):          # (maps that are being prepared, data/draft_maps.json: only the local dev server sets this; the setting "Bonus maps", with the BDW maps)
        out += [{"id": m["id"], "name": m["name"], "marine_worlds": False} for m in data.draft_maps()]
    return out


def new_game(marine_worlds: bool, maps: list, controller: int = 0, seed: int | None = None, map_options: dict | None = None, peaceful: bool = False, promo_cards: bool = False) -> tuple[GameState, dict]:
    """`maps`: the map of the player (a second one is the empty seat's, which is never shown). `controller`: always seat 0, kept for old callers."""
    options = map_select.normalize(map_options)
    ids = {m["id"] for m in available_maps(marine_worlds, options)}
    maps = [str(m) for m in maps]
    if len(maps) not in (1, 2) or any(m not in ids for m in maps) or controller not in (0, 1):
        raise SandboxError("choose a map")
    seed = seed if seed is not None else random.SystemRandom().randrange(1, 2 ** 31)
    base = deck_cards("base_project", marine_worlds)
    Rng(seed + 104729).shuffle(base)
    initial = bonuses.draw_conservation_bonuses(Rng(seed + 31337), marine_worlds)
    config = GameConfig(marine_worlds=marine_worlds, player_ids=["1", "2"], maps=(maps * 2)[:2], base_projects=sorted(base[:3]), conservation_bonuses=copy.deepcopy(initial), draft_action_cards=False,
                        map_options=options, peaceful=bool(peaceful), promo_cards=bool(promo_cards), confirm_turns=True, one_player=True, manual_display=True, player_names=["You", "Nobody"])
    state = game.initial_state(config, SeedSpec(tail_seed=seed))
    state.players[1].money = 0
    state.players[1].appeal = 0
    state.display = [None] * game.DISPLAY_SIZE                              # (nothing is dealt: the hand and the display are empty)
    state.phase, state.active_player, state.prompt = Phase.TURN, 0, Prompt(kind="choose_action_card", player=0)
    icons.sync_all(state)
    state.checkpoint = turns.make_checkpoint(state)
    return state, {"controller": 0, "bot": 1, "initial": initial}


def names(meta: dict) -> list[str]:
    return ["You" if s == meta["controller"] else "Nobody" for s in (0, 1)]


def buildings_on_offer(marine_worlds: bool) -> list[dict]:
    """What the page offers to put on the map: {type} for the buildings of the Build action, {type, card} for the sponsors' own ones."""
    own = [{"type": t} for t in ("size-1", "size-2", "size-3", "size-4", "size-5", "kiosk", "pavilion", "petting-zoo", "reptile-house", "large-bird-aviary", *(MW_BUILDINGS if marine_worlds else ()))]
    cards = set(deck_cards("main", marine_worlds))
    return own + [{"type": t, "card": k} for t, k in sorted(SPONSOR_OF.items(), key=lambda x: x[1]) if k in cards]


def skeleton(state: GameState, colors: list | None = None) -> dict:
    """What the viewer needs besides the steps (the same keys as a replay)."""
    mw = bool(state.config.marine_worlds)
    keys = set(deck_cards("main", mw, state.config.promo_cards)) | set(deck_cards("endgame", mw)) | set(deck_cards("base_project", mw))
    return {"table_id": 0, "marine_worlds": bool(state.config.marine_worlds), "map_options": map_select.normalize(state.config.map_options, state.config.bdw_maps), "peaceful": bool(state.config.peaceful), "promo_cards": bool(state.config.promo_cards),
            "players": [{"seat": i, "id": "", "name": n, "color": (colors or COLORS)[i]} for i, n in enumerate(state.config.player_names)],
            "maps": [map_view(m, state.players[i].bonus_layout, state.players[i].ark960) for i, m in enumerate(state.config.maps)], "base_projects": list(state.base_projects), "result": [], "setup_steps": 0,
            "cards": card_catalog(keys, bool(state.config.marine_worlds)), "shapes": forking.shapes(), "base_pool": deck_cards("base_project", mw), "bonus_pool": bonus_pool(mw), "buildings": buildings_on_offer(mw)}


def bot_action(state: GameState, bot: int) -> Action | None:
    """The answer of the empty seat where the rules ask it something (a break, an effect of an animal): decline what can be declined, discard the first cards asked, else the first move."""
    try:
        acts = [a for a in legal_actions(state) if a.player == bot]
    except NotImplementedError:
        return None
    if not acts:
        return None
    for kind in ("confirm_turn", "skip_action", "skip_effect", "skip_extra", "skip_snap", "finish_sponsors", "finish_animals", "finish_association", "finish_build", "skip", "self_clever"):
        for a in acts:
            if a.kind == kind:
                return a
    return acts[0]


def payload(state: GameState, label: str, meta: dict, irreversible: str = "") -> dict:
    step = forking.step_payload(state, label, irreversible)
    step["sandbox"] = meta
    return _bar(step, state)


TAKE_BACK = ("undo_last", "restart_turn")


def must_replenish(state: GameState) -> bool:
    """No action is begun while a folder of the display is empty (the user's order, 23 December 2026). A choice inside a turn (a repeated or an extra action) and an action that is under
    way are not stopped: the rules replenish the display at the end of the turn only."""
    pr = state.prompt
    return pr is not None and pr.kind == "choose_action_card" and not pr.args and state.current_action is None and None in state.display


def _bar(step: dict, state: GameState) -> dict:
    """The moves of a step whose display has to be filled first are left out; `replenish` tells the page to offer the button."""
    if must_replenish(state):
        step["actions"] = [a for a in step["actions"] if a["kind"] in TAKE_BACK]
        step["replenish"] = True
    return step


def solo(state: GameState, meta: dict) -> GameState:
    """The player is alone: the empty seat's turn is handed back at once and its decisions are answered without a trace. Changes nothing when it is the player's decision."""
    me, bot = meta["controller"], meta["bot"]
    for _ in range(MAX_BOT_MOVES):
        if meta.get("endless") and state.end_triggered_by is not None and state.phase is Phase.FINAL_TURNS:        # (the points were set by hand: the game goes on)
            state.end_triggered_by, state.final_turns, state.phase = None, [], Phase.TURN
        pr = state.prompt
        if state.phase is Phase.OVER or pr is None:
            break
        if pr.kind == "choose_action_card" and pr.player == bot and not pr.args and state.current_action is None:
            if endgame.last_turn_done(state, bot):                                     # (the end was triggered and the empty seat's turn would have been the last one)
                game._end_game(state)
                continue
            state.active_player = me
            state.prompt = Prompt(kind="choose_action_card", player=me)
            state.checkpoint = turns.make_checkpoint(state)
            break
        a = bot_action(state, bot)
        if a is None:
            break
        try:
            state = apply(state, a)
        except (IllegalAction, NotImplementedError):
            break
    return state


def first_step(state: GameState, meta: dict) -> list:
    return [payload(state, "The board is ready", meta)]


def _log(old: GameState, act: Action, new: GameState, who: list) -> str:
    """The log of a move in BGA's words, as in a live game; the sandbox player sees both seats, so every card is named."""
    from ark_nova.live import bgalog
    return bgalog.texts(old, act, new, who)["full"]


def _manual(state_dict: dict) -> dict:
    """(a sandbox from before 23 December 2026, kept in the browser's tab, does not have the switch yet)"""
    return {**state_dict, "config": {**state_dict["config"], "manual_display": True}}


# ---- the cards a move draws are the player's to choose

PILES = {"draw": "main_deck", "reveal": "main_deck", "search": "main_deck", "discard": "main_discard", "endgame": "endgame_deck"}


def _pending(state: GameState) -> list:
    return ((state.prompt.args or {}).get("pending") or []) if state.prompt is not None and state.prompt.kind == "effects" else []


def draws(state: GameState, action: Action) -> list[dict]:
    """The unknown cards that a move of the player brings, found by playing it: [{kind, key, only}]. `kind`: "search" (a targeted draw: `only` = the cards it could find), "draw" (off the
    top of the draw pile: the Cards action, a bonus, Sprint, Digging ...), "reveal" (Hunter, Perception, Scuba Dive ...), "discard" (Scavenging), "endgame" (Adapt, Resistance); `key`: the
    card it brings. Nothing when the draw pile runs out and the discard pile is shuffled into it."""
    if action.kind in TAKE_BACK or not forking.is_legal(state, action):
        return []
    with recorder.recording() as rec:
        new = apply(state, action)
    if set(new.main_deck) - set(state.main_deck):
        return []
    known = {c for e in _pending(state) if e.get("kind") == "reveal" and e.get("revealed") for c in deck.peek_main_deck(state, e["x"])}          # (cards that lie open already)
    out = [{"kind": "search", "key": key, "only": fits} for fits, key in rec.searches]
    left = set(new.main_deck) | {key for _, key in rec.searches} | known
    out += [{"kind": "draw", "key": c} for c in state.main_deck if c not in left]
    i = action.args.get("index")
    if action.args.get("reveal") and isinstance(i, int) and i < len(_pending(new)):                    # (the move that shows the cards of an effect)
        e = _pending(new)[i]
        if e["kind"] == "reveal":
            out += [{"kind": "reveal", "key": c} for c in new.main_deck[:e["x"]] if c not in known]
        elif e["kind"] == "scavenge":
            out += [{"kind": "discard", "key": c} for c in e.get("cards") or []]
        elif e["kind"] == "adapt":
            out += [{"kind": "endgame", "key": c} for c in new.endgame_deck[:bonuses.adapt_counts(new, new.players[action.player], e)[0]]]
    return out


def _action(action_dict: dict) -> Action:
    return Action(int(action_dict["player"]), str(action_dict["kind"]), dict(action_dict.get("args") or {}))


def ask(state_dict: dict, meta: dict, action_dict: dict) -> list[dict]:
    """What the page offers before the move is played: a silhouette for each card of `draws`, without the card itself."""
    state = GameState.from_dict(_manual(state_dict))
    if int(action_dict.get("player", -1)) != meta["controller"] or must_replenish(state):
        return []
    return [{k: v for k, v in slot.items() if k != "key"} for slot in draws(state, _action(action_dict))]


def _stacked(state_dict: dict, action_dict: dict) -> dict:
    """The state with the chosen cards where the move takes them from (`draw`: a card or None = random for every entry of `ask`); the engine then plays the move as always."""
    act, want = _action(action_dict), action_dict["draw"]
    slots = draws(GameState.from_dict(state_dict), act)
    if not isinstance(want, list) or len(want) != len(slots):
        raise SandboxError("one card for every card that is drawn")
    chosen = [k for k in want if k is not None]
    if len(set(map(str, chosen))) != len(chosen) or any(k is not None and k not in (s.get("only") or state_dict[PILES[s["kind"]]]) for k, s in zip(want, slots)):
        raise SandboxError("that card cannot be drawn")
    piles = {name: [k for k in state_dict[name] if k not in chosen] for name in set(PILES.values())}
    if any(s["kind"] == "discard" for s in slots):
        random.SystemRandom().shuffle(piles["main_discard"])
    keys: dict[str, list] = {}
    for k, s in zip(want, slots):
        pile = piles[PILES[s["kind"]]]
        if k is None:                                                           # (random: the next card of the pile, for a targeted draw the next one that fits)
            k = next((c for c in pile if s["kind"] != "search" or c in s["only"]), None)
            if k is None:
                raise SandboxError("no card is left for that draw")
            pile.remove(k)
        keys.setdefault(s["kind"], []).append(k)
    out = {**state_dict, "endgame_deck": keys.get("endgame", []) + piles["endgame_deck"]}
    if keys.get("discard"):
        out["discard_order"] = keys["discard"] + piles["main_discard"]          # (the order the discard pile is taken from, engine/cards.py `settled_discard`)
    tops, found = keys.get("reveal", []) + keys.get("draw", []), keys.get("search", [])
    goal = {kind: sorted(v) for kind, v in keys.items()}
    for order in (found + tops, tops + found):                                  # (a move that searches and draws: whichever comes first)
        out["main_deck"] = order + piles["main_deck"]
        got: dict[str, list] = {}
        for s in draws(GameState.from_dict(out), act):
            got.setdefault(s["kind"], []).append(s["key"])
        if {kind: sorted(v) for kind, v in got.items()} == goal:
            return dict(out)
    raise SandboxError("these cards cannot be drawn together")


def play(state_dict: dict, meta: dict, action_dict: dict) -> list:
    """One move of the player: the steps that come out (always one)."""
    who = names(meta)
    if int(action_dict.get("player", -1)) != meta["controller"]:
        raise IllegalAction("only your own seat plays here")
    state_dict = _manual(state_dict)
    old = GameState.from_dict(state_dict)
    if must_replenish(old) and str(action_dict.get("kind")) not in TAKE_BACK:
        raise IllegalAction("fill the display first")
    if action_dict.get("draw"):
        state_dict = _stacked(state_dict, action_dict)
        old = GameState.from_dict(state_dict)
    if (action_dict.get("args") or {}).get("refill"):                          # (the player's own "Replenish the display" between the two snaps of Snapping 2: this once the deck fills it)
        state_dict = {**state_dict, "config": {**state_dict["config"], "manual_display": False}}
    first = forking.play(state_dict, action_dict, who)
    act = Action(int(action_dict["player"]), str(action_dict["kind"]), dict(action_dict.get("args") or {}))
    new = GameState.from_dict(first["engine_state"])
    label = _log(old, act, new, who)
    new.config.manual_display = True
    after = solo(new, meta)
    if after.to_dict() != first["engine_state"]:                              # (the empty seat had something to answer or its turn came: the step shows the board after it)
        fresh = payload(after, label, meta, first.get("irreversible_reason") or "")
        first = {**first, **{k: fresh[k] for k in fresh if k not in ("irreversible", "irreversible_reason")}}
    first["label"] = label
    first["sandbox"] = meta
    return [_bar(first, after)]


# ---- edits --------------------------------------------------------------------------------------------------------------------------

def _new_token_id(state: GameState) -> int:
    return max([t.id for q in state.players for t in q.tokens] + [t.id for t in state.board_tokens], default=0) + 1


def _take(state: GameState, key: str) -> str:
    """Takes a card from wherever it lies outside the zoos; returns the pile ('' = the card is not to be had)."""
    me = state.players[0]
    for name, lst in (("deck", state.main_deck), ("discard", state.main_discard), ("endgame", state.endgame_deck), ("endgame", state.endgame_discard), ("hand", me.hand), ("endgame", me.endgame_hand), ("stored", me.stored)):
        if key in lst:
            lst.remove(key)
            return name
    if key in state.display:
        state.display[state.display.index(key)] = None
        return "display"
    return ""


def _shown(state: GameState, endgame_card: bool) -> int:
    """How many cards on top of the deck lie open for an effect that waits for its choice (Hunter, Perception, Scuba Dive; Adapt, Resistance): they are still in the deck."""
    if endgame_card:
        return max([bonuses.adapt_counts(state, state.players[e.get("player", state.prompt.player)], e)[0] for e in _pending(state) if e.get("kind") == "adapt" and e.get("revealed")] or [0])
    return max([int(e.get("x") or 0) for e in _pending(state) if e.get("kind") == "reveal" and e.get("revealed")] or [0])


def _draw(state: GameState, args: dict, endgame_card: bool = False) -> str:
    """The card an edit asks for: the one it names, or the top card of the deck (below the cards an effect has revealed)."""
    key = args.get("card")
    if key is None:
        n = _shown(state, endgame_card)
        if endgame_card:
            if len(state.endgame_deck) <= n:
                raise SandboxError("the endgame deck is empty")
            return state.endgame_deck.pop(n)
        deck.ensure_main_deck(state, n + 1)
        if len(state.main_deck) <= n:
            raise SandboxError("the deck is empty")
        return state.main_deck.pop(n)
    key = str(key)
    if (key in set(deck_cards("endgame", state.config.marine_worlds))) != endgame_card:
        raise SandboxError("that card does not go there")
    if not _take(state, key):
        raise SandboxError("that card is already in play")
    return key


def _draw_out(state: GameState, args: dict, endgame_card: bool = False) -> str:
    """`_draw` for a card that goes to the player: only when it lay in the display do the others move up; a card from the deck leaves the display and its gaps as they are."""
    before = sum(c is not None for c in state.display)
    key = _draw(state, args, endgame_card)
    if sum(c is not None for c in state.display) < before:
        game._refill_display(state)
    return key


def _name(key: str) -> str:
    return nice_name(data.cards_by_key()[key]["name"])


def _drop_tokens(state: GameState, key: str) -> None:
    """The cubes that lie on a card leave the board with it."""
    for q in state.players:
        q.tokens = [t for t in q.tokens if not t.location.startswith(key + "_")]


def _slot(args: dict, name: str, n: int) -> int:
    i = args.get(name)
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < n:
        raise SandboxError("which space?")
    return i


def _building(p, args: dict) -> Building:
    b = next((b for b in p.buildings if b.id == args.get("id")), None) if args.get("id") is not None else next((b for b in p.buildings if [b.x, b.y] == list(args.get("at") or [])), None)
    if b is None:
        raise SandboxError("there is no building")
    return b


def _leave(state: GameState, p, key: str) -> None:
    """A played sponsor leaves the zoo, with the cubes on it."""
    p.sponsors.remove(key)
    _drop_tokens(state, key)
    state.main_discard.append(key)


def edit(state: GameState, meta: dict, op: str, args: dict) -> tuple[GameState, dict, str]:
    """Apply an edit of the player; returns the new state, the new meta and the line of the log. The inputs are not changed."""
    state, meta = copy.deepcopy(state), copy.deepcopy(meta)
    fn = EDITS.get(op)
    if fn is None:
        raise SandboxError(f"unknown edit {op!r}")
    label = fn(state, meta, state.players[meta["controller"]], args)
    if op == "set_value":
        meta["endless"] = endgame.reached(state, meta["controller"])
    icons.sync_all(state)
    return state, meta, label


# ---- numbers, action cards, workers, tiles

def _set_value(state, meta, p, args):
    field = str(args.get("field"))
    if field not in FIELDS:
        raise SandboxError("which number?")
    lo, hi = FIELDS[field]
    v = max(lo, min(hi, int(args.get("value"))))
    setattr(p, field, v)
    return f"Edit: {v} {FIELD_NAMES[field]}"


def _reorder(state, meta, p, args):
    order = list(args.get("order") or [])
    if sorted(map(str, order)) != sorted(c.type for c in p.action_cards):
        raise SandboxError("the five action cards, each once")
    by = {c.type: c for c in p.action_cards}
    p.action_cards = [by[t] for t in order]
    ca = state.current_action                                                   # (in the middle of an action: the chosen card keeps its strength, its place is the new one)
    if ca is not None and ca.get("type") in order and ca.get("slot") and ca.get("owner", ca.get("seat")) == p.seat:
        ca["slot"] = order.index(ca["type"]) + 1
    return "Edit: action cards " + ", ".join(t.capitalize() for t in order)


def _set_card(state, meta, p, args):
    card = next((c for c in p.action_cards if c.type == str(args.get("type"))), None)
    v, level = int(args.get("variant", card.variant if card else 0)), int(args.get("level", card.level if card else 1))
    if card is None or not 0 <= v <= 4 or (v and not state.config.marine_worlds) or level not in (1, 2):
        raise SandboxError("the variants 1-4 are a Marine Worlds feature")
    card.variant, card.level = v, level
    return f"Edit: {card.type.capitalize()} {'II' if level == 2 else 'I'}" + (f", variant {v}" if v else "")


def _workers(state, meta, p, args):
    if args.get("what") == "add":
        locked = bonuses.worker_tokens(p, "supply_")
        if not locked:
            raise SandboxError("no worker is left")
        locked[0].location = "reserve"                                          # (set, not hired: the maps that pay for a worker do not)
        return "Edit: a worker more"
    ready = bonuses.worker_tokens(p, "reserve")
    if args.get("what") != "remove" or not ready:
        raise SandboxError("no worker is free")
    used = {t.location for t in p.tokens}
    ready[0].location = next(f"supply_{i}" for i in (1, 2, 3, 4) if f"supply_{i}" not in used)
    return "Edit: a worker less"


def _remove_tile(state, meta, p, args):
    tok = next((t for t in p.tokens if t.location == str(args.get("location")) and t.location.startswith(("partner_", "university_"))), None)
    if tok is None:
        raise SandboxError("there is nothing")
    p.tokens.remove(tok)
    p.uni_cards.pop(tok.type.replace("fac-science-", ""), None)
    return "Edit: " + ("a partner zoo" if tok.location.startswith("partner_") else "a university") + " removed"


# ---- cards

def _add_hand(state, meta, p, args):
    eg = args.get("zone") == "endgame"
    key = _draw_out(state, args, eg)
    (p.endgame_hand if eg else p.hand).append(key)
    return f"Edit: {_name(key)} added to the hand"


def _add_played(state, meta, p, args):
    """A card goes straight into the zoo, whatever it costs and asks for. An animal: no enclosure, no appeal, no ability, only its icons. A sponsor: played by the engine, its effects are
    pending, then the player goes on where they were (like a sponsor played with a Marketing token, `bonuses.use_token`)."""
    zone, key = str(args.get("zone")), str(args.get("card"))
    if zone not in ("animals", "sponsors") or key[:1] != zone[0].upper() or key not in data.cards_by_key():
        raise SandboxError("that card does not go there")
    if zone == "animals":
        p.animals.append(_draw_out(state, {"card": key}))
        return f"Edit: {_name(key)} added to the zoo"
    pr, ca = state.prompt, state.current_action
    if pr is None or pr.player != p.seat or (ca is not None and (ca.get("type") == "break" or ca.get("seat") != p.seat)):
        raise SandboxError("no sponsor can be added at this moment")
    if sponsors_action.has_unimplemented_effect(key):
        raise SandboxError("the effect of that sponsor is not implemented")
    p.hand.append(_draw_out(state, {"card": key}))                              # (the engine plays it from the hand)
    if pr.kind != "effects":
        if ca is None:                                                          # between two actions: a Clever of the sponsor waits for the end of the action that follows
            state.current_action = {"seat": p.seat, "type": "window", "strength": 0, "after": [], "pre_card": pr.kind == "choose_action_card"}
            resume = {"kind": "restore", "player": pr.player, "prompt_kind": pr.kind, "args": pr.args}
        else:
            resume = {"kind": "prompt", "prompt_kind": pr.kind, "args": pr.args}
        effects.open_prompt(state, p.seat, [], resume)
    state.prompt.args["pending"].extend(game.play_sponsor_outside_action(state, p.seat, key))
    if not state.prompt.args["pending"]:
        game._resume_after_effects(state)
    return f"Edit: {_name(key)} added to the zoo"


def _discard(state, meta, p, args):
    """A card of the player goes to the trash: from the hand, the endgame cards, the storage, or a played one (a sponsor takes its building with it)."""
    key, zone = str(args.get("card")), str(args.get("zone"))
    lst = {"hand": p.hand, "endgame": p.endgame_hand, "stored": p.stored, "animals": p.animals, "sponsors": p.sponsors}.get(zone)
    if lst is None or key not in lst:
        raise SandboxError("that card is not there")
    if zone == "sponsors":
        _leave(state, p, key)
        p.buildings = [b for b in p.buildings if SPONSOR_OF.get(b.type) != key]
    else:
        lst.remove(key)
        (state.endgame_discard if zone == "endgame" else state.main_discard).append(key)
        _drop_tokens(state, key)
    return f"Edit: {_name(key)} discarded"


def _display_add(state, meta, p, args):
    i = _slot(args, "index", len(state.display))
    if state.display[i] is not None:
        raise SandboxError("that folder is full")
    key = _draw(state, args)
    state.display[i] = key
    return "\n".join([f"Edit: {_name(key)} added to the display", *_waves(state, key)])


def _waves(state, added: str) -> list[str]:
    """A card with a Wave icon came into the display: the leftmost other card goes and the rest moves up. Returns the line of the log."""
    gone = next((c for c in state.display if c and c != added), None)
    if gone is None or not game.is_wave(added):
        return []
    recorder.mark(state, "refill")                                              # (the board of the line before)
    state.display[state.display.index(gone)] = None
    marks.discard(state, gone)
    game._refill_display(state)
    return [f"{_name(gone)} is removed from the display by the wave"]


def _replenish(state, meta, p, args):
    """The button: all empty folders get cards from the deck, with every wave they bring, by the rules, until the display is full."""
    if None not in state.display:
        raise SandboxError("the display is full")
    from ark_nova.live import bgalog
    old, log = copy.deepcopy(state), bgalog.Lines(p.seat, names(meta)[p.seat])
    state.config.manual_display = False
    try:
        game._refill_display(state)
        bgalog._display_refill(old, state, log)
    finally:
        state.config.manual_display = True
    return "\n".join(x[2] for x in log.items) or "The display is replenished"


def _display_remove(state, meta, p, args):
    i = _slot(args, "index", len(state.display))
    key = state.display[i]
    if key is None:
        raise SandboxError("that folder is empty")
    state.display[i] = None                                                     # (thrown away by hand: the other cards stay where they lie)
    state.main_discard.append(key)
    _drop_tokens(state, key)
    return f"Edit: {_name(key)} removed from the display"


def _display_move(state, meta, p, args):
    i, j = _slot(args, "index", len(state.display)), _slot(args, "to", len(state.display))
    key = state.display[i]
    if key is None:
        raise SandboxError("that folder is empty")
    state.display.insert(j, state.display.pop(i))
    return f"Edit: {_name(key)} moved to folder {j + 1}"


# ---- the shared board

def _set_project(state, meta, p, args):
    pool = deck_cards("base_project", bool(state.config.marine_worlds))
    i, key, old = _slot(args, "slot", len(state.base_projects)), args.get("card"), list(state.base_projects)
    if key is None:
        key = random.SystemRandom().choice([k for k in pool if k not in old])
    if key not in pool:
        raise SandboxError("that is not a base project")
    if key in old and key != old[i]:                                             # (one of the other two: they change places)
        state.base_projects[old.index(key)] = old[i]
    elif key != old[i]:
        _drop_tokens(state, old[i])
        for q in state.players:
            if key in q.hand:
                q.hand.remove(key)
        if key in state.main_discard:
            state.main_discard.remove(key)
    state.base_projects[i] = key
    state.base_projects_unused = [k for k in pool if k not in state.base_projects]
    state.config = _replace(state.config, base_projects=list(state.base_projects))
    return f"Edit: base project {i + 1} is {_name(key)}"


def _set_bonus(state, meta, p, args):
    th = str(args.get("threshold"))
    places = meta["initial"].get(th)
    if places is None:
        raise SandboxError("which bonus?")
    i, bonus = _slot(args, "slot", len(places)), args.get("bonus")
    left = {t: [b in (state.conservation_options.get(t) or []) for b in bs] for t, bs in meta["initial"].items()}      # (which places still hold their bonus: a taken one stays taken)
    pool = bonus_pool(state.config.marine_worlds)
    if bonus is None:
        bonus = random.SystemRandom().choice([b for b in pool if not any(b in bs for bs in meta["initial"].values())])
    if bonus not in pool:
        raise SandboxError("that is not a bonus of this game")
    for t, bs in meta["initial"].items():                                          # (on the board already: the two change places)
        for j, b in enumerate(bs):
            if b == bonus and (t, j) != (th, i):
                bs[j], left[t][j] = places[i], left[t][j] and left[th][i]
    places[i], left[th][i] = bonus, True
    state.conservation_options = {**state.conservation_options, **{t: [copy.deepcopy(b) for b, on in zip(bs, left[t]) if on] for t, bs in meta["initial"].items()}}
    return f"Edit: the bonus at {'16 reputation' if th == '99' else th + ' conservation'} is {_bonus_text(bonus)}"


# ---- buildings

def places(state: GameState, p, typ: str, moved=None) -> list:
    """Where a building may go: the places of the rules, as if it were bought with the Build action (its level, its variant) or came with its sponsor; [] = nowhere, or it stands already.
    `moved`: a building that stands already and is dragged; it goes where it could be built beside the others.
    Nothing is paid here, so the money (Enigma Isle: 1 for a water / rock space) does not count."""
    key = SPONSOR_OF.get(typ)
    if key is not None:
        if key in p.sponsors and moved is None:
            return []
        rules = effects.build_rules(key, bool(state.config.marine_worlds))[1]
    else:
        rules = {"terrain_hexes": 1} if any(c.type == "build" and c.variant == 4 for c in p.action_cards) else {}          # (Terrain Build: one rock / water space)
    was, p.money, all_of_them = p.money, 999, p.buildings
    p.buildings = [b for b in all_of_them if b is not moved]
    try:
        return effects.build_options(state, p.seat, typ, rules)
    finally:
        p.money, p.buildings = was, all_of_them


def all_places(state_in: dict, meta: dict, move=None) -> dict:
    """{building: [[x, y, rotation], ...]} for every building on offer: what the page lets the player choose and put down. `move`: the id of a building that is dragged, only its places."""
    state = GameState.from_dict(state_in)
    p = state.players[meta["controller"]]
    if move is not None:
        b = _building(p, {"id": move})
        return {b.type: [list(s) for s in places(state, p, b.type, b)]}
    return {b["type"]: [list(s) for s in places(state, p, b["type"])] for b in buildings_on_offer(bool(state.config.marine_worlds)) if build_action.knows_shape(b["type"])}


def _build(state, meta, p, args):
    typ = str(args.get("type"))
    if not build_action.knows_shape(typ) or typ not in {b["type"] for b in buildings_on_offer(bool(state.config.marine_worlds))}:
        raise SandboxError("that building is not in this game")
    if SPONSOR_OF.get(typ) in p.sponsors:
        raise SandboxError("that sponsor is already in the zoo")
    x, y, k = (int(args.get(n, 0)) for n in ("x", "y", "rotation"))
    if (x, y, k) not in {tuple(s) for s in places(state, p, typ)}:
        raise SandboxError("the building does not fit there")
    key = SPONSOR_OF.get(typ)
    if key is not None:
        if not _take(state, key):
            raise SandboxError("that card is already in play")
        p.sponsors.append(key)
        game._put_sponsor_tokens(state, p, key)
    p.buildings.append(Building(id=max([b.id for b in p.buildings], default=0) + 1, type=typ, x=x, y=y, rotation=k))
    return f"Edit: {_name(key) if key else _building_name(typ)} added"


def _move(state, meta, p, args):
    b = _building(p, args)
    x, y, k = (int(args.get(n, 0)) for n in ("x", "y", "rotation"))
    if (x, y, k) not in {tuple(s) for s in places(state, p, b.type, b)}:
        raise SandboxError("the building does not fit there")
    b.x, b.y, b.rotation = x, y, k
    return f"Edit: {_building_name(b.type)} moved"


def _demolish(state, meta, p, args):
    b = _building(p, args)
    p.buildings.remove(b)
    key = SPONSOR_OF.get(b.type)
    if key in p.sponsors:
        _leave(state, p, key)
    return f"Edit: {_building_name(b.type)} removed"


def _set_map(state, meta, p, args):
    """Another map: every building leaves with the sponsor it came with; everything else (cards, cubes, partner zoos, universities, bonuses that were taken) stays, but the cards stored in the Caves (map 11) and the animals rescued with the Rescue Station (map 10) are discarded."""
    new = str(args.get("map"))
    if new not in {m["id"] for m in available_maps(bool(state.config.marine_worlds), state.config.map_options)}:
        raise SandboxError("choose a map")
    if state.current_action is not None or state.prompt is None or state.prompt.kind != "choose_action_card" or state.prompt.args:
        raise SandboxError("finish the action first")
    for key in {SPONSOR_OF.get(b.type) for b in p.buildings} & set(p.sponsors):
        _leave(state, p, key)
    if new != p.map_id:                                                         # (map 11, Caves: the cards stored under its notepad are discarded; map 10, Rescue Station: the rescued animals too, owner 2026-12-25)
        for key in p.stored + p.rescued:
            _drop_tokens(state, key)
        state.main_discard += p.stored + p.rescued
        p.stored, p.rescued = [], []
    state.config = _replace(state.config, maps=[new, new])
    for q in state.players:
        q.map_id, q.buildings = new, game._initial_buildings(new, q.seat)
        for flag in ("full_map_paid", "built_now"):                             # (they belong to the buildings that are gone)
            q.flags.pop(flag, None)
    return f"Edit: map {new}"


def _building_name(typ: str) -> str:
    return _name(SPONSOR_OF[typ]) if typ in SPONSOR_OF else f"enclosure {typ[5:]}" if typ.startswith("size-") else typ.replace("-", " ")


def _replace(cfg, **kw):
    import dataclasses
    return dataclasses.replace(cfg, **kw)


def _bonus_text(b: dict) -> str:
    (k, v), = b.items()
    return k.replace("bonus-", "").replace("-", " ") + (f" {v}" if v != 1 else "")


def _add_tile(state, meta, p, args):
    seat, tile, name = p.seat, str(args.get("tile")), str(args.get("name"))
    prev = state.prompt
    if prev is None:
        raise SandboxError("not now")
    if tile == "partner":
        if name not in association.CONTINENTS or len(association.partners(p)) >= association.MAX_PARTNERS:
            raise SandboxError("no room for another partner zoo")
        tok, category = Token(_new_token_id(state), f"partner-{name}", ""), None
    elif tile == "university":
        if len(association.universities(p)) >= association.MAX_UNIVERSITIES:
            raise SandboxError("no room for another university")
        if name in UNIVERSITIES:
            tok, category = Token(_new_token_id(state), name, ""), None
        elif name in association.category_pool(state):
            tok, category = Token(_new_token_id(state), "fac-generic", ""), name
        else:
            raise SandboxError("nobody can take that university (taken, or not in this game)")
    else:
        raise SandboxError("a partner zoo or a university")
    own_context = state.current_action is None and prev.kind != "effects"          # (a waiting prompt: the bonuses of the space are opened as effects, then the prompt comes back)
    if own_context:
        state.current_action = {}
    try:
        if tile == "partner":
            association.place_partner(state, p, tok)
        else:
            association.place_university(state, p, tok, category)
    finally:
        pending = bonuses.drain(state) if own_context else []
        if own_context:
            state.current_action = None
    if pending:
        effects.open_prompt(state, seat, pending, {"kind": "restore", "prompt_kind": prev.kind, "player": prev.player, "args": prev.args})
    label = {"partner": "partner zoo", "university": "university"}[tile]
    return f"Edit: {label} {name.replace('fac-', '').replace('-', ' ')} added"


EDITS = {"set_value": _set_value, "reorder": _reorder, "set_card": _set_card, "workers": _workers, "add_tile": _add_tile, "remove_tile": _remove_tile,
         "add_hand": _add_hand, "add_played": _add_played, "discard": _discard, "display_add": _display_add, "display_remove": _display_remove, "display_move": _display_move, "replenish": _replenish, "set_map": _set_map,
         "set_project": _set_project, "set_bonus": _set_bonus, "build": _build, "move": _move, "demolish": _demolish}


def edit_payload(state_dict: dict, meta: dict, op: str, args: dict) -> dict:
    state = GameState.from_dict(_manual(state_dict))
    with recorder.recording() as rec:                                           # (a wave: a board per log line)
        new, meta2, label = edit(state, meta, op, args)
    if new.checkpoint is not None:                         # an edit is not an action: the turn can be taken back to the state with the edit in it, not before it
        new.checkpoint = turns.make_checkpoint(new)
    step, lines = payload(new, label, meta2), label.split("\n")
    if op == "replenish":
        forking.add_sub_steps(step, state, rec.marks)
    elif len(lines) > 1 and len(rec.marks) >= len(lines) - 1:
        step["sub_steps"] = [{"label": line, "state": {**view, "main_deck_known": len(view["main_deck"])}} for line, view in ((line, forking.state_view(board)) for line, (_, board) in zip(lines[:-1], rec.marks))]
        step["sub_label"] = lines[-1]
    return step
