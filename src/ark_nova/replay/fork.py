"""Forking a replay: play on from any step that the engine played, for both seats, with the deck order fixed by a seed.

The fork page keeps the whole engine state in the browser (the server stays stateless): every move is posted with the state it applies to, checked against
`legal_actions`, applied, and the new state comes back together with everything the viewer shows and the legal actions of the next decision.

Seed: the order of the cards still in the draw pile and in the endgame deck. Seed 1 is the order of the replay (the cards the log shows being drawn first, the
rest shuffled with seed 1); any other seed shuffles the cards that were never seen with that seed (`reorder_decks`), the same way for every fork point,
so two forks with the same seed see the same cards come up in the same order. The page numbers the seeds of a table: #000 = seed 1, #001 = seed 2, …
(web/js/load.js); a request without a seed gets FIRST_SEED.
"""
import copy
import json
from collections import Counter
import re

from ark_nova.names import nice_name
from ark_nova import data
from ark_nova.engine.actions import Action
from ark_nova.engine.build_action import SIZES, UNIQUE_SHAPES, knows_shape, shape_of
from ark_nova.engine import recorder, turns
from ark_nova.engine.game import IllegalAction, apply, deck_cards, legal_actions
from ark_nova.engine.rng import Rng, build_deck
from ark_nova.engine.state import GameState, Phase
from ark_nova.replay.options import effect_name, step_options
from ark_nova.replay.view import state_view

DEFAULT_SEED = 1
FIRST_SEED = 2                                                             # the seed of a fork when none is sent: the page's #001 (the page shows a seed as its number - 1, seed 1 = #000)
MAX_SEED = 1_000_000                                                       # (the page counts the seeds of a table up from #001: web/js/load.js `nextForkSeed`)
_CARD = re.compile(r"^[ASPF]\d{3}$")
_MOVE = re.compile(r"^\d+(\.\d+)?$")


def move_addresses(steps: list[dict]) -> list[str]:
    """The address of every step as the fork page numbers it (web/js/playback.js `computeMoveNumbers` + `moveHash` with every step shown, no merged runs): BGA's move number,
    then `.k` for the k-th later step of the same move ("145", "145.2"). A fork's address is its move and its seed counter: `seed=145.2-006` (web/js/forksave.js)."""
    out, top, prev, sub = [], -1, None, 0
    for s in steps:
        mid = s.get("move_id")
        silent = mid is None and not str(s.get("label") or "").strip()           # (a step without text shares the number too: web/js/pov.js `silentStep`)
        hi = int(mid) if mid is not None else max(top, 0) if s.get("subNext") or silent else top + 1          # (a later line of the same move shares its number: web/js/fork.js `expandSubSteps`)
        mf = s.get("move_from")
        lo = int(mf) if mid is not None and mf is not None else hi
        n = lo if lo > top else hi
        top = max(top, hi)
        sub = sub + 1 if n == prev else 0
        prev = n
        out.append(str(n) + (f".{sub}" if sub else ""))
    return out


def step_of_move(steps: list[dict], move) -> int | None:
    """The step of a move address ("145.2"; None: no such address)."""
    move = str(move).strip().lstrip("#")
    if not _MOVE.match(move):
        return None
    try:
        return move_addresses(steps).index(move)
    except ValueError:
        return None


def reorder_decks(state: GameState, seed: int) -> GameState:
    """A copy of the state whose draw pile and endgame deck follow `seed` (see the module text). The seed 1 keeps the replay's order. With every seed the discard pile at the
    fork point gets a fixed order of its own (`fix_discard`)."""
    st = copy.deepcopy(state)
    st.config.bga_break_tokens = False                                      # a fork plays by the rules: no notepad token in the break's income (BGA's logs may have one)
    st.config.confirm_turns = True                                          # a fork plays like the sandbox and live play: the turn waits at `confirm_turn` (the player may still use a token / the Harbor sale there, and nothing of it leaks into the next player's turn); the replay's own states run without (BGA's logs have no Confirm)
    st.config.one_player = True                                             # the fork's player plays both seats: the other seat's decision (the scoring card discard, a Pilfering) does not end the undo (engine/turns.py)
    st.config.reveal_first = True                                           # a Hunter / Perception / Scuba Dive reveals its cards with a move of its own first (it cannot be taken back), then the choice
    fix_discard(st, seed)
    if seed != st.seed.tail_seed:
        _reseed(st, seed)
    from ark_nova.engine.game import flush_refill
    flush_refill(st)                                                        # a replay's state can wait with the display gaps of the last turn (`refill_pending`: BGA refills after the notepad tokens the player may still use; the replay fills them when the next card is chosen); a fork confirms its turns, so the gaps are filled now, from the seed's pile (791369985 #274)
    for q in st.players:
        q.flags.pop("turn_window", None)                                    # (that turn is over: nothing of it is left to use in a fork)
    fork_checkpoint(st)
    return st


def fork_checkpoint(st: GameState) -> None:
    """The fork point is where Undo / Restart of the fork's first turn reach back to. A replay's states run without `confirm_turns`, so they carry no checkpoint, and
    `turns.track` makes one only when a turn begins: a fork made at the start of a turn (or in its middle) had no Undo / Restart until the next turn, and an Animals
    action at level II strength 5 with no animal to play was stuck (963140897 #401.3, owner 2026-12-15). A fork of a fork gets a new one too (its old one holds the
    deck order from before the reseed)."""
    from ark_nova.engine import turns
    st.checkpoint = None
    if st.phase not in turns.PLAYING or st.prompt is None:
        return
    seat = turns._income_seat(st)
    if turns._in_break(st):
        if seat is not None:
            st.checkpoint = turns.make_checkpoint(st, seat, in_break=True)          # (a player's break income: as `turns.track` makes it)
        return                                                                       # (elsewhere in the break nothing is taken back)
    st.checkpoint = turns.make_checkpoint(st)


def _reseed(st: GameState, seed: int) -> None:
    rng = Rng(seed)
    cfg = st.config
    main = build_deck(deck_cards("main", cfg.marine_worlds, cfg.promo_cards), st.seed.main_order, rng)
    endgame = build_deck(deck_cards("endgame", cfg.marine_worlds), st.seed.endgame_order, rng)
    keep_m, keep_e = set(st.main_deck), set(st.endgame_deck)
    st.main_deck = [c for c in main if c in keep_m]
    st.endgame_deck = [c for c in endgame if c in keep_e]
    after = Rng(seed)
    after.next_u64()
    st.rng = after.state                                                   # (what the game still draws by chance depends on the seed too)
    st.seed.tail_seed = seed


DISCARD_STREAM = 0x6A09E667F3BCC909                                      # (the discard pile's order has a random stream of its own: the same seed, another sequence than the decks' and the game's)


def fix_discard(state: GameState, seed: int) -> None:
    """A fork: the cards in the discard pile at the fork point are shuffled once with `seed` into the order they are taken from (top first, `state.discard_order`): Scavenging
    takes the top cards and does not shuffle, an empty draw pile gets the pile in this order. Cards discarded later go to random places of it (engine/cards.py `settle_discard`),
    so the cards of the fork point always come up in this order, wherever the new ones lie. The order depends only on the seed and the cards in the pile."""
    pile = sorted(state.main_discard)
    Rng(seed ^ DISCARD_STREAM).shuffle(pile)
    state.discard_order = pile


def shapes() -> dict:
    """The cells of every building relative to its anchor, in axial coordinates (q, r), for rotation 0: the viewer turns them (rotation k = k * 60 degrees clockwise
    around the anchor, as `engine.board.rotate`) to draw a building that is being placed."""
    return {t: [list(o) for o in shape_of(t)] for t in sorted(set(SIZES) | set(UNIQUE_SHAPES)) if knows_shape(t)}      # (the sponsors' buildings too)


TOKEN_NAMES = {"bonus-sponsor-gray": "Marketing", "bonus-extra-shift": "Extra Shift", "bonus-icon": "Icon", "bonus-ignore-conditions": "Ignore conditions"}    # (the notepad tokens, by the name the player knows; never the raw key)


def token_name(key) -> str:
    return TOKEN_NAMES.get(str(key), str(key).removeprefix("bonus-").replace("-", " ").capitalize())


def _name(key: str) -> str:
    """A card's name as the page writes it ("Zoo School", "Expert on Africa": names.nice_name = util.js `title`), not the data's capitals."""
    c = data.cards_by_key().get(key)
    return nice_name((c or {}).get("name", key)) if isinstance(c, dict) else key


def _fmt(v) -> str:
    if isinstance(v, str):
        return _name(v) if _CARD.match(v) else v
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (list, tuple)):
        return "(" + ", ".join(_fmt(x) for x in v) + ")" if v and all(isinstance(x, (int, float)) for x in v) else ", ".join(_fmt(x) for x in v)
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {_fmt(x)}" for k, x in v.items()) + "}"
    return str(v)


def _variant(v: str) -> str:
    return f"{v[:-1].capitalize()} {v[-1]}" if v and v[-1].isdigit() else v


_TRADE_TEXT = {"trade_money": "Trade 1 X token for 5 money", "trade_x": "Trade 5 money for 1 X token",
               "rep_x": "Trade 1 X token for 1 reputation", "rep_money": "Trade 5 money for 1 reputation"}      # (Sponsors variant 1)


ALSO_WORDS = {"x_tokens": "X token", "xtoken": "X token"}
SLOT_NAMES = ("First slot", "Second slot", "Third slot")                          # (the slots of a conservation project, as BGA names them)


def describe_action(a: Action, state: GameState | None = None) -> str:
    """One line for a legal action."""
    args = dict(a.args)
    k = a.kind
    if k == "undo_initial":
        return "Undo"
    if k == "choose_action_card":
        spend = args.pop("spend", 0)
        text = f"Choose {args.pop('type', '?').capitalize()}" + (f", spend {spend} X token{'s' if spend != 1 else ''}" if spend else "")
        return text + (", hypnosis" if args.pop("hypnosis", False) else "")
    if k == "skip_action" and args.get("hypnosis"):
        args.pop("hypnosis")
        return f"Hypnosis: put the opponent's {str(args.pop('type', '?')).capitalize()} card back on slot 1 and gain an X token"
    if k == "skip_action":
        return f"Skip {str(args.pop('type', '?')).capitalize()}: put it on slot 1 and gain an X token"
    if k == "place_building":
        extra = " (additional)" if args.pop("extra", False) else ""
        move = args.pop("move", False)                                            # BDW2: the crane moves an enclosure that stands on the map
        t_, x_, y_, r_ = args.pop("type", "?"), args.pop("x", "?"), args.pop("y", "?"), args.pop("rotation", 0)
        if move:
            return f"Move the {t_} to ({x_}, {y_}) rotation {r_} (crane)"
        return f"Place {t_} at ({x_}, {y_}) rotation {r_}{extra}"
    if k == "choose_release":
        where = args.get("building")
        return f"Release {_name(args.get('release', '?'))}" + (f" (empty the enclosure at {where[0]}, {where[1]})" if where else "")
    if k == "choose_slot" and isinstance(args.get("slot"), int):                           # (players count the slots from 1)
        return SLOT_NAMES[args.pop('slot')] + "".join(f", {k2} {_fmt(v)}" for k2, v in args.items())        # (BGA's words: "First slot", "Second slot", "Third slot")
    if k == "sponsor_side" and args.get("op") in _TRADE_TEXT:
        return _TRADE_TEXT[args.pop("op")]
    if k == "play_animal":
        src =" from the display" if args.pop("from_display", False) else ""
        card = _name(args.pop("card", "?"))
        where = f" at ({args.pop('x')}, {args.pop('y')})" if "x" in args and "y" in args else ""
        args.pop("index", None)                                                            # (map T2: the placement bonus that plays it)
        return f"Play {card}{src}{where}" + ("".join(f", {k2}={_fmt(v)}" for k2, v in args.items()))
    if k == "play_sponsor":
        return f"Play {_name(args.pop('card', '?'))}" + (" from the display" if args.pop("from_display", False) else "")
    if k == "take_cards":
        mode = args.pop("mode", "")
        if mode == "deck":
            n = args.pop("count", 1)
            return f"Draw {n} card{'s' if n != 1 else ''} from the deck"
        return ("Snap " if mode == "snap" else "Take ") + _name(args.pop("card", "?")) + (" from the display" if mode == "snap" else " from reputation range")
    if k in ("choose_effect", "skip_effect"):
        pending = (state.prompt.args.get("pending") if state is not None and state.prompt is not None else None) or []
        i = args.pop("index", 0)
        if args.get("refill"):                                                              # (Snapping 2: between the two snaps)
            return "Replenish the display"
        e = pending[i] if isinstance(i, int) and 0 <= i < len(pending) else {}
        name = effect_name(e) or str(e.get("kind", "effect")).replace("_", " ").capitalize()
        if e.get("kind") == "gain" and e.get("res"):                                          # (a gain the player collects: say what it is, not just "Gain")
            word = {"x_tokens": "X token", "xtoken": "X token"}.get(e["res"], str(e["res"]))
            src = e.get("source")
            also = "".join(f" and {v} {ALSO_WORDS.get(r, r)}" for r, v in (e.get("also") or {}).items())          # (the Explorer: appeal and money)
            name = f"Gain {e.get('n', 1)} {word}{also}" + (f" ({_name(src)})" if isinstance(src, str) and src[:1] in "ASPF" and src[1:4].isdigit() else "")
        if e.get("kind") == "rep_bonus" and k == "skip_effect":                            # Marine Worlds: declining the 16 reputation bonus pays 1 appeal and leaves the bonus there
            return "Take 1 appeal instead (the 16 reputation bonus stays for later)"
        if e.get("kind") == "species_bonus":                                              # BDW1: the second icon of a species
            name = f"Second {e.get('icon')} icon"
        rest = args.pop("args", None) or {}
        choice = f": {args.pop('gain')}" if isinstance(args.get("gain"), str) else ""         # (an effect that offers a choice of gains: the options differ only in this)
        if e.get("kind") == "boost" and isinstance(args.get("slot"), int):                 # Boost: the two options differ only in the slot
            choice = f" {args.pop('slot')}"
        return ("Skip: " if k == "skip_effect" else "") + name + choice + "".join(f", {k2} {_fmt(v)}" for k2, v in rest.items())
    if k == "use_token":
        return "Use the " + token_name(args.pop("token", "?")) + " token"
    if k == "choose_map":
        return "Select map " + str(args.pop("map", "?"))
    if k == "draft_pick":
        return "Pick " + _variant(args.pop("variant", "?"))
    if k == "draft_keep":
        return "Keep " + " and ".join(_variant(v) for v in args.pop("keep", []))
    if k == "discard_cards":
        return "Discard " + _fmt(args.pop("cards", []))
    if k == "association_task":
        task = args.pop("task", "")
        return "Association task: " + task + "".join(f", {k2} {_fmt(v)}" for k2, v in args.items())
    text = k.replace("_", " ").capitalize()
    return text + (": " + ", ".join(f"{k2} {_fmt(v)}" for k2, v in args.items()) if args else "")


def _canon(a: Action) -> str:
    return json.dumps({"player": a.player, "kind": a.kind, "args": a.args}, sort_keys=True, default=list)


def is_legal(state: GameState, action: Action) -> bool:
    """A move the page may send: one of `legal_actions`, or several stored cards taken back at once (map 11, `unstore` with `cards`: one move, owner 2026-12-10),
    legal when every card alone is (the same copies as the storage holds)."""
    legal = {_canon(a) for a in legal_actions(state)}
    if _canon(action) in legal:
        return True
    keys = action.args.get("cards")
    if action.kind != "unstore" or set(action.args) != {"cards"} or not isinstance(keys, list) or not keys or not 0 <= action.player < len(state.players):
        return False
    rest = list(state.players[action.player].stored)
    for k in keys:
        if not isinstance(k, str) or k not in rest or _canon(Action(action.player, "unstore", {"card": k})) not in legal:
            return False
        rest.remove(k)
    return True


def encode_actions(state: GameState) -> list[dict]:
    from ark_nova.engine.game import animals_stopped, venom_stopped
    out = []
    for a in legal_actions(state):
        out.append({"player": a.player, "kind": a.kind, "args": json.loads(json.dumps(a.args, default=list)), "text": describe_action(a, state)})
    for a in animals_stopped(state):                                        # (refused: the Animals action could not play an animal; the page keeps their buttons and shows "Action stopped")
        out.append({"player": a.player, "kind": a.kind, "args": json.loads(json.dumps(a.args, default=list)), "text": describe_action(a, state), "blocked": True})
    for a in venom_stopped(state):                                          # (refused: the 2 money for Venom could not be paid after it; "Action stopped" with words of its own)
        out.append({"player": a.player, "kind": a.kind, "args": json.loads(json.dumps(a.args, default=list)), "text": describe_action(a, state), "blocked": "venom"})
    return out


def step_payload(state: GameState, label: str, irreversible: str = "") -> dict:
    """A step of the fork, as the viewer shows it, with the engine state it came from (for the next move) and the legal actions. The last step of a game
    that is over also carries the results table: `post_stats` (the rows of the replay's table, from the engine's statistics) and `map_stats` (the map rows)."""
    view = state_view(state)
    view["main_deck_known"] = len(view["main_deck"])                       # in a fork the order of the pile is fixed by the seed
    out = {"move_id": None, "label": label, "state": view, "engine": {"source": "engine", "status": "ok", "detail": ""}, "options": step_options(state),
           "actor": None, "label_pov": None, "fork": True, "actions": encode_actions(state), "engine_state": state.to_dict(),
           "irreversible": bool(irreversible), "irreversible_reason": irreversible}
    if state.phase is Phase.OVER:
        out.update(end_stats(state))
    return out


def ignore_token_info(before: GameState, action: Action, after: GameState) -> dict | None:
    """The animal move that spends the Ignore 3 token: {card, ignored} (how many unmet conditions it ignores), else None. The page asks before such a move (fork.js `confirmIgnoreToken`)."""
    if action.kind != "play_animal" or not before.prompt or before.prompt.kind not in ("animals_play", "effects"):
        return None
    from ark_nova.engine import animals_action as aa
    key = "bonus-ignore-conditions"
    if sum(t.type == key for t in after.players[action.player].tokens) >= sum(t.type == key for t in before.players[action.player].tokens):
        return None
    p = before.players[action.player]
    if before.prompt.kind == "effects":                                    # map T2: the animal of a placement bonus (engine/bonus_animal.py)
        e, level = before.prompt.args["pending"][action.args["index"]], max((c.level for c in p.action_cards if c.type == "animals"), default=1)
        return {"card": action.args["card"], "ignored": aa.token_need(before, action.player, action.args["card"], level, e)}
    return {"card": action.args["card"], "ignored": aa.token_need(before, action.player, action.args["card"], aa.live_level(p, before.prompt.args))}


PROJECT_SHORT = {"SPECIES DIVERSITY": "Species", "HABITAT DIVERSITY": "Habitat"}          # (the two projects that count different icons are named by their first word)
PROJECT_ICON = {"bird": "Bird", "primate": "Primate", "reptile": "Reptile", "predator": "Predator", "herbivore": "Herbivore", "seaAnimal": "Sea Animal",
                "africa": "Africa", "americas": "Americas", "australia": "Australia", "asia": "Asia", "europe": "Europe"}


def icon_token_info(before: GameState, action: Action, after: GameState) -> dict | None:
    """The slot choice that spends the bonus icon token: {name, icon}: the project at the level it is supported at ("Birds 4": the icons that slot asks for) and the icon the token counts as
    ("Bird", "" for Species / Habitat, which count different icons). The page asks before such a move (fork.js `confirmIconToken`)."""
    if action.kind != "choose_slot" or not action.args.get("icon") or not before.prompt:
        return None
    from ark_nova.engine import association
    pr = (before.prompt.args or {}).get("project")
    if not pr:
        return None
    card = association.project(pr["key"], before.config.marine_worlds)
    name = str(card["name"]).upper()
    short = PROJECT_SHORT.get(name, str(card["name"]).title())
    return {"name": f"{short} {card['slots'][int(action.args['slot'])]['indicator']}", "icon": PROJECT_ICON.get(card.get("tag"), "")}


def end_stats(state: GameState) -> dict:
    """The results table of a game the engine played to its end: {post_stats, map_stats} (None where the statistics are older than the counters)."""
    from ark_nova.engine import gamestats
    from ark_nova.replay import from_record, mapstats
    stats = gamestats.final(state)
    res = state.result
    record = {"stats": stats, "result": {"scores": list(res.scores) if res else None, "winner": res.winner if res else None, "conceded": res.conceded if res else None, "stopped": False},
              "end": {"end_triggered_by": state.end_triggered_by}}
    return {"post_stats": from_record.post_stats(record), "map_stats": mapstats.from_engine(stats, [str(p.map_id) for p in state.players])}


def play(state_dict: dict, action_dict: dict, names: list[str]) -> dict:
    """Apply one action to the state (both given as JSON); raises IllegalAction / NotImplementedError / ValueError."""
    state = GameState.from_dict(state_dict)
    action = Action(int(action_dict["player"]), str(action_dict["kind"]), dict(action_dict.get("args") or {}))
    if not is_legal(state, action):
        raise IllegalAction("that action is not legal in this position")
    who = names[action.player] if 0 <= action.player < len(names) else f"seat {action.player}"
    with recorder.recording() as rec:                                     # (a board per log line: `add_sub_steps`)
        new = apply(state, action)
    step = step_payload(new, bga_label(state, action, new, names, who), is_irreversible(state, action, new))
    add_sub_steps(step, state, rec.marks)
    info = ignore_token_info(state, action, new)
    if info:
        step["ignore_token"] = info
    info = icon_token_info(state, action, new)
    if info:
        step["icon_token"] = info
    return step


# The lines of one move, each with a board of its own, like the replay's steps (owner, 2026-12-02). The engine's recorder (engine/recorder.py) keeps a board after each change
# the log names (the break token, a gain, the action card back to slot 1, the display refill); the lines are matched to those boards in order: a line of one of these kinds takes
# the next board of its kind, any other line keeps the board before it (the first line: the position before the move). The last line is the step itself (the final board, the
# next decision). A move with one line, or one whose lines cannot be matched, has no sub-steps: the page shows it as one step, as before.
_LINE_TAGS = (("search", re.compile(r"\bdraws\b.*(?:with the <SEARCH-|\((?:Map 8|Promotion Team) effect\)|\((?:1st|2nd|last) worker bonus\))|\bdraws \d+ <\w+> card\b")),          # (a targeted draw: its own board, engine `recorder.mark(..., "search")`)
              ("break", re.compile(r"\badvances (?:the )?break\b")), ("card_back", re.compile(r"\bplaces action card\b|\(finishing action\)")),
              ("refill", re.compile(r"\bdisplay is replenished\b")), ("build", re.compile(r"\bpays \d+ for building\b|\badds .+ for free\b")),
              ("xspend", re.compile(r"\bpays \d+ xtoken\b")), ("assoc", re.compile(r"\btakes a new (?:partner zoo|university)\b|\btakes <UNI")),
              ("sponsor", re.compile(r"\bpays \d+ to buy\b|^(?!.*\band (?:places it|adds it to the herd)\b).*\b(?:plays|buys)\b")), ("upgrade", re.compile(r"\bupgrades\b")),
              ("animal", re.compile(r"\b(?:plays|buys) .* and (?:places it|adds it to the herd)\b")), ("worker", re.compile(r"\bgets a worker\b|\bgains a new Association worker\b")),
              ("marker", re.compile(r"\bremoved a marker\b")), ("wave_out", re.compile(r"\bis removed from the display by the wave\b")),
              ("break_tokens", re.compile(r"^All tokens are removed from player cards$")), ("break_assoc", re.compile(r"^Replenishing partner zoos and universities$")),
              ("break_out", re.compile(r"^Removing first two cards from the display\b")), ("break_end", re.compile(r"^End of the break$")),
              ("break_discard", re.compile(r"\bdiscards\b.*\bduring break$")),          # (the break's own boards, engine/breaks.py)
              ("discard", re.compile(r"\bdiscards (?!.*\b(?:during break|for the \w+ ability)\b)")), ("adapt", re.compile(r"\bdraws .* for the Adapt ability\b")), ("take", re.compile(r"\bsnaps .* from the display\b|\btakes .* (?:in reputation range from the display|from reputation range)\b|\bdraws .* from the deck$")),
              ("gain", re.compile(r"\bgains\b|\bdonates\b|\bspends? \d+ money to gain\b")))          # (a donation's board: the conservation point it gains, association.py `make_donation`)


def line_boards(lines: list, marks: list) -> list:
    """For each line of a move (in the record's words, `bgalog`'s "full"), the index in `marks` (engine/recorder.py) of the board it shows, None for the board before
    the move. A line takes the next mark of its kind (`_LINE_TAGS`) after the one of the line before; a line without one shows the same board as the line before it.
    Shared by the fork / sandbox (`sub_steps`) and live play (live/service.py, which gives every viewer the boards of the lines that viewer reads)."""
    out, cur = [], -1
    for line in lines:
        tag = next((t for t, rx in _LINE_TAGS if rx.search(line)), None)
        k = next((k for k in range(cur + 1, len(marks)) if marks[k][0] == tag), None) if tag else None
        if k is not None:
            cur = k
        out.append(cur if cur >= 0 else None)
    return out


def sub_steps(old: GameState, marks: list, label: str) -> list:
    """[{label, state}] for every line of `label` but the last: the line and the board it shows (a view like `step_payload`'s)."""
    lines = [x for x in str(label or "").split("\n") if x.strip()]
    if len(lines) < 2:
        return []
    out = []
    for line, k in zip(lines[:-1], line_boards(lines[:-1], marks)):
        board = old if k is None else marks[k][1]
        view = state_view(board)
        view["main_deck_known"] = len(view["main_deck"])
        out.append({"label": line, "state": view})
    return out


def add_sub_steps(step: dict, old: GameState, marks: list) -> None:
    """Adds `sub_steps` (the lines before the last, with their boards) and `sub_label` (the last line, the text of the step itself) to a step of `step_payload`.
    `label` stays the whole text: a page that does not know sub-steps shows the move as one step, as before."""
    from ark_nova.live.bgalog import END_OF_GAME
    lines = str(step.get("label") or "").split("\n")
    end = lines.index(END_OF_GAME) if END_OF_GAME in lines else None          # (the move that ends the game: its lines get boards up to "End of game"; the final scoring after it stays the text
    try:                                                                     #  of the last step, whose position is the finished game; the final scoring show plays it, web/js/endshow.js `engineBlock`)
        subs = [] if end == 0 else sub_steps(old, marks, "\n".join(lines[:end + 1]) if end else step.get("label"))          # (nothing before "End of game": one step)
    except Exception:                                                        # noqa: BLE001 (the boards are for the eye only: a move must never fail because of them)
        subs = []
    if subs:
        step["sub_steps"] = subs
        step["sub_label"] = "\n".join(x for x in lines[end:] if x.strip()) if end else [x for x in lines if x.strip()][-1]


def bga_label(old: GameState, action: Action, new: GameState, names: list[str], who: str) -> str:
    """The log of a move in BGA's words (as the replay of a logged table, a live game and the sandbox word it); the sentence of `narrate` if the wording fails."""
    from ark_nova.live import bgalog
    try:
        return bgalog.texts(old, action, new, list(names) if len(names) >= 2 else [who, who])["full"]
    except Exception:                                                        # noqa: BLE001 (a log line must never stop the fork)
        return narrate(old, action, new, who)


is_irreversible = turns.irreversible                                       # (the rule of what cannot be taken back lives in the engine: engine/turns.py)


GAINS = (("money", "money"), ("appeal", "appeal"), ("reputation", "reputation"), ("conservation", "conservation"), ("x_tokens", "X token"))


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _article(word: str) -> str:
    return ("an " if word[:1] in "aeiou" else "a ") + word


def narrate(before: GameState, action: Action, after: GameState, who: str) -> str:
    """The log line of a move of a fork, in words: what was done and what it cost / gave (read off the states before and after)."""
    if action.kind == "concede":
        return f"{who} conceded the game"
    if action.kind == "use_token":                                         # (no line: see bgalog `_build`)
        return ""
    p0, p1 = before.players[action.player], after.players[action.player]
    args = action.args
    delta = {k: getattr(p1, k) - getattr(p0, k) for k, _ in GAINS}
    spent, earned = -delta["money"], delta["money"]
    skip = set()                                                           # the fields the sentence already says
    k = action.kind
    if k == "choose_action_card":
        slot = next((i for i, c in enumerate(p0.action_cards) if c.type == args.get("type")), 0)
        x = args.get("spend", 0)
        text = f"chose the {args.get('type', '?').capitalize()} card (strength {slot + 1 + x}" + (f", spending {_plural(x, 'X token')}" if x else "") + ")"
        skip = {"x_tokens"}
    elif k == "skip_action" and args.get("hypnosis"):
        text = f"put the opponent's {args.get('type', '?').capitalize()} card back on slot 1 (Hypnosis) and gained an X token"
        skip = {"x_tokens"}
    elif k == "skip_action":
        text = f"put the {args.get('type', '?').capitalize()} card back on slot 1 and gained an X token"
        skip = {"x_tokens"}
    elif k == "place_building":
        t = args.get("type", "?")
        what = f"an additional {t}" if args.get("extra") else _article(f"{t} enclosure" if t.startswith("size-") else t.replace("-", " "))
        prompt = before.prompt.args if before.prompt is not None else {}
        over = prompt.get("variant") == 4 and spent > build_cost(t)
        text = (f"used the build4 effect to build over rock/water: built {what}" if over else f"built {what}") + (f" for {spent} money" if spent > 0 else "")
        skip = {"money"}
    elif k == "play_animal":
        text = f"played {_name(args.get('card', '?'))}" + (" from the display" if args.get("from_display") else "") + (f" for {spent} money" if spent > 0 else "")
        skip = {"money"}
    elif k == "play_sponsor":
        text = f"played {_name(args.get('card', '?'))}" + (" from the display" if args.get("from_display") else "") + (f" for {spent} money" if spent > 0 else "")
        skip = {"money"}
    elif k == "sponsor_break":
        text = f"advanced the break by {after.break_position - before.break_position} and gained {max(earned, 0)} money"
        skip = {"money"}
    elif k == "take_cards":
        mode = args.get("mode")
        if mode == "deck":
            text = f"drew {_plural(args.get('count', 1), 'card')} from the deck"
        else:
            text = ("snapped " if mode == "snap" else "took ") + _name(args.get("card", "?")) + (" from the display" if mode == "snap" else " from reputation range")
    elif k == "undo_initial":
        text = "takes back the choice of the starting hand"
    elif k == "initial_discard":                                           # (the opening discard: the same short line as in the replay and the live games)
        text = f"discards {_plural(len(args.get('cards', [])), 'card')}"
    elif k == "discard_cards":
        text = f"discarded {_plural(len(args.get('cards', [])), 'card')}" + (f" ({args['mode']})" if args.get("mode") else "")
    elif k == "choose_effect" and "cards" in args and describe_action(action, before).startswith("Sun"):
        text = f"sunbathed {_plural(len(args['cards']), 'card')} for {earned} money"
        skip = {"money"}
    elif k == "choose_effect" and isinstance(args.get("card"), str) and _effect_kind(before, args) == "marketing":
        text = f"marketed sponsor {_name(args['card'])} for {max(spent, 0)} money"
        skip = {"money"}
    elif k == "choose_effect" and _effect_kind(before, args) == "search_category":
        pending = before.prompt.args.get("pending") or []
        cat = str(pending[args["index"]].get("category", ""))
        got = list((Counter(p1.hand) - Counter(p0.hand)).elements())              # (a search is public: the card is named)
        icon = "<SEARCH-" + ("SEAANIMAL" if cat == "marine" else cat.upper()) + ">"
        text = f"drew {_name(got[0]) if got else 'no card'} with the {icon} effect"
    elif k == "choose_effect" and _effect_kind(before, args) == "search_sponsor":          # (maps 8 / 8a: the sponsor found in the deck is public too)
        got = list((Counter(p1.hand) - Counter(p0.hand)).elements())
        text = f"drew {_name(got[0]) if got else 'no card'} from the deck ({'Promotion Team' if (before.prompt.args.get('pending') or [])[args['index']].get('person') else 'Map 8'} effect)"
    elif k == "choose_effect" and args.get("hire"):
        text = "gained a worker"
    elif k == "choose_effect" and isinstance(args.get("upgrade"), str):
        text = f"upgraded the {args['upgrade'].capitalize()} action card"
    elif k == "confirm_turn":
        return ""                                                            # (no line of its own, as in bgalog)
    elif k == "undo_last":
        text = "took back the last step"
    elif k == "restart_turn":
        text = "restarted the turn"
    elif k == "skip_effect":
        d = describe_action(action, before)
        text = "took 1 appeal instead of the 16 reputation bonus" if d.startswith("Take 1 appeal instead") else "passed on " + d.removeprefix("Skip: ")
    elif k == "association_task":
        text = "performed the association task: " + str(args.get("task", "?"))
    elif k == "finish_build":
        text = "stopped building"
    elif k in ("finish_sponsors", "finish_animals", "finish_association"):
        text = "stopped " + {"finish_sponsors": "playing sponsors", "finish_animals": "playing animals", "finish_association": "performing association tasks"}[k]
    else:
        text = describe_action(action, before)
        text = text[:1].lower() + text[1:]
        if k == "choose_effect" and text.startswith("income"):
            text = "collected the " + text.replace("income ", "income of the ", 1).replace("income of the appeal", "income from appeal")
        elif k == "choose_effect" and text.startswith("break discard"):
            text = "discarded down to the hand limit"
    moved = after.break_position - before.break_position
    if moved and k != "sponsor_break":
        text += f", advancing the break by {moved}"
    gains = [f"{d:+d} {name}" for key, name in GAINS if key not in skip and (d := delta[key])]
    return f"{who} {text}" + (f" ({', '.join(gains)})" if gains else "")


def _effect_kind(state: GameState, args: dict) -> str:
    pending = (state.prompt.args.get("pending") if state.prompt is not None else None) or []
    i = args.get("index", -1)
    return str(pending[i].get("kind", "")) if isinstance(i, int) and 0 <= i < len(pending) else ""


def build_cost(t: str) -> int:
    from ark_nova.engine.build_action import cost
    return cost(t) if t in SIZES else 0
