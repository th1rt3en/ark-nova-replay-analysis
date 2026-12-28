"""The game log of a live game, worded like BGA's own log, one text per viewer (what each of them may read).

`texts(old, act, new, names)` -> `{"0": ..., "1": ..., "spectator": ..., "full": ...}`: the lines of one step joined by newlines. "full" is for the record (the replay of a
finished game): everything, in the third person. A seat reads "You draw A, B from the deck" where BGA's private channel does; the opponent and spectators read what BGA's public
channel says ("X draws 2 card(s) from the deck"). Which information is secret follows the visibility sheet (`data_manual/planning/visibility.json`, decisions of the project):
cards drawn from the draw pile, discarded from the hand, dug from the hand, revealed by Hunter / Scuba Dive / Perception, stored or pouched are known by their owner only
(the opponent reads a count); cards played, taken from the display, found by a search, pilfered or kept after a Hunter / Scuba Dive reveal are public.

The wording of the sentences is that of the BGA templates (docs/log_events.md): "X chooses action card Animals with strength 3", "X plays Giant Panda for 27 and places it
in a size-3 enclosure", "The display is replenished with ...". A move whose kind has no sentence here keeps the engine's own sentence (`fork.narrate`), with the cards of a hidden
choice left out for the viewers who may not see them (`stepdata.labels_for`).
"""
import re
from collections import Counter

from ark_nova import data
from ark_nova.engine import card_programs
from ark_nova.engine.actions import Action
from ark_nova.engine.state import GameState, Phase
from ark_nova.replay import fork

ROLES = ("0", "1", "spectator")
ACTION_NAMES = {"animals": "Animals", "association": "Association", "build": "Build", "cards": "Cards", "sponsors": "Sponsors"}
LEVEL = {1: "I", 2: "II"}
# the sponsors' own buildings by the engine's name of the piece ("victory": Mascot Statue); kiosks, pavilions and enclosures are no card's own
OWN_BUILDING = {t: key for key, (t, _) in card_programs.UNIQUE_BUILD.items() if t not in ("kiosk", "pavilion") and not t.startswith("size-")}


def card(key: str) -> str:
    """The name of a card as BGA writes it ("Giant Panda")."""
    c = data.cards_by_key().get(key)
    name = (c or {}).get("name", key) if isinstance(c, dict) else key
    return re.sub(r"(^|[\s-])(\w)", lambda m: m.group(1) + m.group(2).upper(), str(name).lower())


def variant_name(v) -> str:
    """The name of an action card variant, "sponsors2" -> "Money Sponsors" (the replay's words, replay/view.py `_action_card_names`; owner 2026-12-13: the log read "sponsors2")."""
    v = str(v or "?")
    names = {f"{c['category']}{c['variant']}": str(c["name"]).replace("Pavillion", "Pavilion") for c in data._load("action_cards")}
    return names.get(v.lower()) or (f"{v[:-1].capitalize()} {v[-1]}" if v[-1:].isdigit() else v)


def names_of(keys) -> str:
    return ", ".join(card(k) for k in keys)


def n_cards(n: int) -> str:
    return f"{n} card(s)"


def enclosure(t: str) -> str:
    t = t.replace("-", " ") if not t.startswith("size-") else t
    return ("an " if t[:1] in "aeiou" else "a ") + (f"{t} enclosure" if t.startswith("size-") else t)


class Lines:
    """The lines of a step; each is `(public, actor, full)`: what the opponent and spectators read, what the acting seat reads, what the record keeps."""

    def __init__(self, seat: int, who: str):
        self.seat, self.who, self.items, self.quiet = seat, who, [], False

    def add(self, text: str, public: str | None = None, actor: str | None = None, other: str | None = None) -> None:
        """`text`: the sentence everybody may read; `public`/`actor`: another wording for the opponent / for the acting player (None = the same);
        `other`: a wording for the other player of the game only (not for the spectators), who may know more than they do."""
        self.items.append((text if public is None else public, text if actor is None else actor, text, other))

    def secret(self, full: str, public: str, actor: str | None = None, other: str | None = None) -> None:
        self.items.append((public, full if actor is None else actor, full, other))

    def fallback(self, old, act, new) -> None:
        """The engine's own sentence, with the cards of a hidden choice left out for the viewers who may not read them."""
        from ark_nova.live import stepdata
        full = fork.narrate(old, act, new, self.who)
        by_role = stepdata.labels_for(act, full, self.who)
        public = by_role[str(1 - self.seat)]
        if act.kind == "choose_effect" and public == f"{self.who} resolved an effect":          # (a hidden choice of an effect: say which effect, not the cards)
            e = _effect(old, act)
            from ark_nova.replay.options import effect_name
            nm = effect_name(e) or str(e.get("kind", "")).replace("_", " ")
            public = f"{self.who} resolved the {nm} effect" if nm else public
        self.items.append((public, by_role[str(self.seat)], full, None))

    def render(self) -> dict:
        def join(i: int, only_actor: bool = False):
            return "\n".join(x[i] for x in self.items if x[i])
        theirs = "\n".join((x[3] if x[3] is not None else x[0]) for x in self.items if (x[3] if x[3] is not None else x[0]))
        out = {"full": join(2), str(self.seat): join(1), str(1 - self.seat): theirs, "spectator": join(0)}
        return out


def _gain_words(delta: dict) -> list:
    words = []
    for key, word in (("money", "money"), ("reputation", "reputation"), ("appeal", "appeal"), ("conservation", "conservation"), ("x_tokens", "xtoken")):
        if delta.get(key, 0) > 0:
            words.append(f"{delta[key]} {word}")
    return words


SPONSOR_TRADES = {"trade_money": "1 xtoken for 5 money", "trade_x": "5 money for 1 xtoken", "rep_x": "1 xtoken for 1 reputation", "rep_money": "5 money for 1 reputation"}


def _one_bonus(e: dict) -> tuple:
    """(type, amount) of the bonus behind a placement / project bonus effect: {"type": "xtoken", "value": 1} or {"Determination": 1}."""
    b = e.get("bonus") or {}
    t, n = (b.get("type"), b.get("value")) if "type" in b else next(iter(b.items()), ("", 0))
    return str(t or ""), n if isinstance(n, int) else 1


def _no_gain(old, act, new, L, who: str, res: str, n: int, sfx: str) -> None:
    """A gain that gave nothing: an amount of 0 has no line, a full counter is named."""
    pending = (new.prompt.args.get("pending") if new.prompt is not None else None) or []
    if n <= 0 or (res == "reputation" and any(e.get("source") == "reputation track" for e in pending)):          # (beyond 15 reputation: the appeal it gives has a line of its own)
        L.quiet = True
    elif res in ("xtoken", "x_tokens", "reputation"):
        limit = f"exceed {new.players[act.player].reputation} reputation" if res == "reputation" else "have more than 5 x-tokens"          # (BGA's words)
        L.add(f"{who} cannot {limit}{sfx}")
    else:
        L.fallback(old, act, new)


def _worker_line(L, who: str, source: str) -> None:
    """A new worker, always in the same words with where it came from (owner 2026-12-09): "X gains a new Association worker (reputation bonus)"; the sources: reputation
    bonus, conservation bonus, Full-throated, project bonus, placement bonus, 3rd partner zoo, Hire Association."""
    L.add(f"{who} gains a new Association worker ({source})", None, f"You gain a new Association worker ({source})")


def _deal_lines(old: GameState, new: GameState, L, names: list) -> None:
    """The starting hands, in the words of the replay (owner 2026-12-13; replay/view.py `_split_keep_and_draw`, web/js/frames.js `barLabel`): one line for both players,
    "A and B draw 8 cards and 2 endgame cards" (with different counts "A draws ..., B draws ..."), the cards as counts for everybody. Map 14's person sponsor, searched out of
    the deck and public, is a line of its own per player, as BGA's "X draws Spokesperson with <SPONSOR-PERSON> (Map 14 effect)". The deal is the step after which every hand
    holds cards while none did before (the last draft keep, the map choice, ... whatever move the engine deals after). An Ark960 game that began
    before 24 December 2026 was dealt its cards before the study time: the end of its draft is the deal for the players."""
    from ark_nova.engine import ark960
    if len(old.players) != 2 or not all(p.hand for p in new.players) or ark960.pre_draft(new):
        return
    if any(p.hand or p.endgame_hand for p in old.players) and not ark960.pre_draft(old):
        return
    nm = lambda i: names[i] if 0 <= i < len(names) else f"Player {i + 1}"
    counts, persons = [], []
    for seat, p in enumerate(new.players):
        extra = p.hand[-1] if p.map_id == "14" and len(p.hand) > 8 else None          # (engine/game.py `deal_cards`: the person sponsor goes last into the hand)
        counts.append((len(p.hand) - (1 if extra else 0), len(p.endgame_hand)))
        if extra:
            persons.append((seat, extra))
    words = lambda n, m: f"{n} card{'' if n == 1 else 's'}" + (f" and {m} endgame card{'' if m == 1 else 's'}" if m else "")
    if counts[0] == counts[1]:
        L.add(f"{nm(0)} and {nm(1)} draw {words(*counts[0])}")
    else:
        L.add(f"{nm(0)} draws {words(*counts[0])}, {nm(1)} draws {words(*counts[1])}")
    for seat, key in persons:
        L.add(f"{nm(seat)} draws {card(key)} with <SPONSOR-PERSON> (Map 14 effect)")


def _map14_worker_draw(old: GameState, new: GameState, seat: int, L, who: str) -> None:
    """Map 14: a hired worker brings the first person sponsor of the deck (engine/bonuses.py `hire_worker`): a line of its own in BGA's words, right after the worker's line
    ("X draws Y from the deck (1st worker bonus)"; public, a search). The page plays the targeted draw for it (card-motion-plan.js TARGETED)."""
    p0, p1 = old.players[seat], new.players[seat]
    if p1.map_id != "14" or not _hired(old, new, seat):
        return
    from ark_nova.engine import bonuses
    n = len(bonuses.worker_tokens(p1, "reserve")) + len(bonuses.worker_tokens(p1, "association_"))
    nth = {2: "1st", 3: "2nd", 4: "last"}.get(n)
    got = [k for k in _hand_change(old, new, seat)[0] if str(data.cards_by_key().get(k, {}).get("type", "")).lower() == "sponsor" or k.startswith("S")]
    if not nth or not got:
        return
    L.add(f"{who} draws {card(got[-1])} from the deck ({nth} worker bonus)")
    at = next((i for i, item in enumerate(L.items) if "Association worker" in (item[2] or "")), None)
    if at is not None:
        L.items.insert(at + 1, L.items.pop())                                # (right after the worker's line: the order the engine draws in)


def _hired(old: GameState, new: GameState, seat: int) -> bool:
    """A worker was hired in this step (one fewer in the supply)."""
    from ark_nova.engine import bonuses
    return len(bonuses.worker_tokens(new.players[seat], "supply_")) < len(bonuses.worker_tokens(old.players[seat], "supply_"))


BONUS_NAMES = {"Worker": "worker", "Fac": "university", "Partner-Zoo": "partner zoo", "size-2": "free size-2 enclosure", "special-enclosure": "free special enclosure",
               "take-in-range-or-deck": "take a card", "upgrade-card": "action card upgrade", "bonus-sponsor": "Marketing", "bonus-scoring-cards": "scoring cards",
               "sponsor-person-card": "person sponsor", "animal-magnet": "animal magnet", "cut-down": "cut down", "continent": "continent", "border-capacity": "border capacity"}


def _bonus_words(b: dict) -> str:
    """A notepad bonus in words: "2 reputation", "worker", "Clever 2"."""
    t, v = str(b.get("type", "")), b.get("value")
    if t in ("money", "reputation", "conservation", "xtoken", "appeal"):
        return f"{v} {'X token' if t == 'xtoken' else t}"
    if t in BONUS_NAMES:
        return BONUS_NAMES[t]
    return f"{t} {v}" if v and v != 1 else t


def _placement_gains(old: GameState, seat: int, a: dict) -> dict:
    """The money / X tokens / reputation that the placement bonuses under a new building pay at once ({} with several bonuses: each is an effect of its own, or none)."""
    from ark_nova.engine import build_action
    from ark_nova.engine.board import board_of
    p = old.players[seat]
    if "S280" in p.sponsors or "x" not in a:
        return {}
    try:
        cells = build_action.footprint(a["type"], a["x"], a["y"], a.get("rotation", 0))
        gains = build_action.placement_bonuses(board_of(p), cells)
    except Exception:                                                     # (a custom map or a piece that is not known here: no line rather than a wrong one)
        return {}
    pending = (old.prompt.args.get("pending") if old.prompt is not None else None) or []
    mult = 2 if any(e.get("kind") == "build" and e.get("double") and a["type"] in e.get("types", [e.get("type")]) for e in pending) else 1
    gains = gains * mult
    if "S221" in p.sponsors and any(c in board_of(p).border and any(board_of(p).bonuses.get(c, [])) for c in cells):
        return {}                                                         # (Archaeologist: with its extra bonus the building's own one is an effect of its own too, paid when chosen: engine/game.py `_put_building`)
    if len(gains) != 1:
        return {}
    b = gains[0]
    key = {"money": "money", "xtoken": "x_tokens", "reputation": "reputation"}.get((b or {}).get("type"))
    return {key: int(b.get("value") or 1)} if key else {}


def _delta(old: GameState, new: GameState, seat: int) -> dict:
    p0, p1 = old.players[seat], new.players[seat]
    return {k: getattr(p1, k) - getattr(p0, k) for k in ("money", "appeal", "reputation", "conservation", "x_tokens")}


def _source(old: GameState, act: Action) -> str:
    """The `(source)` of a gain: the card behind the effect or the kind of effect."""
    pending = (old.prompt.args.get("pending") if old.prompt is not None else None) or []
    i = act.args.get("index", -1)
    e = pending[i] if isinstance(i, int) and 0 <= i < len(pending) else {}
    src = e.get("source")
    if isinstance(src, str) and re.match(r"^[ASPF]\d{3}$", src):
        return card(src)
    if src == "map":
        return "placement bonus"
    if isinstance(src, str) and re.fullmatch(r"map(\d+|T2)", src):               # ("map1" -> "Map 1 effect", as BGA words map 8 and map 11)
        return f"Map {src[3:]} effect"
    return str(src or "").replace("_", " ")


REP_BONUS = " (reputation bonus)"          # the source of every reward of the reputation track (5 upgrade, 8 worker, 10 / 13 card, 11 / 14 conservation, 12 / 15 X token, beyond 15 appeal, 16 bonus), owner 2026-12-13


def _from_rep_track(old: GameState, kind: str) -> bool:
    """The effect that is being resolved is a reward of the reputation track (a take has no index in its move: the first pending take of that source)."""
    pending = (old.prompt.args.get("pending") if old.prompt is not None else None) or []
    return any(e.get("kind") == kind and e.get("source") in ("reputation track", "maxing out reputation") for e in pending)


def _effect(old: GameState, act: Action) -> dict:
    pending = (old.prompt.args.get("pending") if old.prompt is not None else None) or []
    i = act.args.get("index", -1)
    return pending[i] if isinstance(i, int) and 0 <= i < len(pending) else {}


def _hand_change(old: GameState, new: GameState, seat: int) -> tuple:
    h0, h1 = Counter(old.players[seat].hand), Counter(new.players[seat].hand)
    return list((h1 - h0).elements()), list((h0 - h1).elements())


def _display_refill(old: GameState, new: GameState, L: Lines, start=None) -> None:
    """The display is replenished; every Wave card among the new ones removes the leftmost card and the display is replenished again: one line for each of those
    steps (replayed from the old deck, which the engine draws from in order). `start`: the cards left in the display when the replenishing begins."""
    if getattr(getattr(new, "config", None), "manual_display", False):                                    # (the sandbox: the player fills the display)
        return
    from ark_nova.engine.game import DISPLAY_SIZE, is_wave
    cards = [c for c in old.display if c] if start is None else list(start)
    deck, used, lines = old.main_deck, 0, []
    while True:
        missing = DISPLAY_SIZE - len(cards)
        if missing <= 0 or used + missing > len(deck):
            break
        fresh = deck[used:used + missing]
        used += missing
        cards += fresh
        lines.append(f"The display is replenished with {names_of(fresh)}")
        waves = [c for c in fresh if c in data.cards_by_key() and is_wave(c)]          # (a `?` of the page's copy of the deck is no card: live/local.py; the replay then does not match the display and the plain line follows)
        if not waves:
            break
        lines += [f"{card(c)} has a Wave icon and triggers another wave" for c in waves]
        lines += [f"{card(c)} is removed from the display by the wave" for c in cards[:len(waves)]]
        cards = cards[len(waves):]
    if lines and cards == [c for c in new.display if c]:
        for line in lines:
            L.add(line)
        return
    c0, c1 = Counter(c for c in old.display if c), Counter(c for c in new.display if c)       # (the deck was reshuffled or extended: the plain line)
    added = list((c1 - c0).elements())
    removed = list((c0 - c1).elements())
    if added and (removed or any(c is None for c in old.display)):
        L.add(f"The display is replenished with {names_of(added)}")


def _enclosure_at(old: GameState, new: GameState, seat: int, x, y) -> str:
    for src in (old, new):
        for b in src.players[seat].buildings:
            if (b.x, b.y) == (x, y):
                return enclosure(b.type)
    return "an enclosure"


def _in_break(st: GameState) -> bool:
    """The break has begun: its phase, or the engine's break action (the break runs as the current action "break" while the phase stays the turn's)."""
    return st.phase is Phase.BREAK or (st.current_action or {}).get("type") == "break"


def _cleanup_pending(st: GameState) -> bool:
    """The break has begun but its clean-up (tokens, association board, display) has not run yet: the hand-limit discards are open (engine/breaks.py `start`, resume step "board")."""
    pr = st.prompt
    resume = ((pr.args or {}).get("resume") or {}) if pr is not None and pr.kind == "effects" else {}
    return resume.get("kind") == "break" and resume.get("step") == "board"


def _break_lines(old: GameState, new: GameState, L: Lines) -> None:
    """What BGA announces around a break, in BGA's order: "Starting a new break" when it begins; the clean-up (tokens, partner zoos and universities, the first two
    cards of the display and the refill) when the engine runs it, i.e. after the hand-limit discards and before the incomes (engine/breaks.py `run`, step "board");
    "End of the break" when the round counter moves on. (Before 2026-12-09 the clean-up lines came at the end of the break, after the incomes: owner.)"""
    if not _in_break(old) and _in_break(new):
        L.add("Starting a new break")
    if (not _in_break(old) or _cleanup_pending(old)) and not _cleanup_pending(new) and (_in_break(new) or new.round > old.round):
        L.add("All tokens are removed from player cards")
        L.add("Replenishing partner zoos and universities")
        first_two = [c for c in old.display[:2] if c]
        if first_two:
            L.add(f"Removing first two cards from the display: {names_of(first_two)}")
        _display_refill(old, new, L, start=[c for c in old.display[2:] if c])
    if new.round > old.round:
        if old.display != new.display and not any("display" in (item[2] or "") for item in L.items):          # (the gaps of cards snapped as income are refilled before the end)
            _display_refill(old, new, L)
        L.add("End of the break")


def texts(old: GameState, act: Action, new: GameState, names: list) -> dict:
    """The text of the step for every viewer (`ROLES`) and the record (`full`): its lines joined, the lines a viewer may not read left out."""
    built = _build(old, act, new, names)
    return built if isinstance(built, dict) else built.render()


_AFTER_BREAK = re.compile(r"\bgains \d+ xtoken \((?:Cards|causing the break)|\(finishing action\)|\bplaces action card\b")          # lines the engine makes after the break token moved (`rows`)


def rows(old: GameState, act: Action, new: GameState, names: list) -> list | None:
    """The lines of the step one by one, each as every viewer reads it: [{"full": ..., "0": ..., "1": ..., "spectator": ...}], "" where a viewer has no line
    (the same texts as `texts`, which joins them). None when the step has no lines of its own (the engine's sentence stands in for them)."""
    built = _build(old, act, new, names)
    if isinstance(built, dict):
        return None
    seat = built.seat
    return [{"full": x[2] or "", str(seat): x[1] or "", str(1 - seat): (x[3] if x[3] is not None else x[0]) or "", "spectator": x[0] or ""} for x in built.items]


def _build(old: GameState, act: Action, new: GameState, names: list):
    """The `Lines` of the step, or (a step the sentences cannot describe) the engine's sentence for every viewer as `texts` returns it."""
    if act.kind == "use_token":                                              # a notepad token (Marketing, Extra Shift): no line of its own, the effect it opens says what happens (owner 2026-12-08; an empty text = a silent step, pov.js `silentStep`)
        return {"full": "", **{r: "" for r in ROLES}}
    seat, who = act.player, names[act.player] if 0 <= act.player < len(names) else f"Player {act.player + 1}"
    L = Lines(seat, who)
    L.names = names
    try:
        _fill(old, act, new, names, L, who)
        if _hired(old, new, act.player) and not any("Association worker" in (item[2] or "") for item in L.items):          # a worker no sentence named (a sponsor that hires one, Talented Communicator...): its source is the card / effect
            src = _source(old, act) if act.kind == "choose_effect" else card(act.args["card"]) if isinstance(act.args.get("card"), str) else None
            if src:
                _worker_line(L, who, src)
                L.items.insert(1 if len(L.items) > 1 else 0, L.items.pop())          # (right after the step's own line: before "places action card ... (finishing action)")
        _deal_lines(old, new, L, names)
        _map14_worker_draw(old, new, act.player, L, who)
        for ag in getattr(new, "auto_gains", ()):                           # a sponsor that pays at once when an icon enters a zoo (the Money sponsors): a line of its own
            v, owner = ag["gain"], ag["seat"]
            words = _gain_words({"money": v.get("money", 0), "appeal": v.get("appeal", 0), "reputation": v.get("reputation", 0), "conservation": v.get("conservation", 0), "x_tokens": v.get("xtoken", 0)})
            if not words:
                continue
            label = card(ag["source"])
            oname = names[owner] if 0 <= owner < len(names) else f"Player {owner + 1}"
            text = f"{oname} gains {' and '.join(words)} ({label})"
            if owner == seat:
                L.add(text, None, f"You gain {' and '.join(words)} ({label})")
            else:
                L.add(text, None, None, other=f"You gain {' and '.join(words)} ({label})")
            _before_finish(L)                                                  # (the sponsor pays as the icon enters the zoo: before the end of the action)
        _s2_line(old, new, act, L, who)
    except Exception:                                                       # noqa: BLE001 (a log line must never stop a game: fall back to the engine's sentence)
        from ark_nova.live import stepdata
        full = fork.narrate(old, act, new, who)
        return {**stepdata.labels_for(act, full, who), "full": full}
    if old.display != new.display and not any("display" in item[2] for item in L.items):          # the display is replenished as part of a break (an income, the end of the break): what went and what came
        n0 = len(L.items)
        _display_refill(old, new, L)                                         # the replenishing replayed from the deck: a Wave card that is revealed triggers another wave (its own lines)
        if len(L.items) == n0:                                               # (the deck was reshuffled or extended: what went and what came)
            c0, c1 = Counter(c for c in old.display if c), Counter(c for c in new.display if c)
            gone, came = list((c0 - c1).elements()), list((c1 - c0).elements())
            taken = Counter()                                                # (cards that went into a hand were taken, not discarded: Sponsors Magnet, owner 2026-12-01; the move's own line says so)
            for p0, p1 in zip(old.players, new.players):
                taken += Counter(p1.hand) - Counter(p0.hand)
            gone = list((Counter(gone) - taken).elements())
            if gone or came:
                L.add(f"The display is replenished" + (f": {names_of(gone)} discarded" if gone else "") + (f"{',' if gone else ':'} {names_of(came)} revealed" if came else ""))
    _venom_lines(old, new, L, names)
    moved = new.break_position - old.break_position
    if moved > 0 and not any("advances the break" in item[2] for item in L.items):          # any effect that moves the break token says so (an action card, a sponsor, a sponsor's effect)
        L.add(f"{who} advances the break by {moved}, now ({new.break_position}/9)")
        at = next((i for i, item in enumerate(L.items[:-1]) if _AFTER_BREAK.search(item[2] or "")), None)          # (in the engine's order: the token moves before the X token it brings and
        if at is not None:                                                                                     #  before the action card goes back, so each line's board is the one after it)
            L.items.insert(at, L.items.pop())
    _end_lines(old, new, L, names)
    if not L.items and not L.quiet:
        L.fallback(old, act, new)
    return L


END_OF_GAME = "End of game"


def _venom_lines(old: GameState, new: GameState, L: "Lines", names: list) -> None:
    """The money paid for Venom in this step (the "pay Venom" button, the end of the action or of the turn: engine/venom.py counts it in the stats), and the
    payment given back when a Venom token was removed later in the same turn. The money changes without a move of its own, so it gets its own line."""
    def paid(st, seat):
        return (st.stats[seat].get("venom_paid", 0) if len(st.stats) > seat else 0)
    for seat in range(len(new.players)):
        d = paid(new, seat) - paid(old, seat)
        if not d:
            continue
        name = names[seat] if 0 <= seat < len(names) else f"Player {seat + 1}"
        text, you = (f"{name} pays {d} money for Venom", f"You pay {d} money for Venom") if d > 0 else \
            (f"{name} gets {-d} money back for Venom (a Venom token was removed this turn)", f"You get {-d} money back for Venom (a Venom token was removed this turn)")
        if seat == L.seat:
            L.add(text, None, you)
        else:
            L.add(text, None, None, other=you)


def _nothing_changed(old: GameState, new: GameState) -> bool:
    """The step changed nothing a viewer can see (only the prompt / the pending effects): no line of its own."""
    return old.players == new.players and old.display == new.display and old.main_deck == new.main_deck and old.break_position == new.break_position


def _end_lines(old: GameState, new: GameState, L: "Lines", names: list) -> None:
    """The end of the game in BGA's words: the trigger, then at the end the gains of the final scoring and every player's score (like the replay's last step)."""
    from ark_nova.engine import tracks
    nm = lambda i: names[i] if 0 <= i < len(names) else f"Player {i + 1}"
    t = new.end_triggered_by
    if t is not None and old.end_triggered_by is None:
        if t in (new.final_turns or []):
            L.add(f"End of game triggered during a break: everyone will get a last turn to play, including {nm(t)}")
        else:
            L.add(f"End of game triggered: everyone except {nm(t)} will get a last turn to play")
    if new.phase is Phase.OVER and old.phase is not Phase.OVER and new.result is not None and new.result.conceded is None:          # (a seat number: 0 is a concession too)
        L.add(END_OF_GAME)                                                  # (BGA's line; replay/fork.py `add_sub_steps` keeps it and the scoring after it as the text of the last step)
        for seat, source, res, n in getattr(new, "final_gains", ()):
            L.add(f"{nm(seat)} gains {n} {res} ({card(source)})")
        for i, p in enumerate(new.players):
            score = tracks.score(p.appeal, p.conservation)
            L.add(f"{nm(i)} has {p.appeal}<APPEAL> and scores {score - p.appeal} for having {p.conservation}<CONSERVATION>. {nm(i)} scores {score}.")


def _s2_bonus(old: GameState, new: GameState, seat: int) -> int:
    """The extra money of a Sponsors action card of variant 2 that this step paid (engine/game.py `_gain_now`: the first money of the action), 0 when none."""
    from ark_nova.engine import sponsor_variants
    ca0, ca1 = old.current_action or {}, new.current_action or {}
    if ca1.get("seat") == seat and ca1.get("type") == "sponsors" and ca1.get("variant") == 2 and ca1.get("s2_done") and not ca0.get("s2_done"):
        return sponsor_variants.S2_BONUS.get(ca1.get("level"), 0)
    if ca0.get("seat") == seat and ca0.get("type") == "sponsors" and ca0.get("variant") == 2 and not ca0.get("s2_done") and not new.current_action:
        def gained(s):                                                     # (the action ended in this step, `current_action` is gone: money gained in the step = the first gain came with the extra)
            try:
                return int(((s.stats or [{}, {}])[seat] or {}).get("money_gained", 0))
            except (AttributeError, IndexError, TypeError, ValueError):
                return 0
        if gained(new) > gained(old):
            return sponsor_variants.S2_BONUS.get(ca0.get("level"), 0)
    return 0


def _s2_line(old: GameState, new: GameState, act: Action, L: Lines, who: str) -> None:
    n = _s2_bonus(old, new, act.player)
    if n:
        ca = new.current_action or old.current_action or {}
        L.add(f"{who} gains {n} money (Sponsors{LEVEL.get(ca.get('level'), '')})")
        _before_finish(L)


def _before_finish(L: Lines) -> None:
    """The line just added goes before "places action card ... (finishing action)" when the step has one (the gains of the action come before its end)."""
    item = L.items.pop()
    at = next((i for i, x in enumerate(L.items) if "(finishing action)" in (x[2] or "")), len(L.items))
    L.items.insert(at, item)


def _fill(old: GameState, act: Action, new: GameState, names: list, L: Lines, who: str) -> None:
    k, a = act.kind, act.args
    seat = act.player
    delta = _delta(old, new, seat)
    if len(old.stats) > seat and len(new.stats) > seat:                      # (what Venom took or gave back in this step has a line of its own, `_venom_lines`: "gains 3 money (break)", never 1)
        delta["money"] += new.stats[seat].get("venom_paid", 0) - old.stats[seat].get("venom_paid", 0)
    for ag in getattr(new, "auto_gains", ()):                               # (the gains of the sponsors that pay at once have lines of their own, `texts`: not counted here too,
        if ag["seat"] == seat:                                              #  e.g. Ornithologist's own bird icon logged twice, or an animal's price shown lower by the gain)
            for kk, vv in ag["gain"].items():
                kk = "x_tokens" if kk == "xtoken" else kk
                if kk in delta:
                    delta[kk] -= vv
    s2 = _s2_bonus(old, new, seat)                                          # (Sponsors action card variant 2: the extra money of the first gain is a line of its own, not the sponsor's: p2612200002)
    if s2:
        delta["money"] -= s2
    p0 = old.players[seat]
    other = names[1 - seat] if len(names) > 1 else "the other player"
    if k == "concede":
        L.add(f"{who} conceded the game")
        return
    if k in ("undo_last", "restart_turn", "confirm_turn"):
        if k != "confirm_turn":                                              # (confirming the turn has no line of its own: owner 2026-12-09; the lines of the break / refill it starts stay, with none the step is silent, pov.js `silentStep`)
            L.add({"undo_last": f"{who} took back the last step", "restart_turn": f"{who} restarted the turn"}[k])
        _break_lines(old, new, L)
        return
    if k == "choose_map":
        L.add(f"{who} confirms their map pick")                              # (the map itself stays hidden until both have picked)
        if old.map_select and old.map_select.get("stage") != "done" and new.map_select and new.map_select.get("stage") == "done":
            for i, p in enumerate(new.players):
                L.add(f"{names[i] if i < len(names) else 'Player ' + str(i + 1)} will play on map {p.map_id}")
        return
    if k in ("study_ready", "study_unready"):
        L.quiet = True                                                       # (saying ready / not ready is no step of the game log: the other player must not see it either, owner 2026-12-19; an empty text = a silent step, pov.js `silentStep`)
        return
    if k == "draft_pick":                                                    # the replay's words (replay/view.py `_draft_text`): the card names, what was offered, which round
        d = old.draft or {}
        offers = (d.get("offers") or [[], []])[seat] if seat in (0, 1) else []
        rnd = "first" if d.get("stage") == "pick1" else "second"
        L.secret(f"{who} picks {variant_name(a.get('variant'))}" + (f" from {', '.join(variant_name(v) for v in offers)}" if offers else "") + f" (action card draft, {rnd} pick)",
                 f"{who} chooses action cards (action card draft)")
        return
    if k == "draft_keep":
        L.secret(f"{who} keeps {' and '.join(variant_name(v) for v in a.get('keep', []))}", f"{who} chooses action cards (action card draft)")
        return
    if k == "undo_initial":
        L.add(f"{who} takes back the choice of the starting hand")
        return
    if k == "initial_discard":
        cards = list(a.get("cards", []))
        L.add(f"{who} discards {len(cards)} card{'' if len(cards) == 1 else 's'}")          # (short for everyone, like the replay: the cards are no use to the reader)
        return
    if k == "choose_release":                                                  # a Release project: the animal leaves the zoo before the bonus is chosen
        L.add(f"{who} releases {card(a['release'])}" + (f" ({delta['appeal']} appeal)" if delta["appeal"] else ""))
        return
    if k == "sponsor_side" and a.get("op") == "discard_snap":                  # Sponsors, variant 4: the discarded sponsor is secret, the one snapped from the display is public
        snap = f" to snap {card(a['take'])}" if a.get("take") else " (Marketing Sponsors effect)"          # (no sponsor in the display: nothing is snapped)
        text = f"{who} discards {card(a['card'])}{snap}"
        L.secret(text, f"{who} discards a sponsor{snap}", text)
        return
    if k == "sponsor_side" and a.get("op") in ("discard_money", "discard_strength"):          # Sponsors, variant 3 (Sunbathing): the discarded card is secret
        what = "4 money" if a["op"] == "discard_money" else "2 strength"
        upgraded = (old.prompt.args.get("level", 1) if old.prompt is not None else 1) >= 2
        text = f"{who} discards {card(a['card'])} for {what} (Sunbathing Sponsors effect)"
        L.secret(text, f"{who} discards a {'card' if upgraded else 'sponsor'} for {what} (Sunbathing Sponsors effect)", text)
        return
    if k == "sponsor_side" and a.get("op") == "discard_play":                 # Sponsors, variant 4 upgraded: the discarded card is secret, the sponsor played is public
        play = f" to play {card(a['play'])}" if a.get("play") else ""
        text = f"{who} discards {card(a['card'])}{play} (Marketing Sponsors effect)"
        L.secret(text, f"{who} discards a card{play} (Marketing Sponsors effect)", text)
        return
    if k == "sponsor_side" and a.get("op") in SPONSOR_TRADES:             # Sponsors, variant 1 (Trade)
        L.add(f"{who} trades {SPONSOR_TRADES[a['op']]} (Trade effect)")
        return
    if k in ("go_extra", "skip_extra", "skip_snap") and not (old.prompt is not None and (old.prompt.args.get("xback") or old.prompt.args.get("repeat"))):
        L.quiet = True                                                       # (the extra action before a waiting Clever, or a pass: BGA logs nothing, like `skip_effect`; what follows has its own lines)
    if k == "choose_action_card" and a.get("hypnosis"):                         # Hypnosis: one of the first 3 action cards of the other player is used
        other = old.players[1 - seat]
        slot = next((i for i, c in enumerate(other.action_cards) if c.type == a.get("type")), 0)
        oname = names[1 - seat] if 0 <= 1 - seat < len(names) else "the opponent"
        L.add(f"{who} hypnotize {oname} and use {ACTION_NAMES.get(a.get('type'), a.get('type'))} action at strength {slot + 1}", None,
              f"You hypnotize {oname} and use {ACTION_NAMES.get(a.get('type'), a.get('type'))} action at strength {slot + 1}")
        return
    if k == "choose_action_card":
        slot = next((i for i, c in enumerate(p0.action_cards) if c.type == a.get("type")), 0)
        x = int(a.get("spend", 0) or 0)
        c = p0.action_cards[slot]
        if x:
            L.add(f"{who} pays {x} xtoken for increasing card strength")
        ca = new.current_action or {}
        strength = ca["strength"] if ca.get("type") == c.type and isinstance(ca.get("strength"), int) else slot + 1 + x          # (the engine's strength: map 12's binders, map T1's discard and the X tokens included; was slot + X only, 791369985 / 963140897 forks said "strength 3" for a 5)
        L.add(f"{who} chooses action card {ACTION_NAMES.get(c.type, c.type)}{LEVEL.get(c.level, '')} with strength {strength}")
        got = _gain_words(delta)                                             # what the card gives at once (Animals II at strength 5: 1 reputation)
        if got:
            L.add(f"{who} gains {' and '.join(got)} ({ACTION_NAMES.get(c.type, c.type)}{LEVEL.get(c.level, '')})", None, f"You gain {' and '.join(got)} ({ACTION_NAMES.get(c.type, c.type)}{LEVEL.get(c.level, '')})")
        return
    if k == "t1_discard":                                   # map T1: BGA's words ("You discard Migration Recording for Map T1 effect"); the card stays hidden from the other viewers
        L.secret(f"{who} discards {card(a.get('card'))} for Map T1 effect", f"{who} discards a card for Map T1 effect", f"You discard {card(a.get('card'))} for Map T1 effect")
        return
    if k == "unstore":                                      # map 11 (Caves), BGA's words ("You take X back into your hand (Map 11 Effect)"); the stored cards stay hidden from the other viewers
        keys = a.get("cards") or [a.get("card")]
        names_ = ", ".join(card(c) for c in keys)
        n = len(keys)
        L.secret(f"{who} takes {names_} back into their hand (Map 11 Effect)", f"{who} takes {n} stored card{'s' if n > 1 else ''} back into their hand (Map 11 Effect)",
                 f"You take {names_} back into your hand (Map 11 Effect)")
        return
    if k == "harbor_sell":                                  # Commercial Harbor (maps 4 / 4a), BGA's words ("You sell Shoebill cards for 3"); the card stays hidden from the other viewers, as in the replay
        L.secret(f"{who} sells {card(a.get('card'))} cards for 3 money", f"{who} sells 1 card for 3 money")
        return
    if k == "skip_action" and a.get("hypnosis"):
        t = ACTION_NAMES.get(a.get("type"), str(a.get("type")))
        L.add(f"{who} gains 1 xtoken (skipping a turn)")
        L.add(f"{who} places action card {t} of the opponent at position 1 (finishing action)")
        return
    if k == "skip_action":
        t = ACTION_NAMES.get(a.get("type"), str(a.get("type")))
        L.add(f"{who} gains 1 xtoken (skipping a turn)")
        if not (new.prompt is not None and new.prompt.args.get("xback")):          # (a Multiplier on the card: it stays until the second X-back or the Pass, BGA)
            L.add(f"{who} places action card {t} at position 1 (finishing action)")
        return
    if k == "skip_extra" and old.prompt is not None and (old.prompt.args.get("xback") or old.prompt.args.get("repeat")):          # Pass after an X-back with a Multiplier, or on a Multiplier repetition of the action: the card goes back now, the Multiplier stays on it
        t = ACTION_NAMES.get(old.prompt.args.get("type"), str(old.prompt.args.get("type")))
        L.add(f"{who} places action card {t} at position 1 (finishing action)")
        _break_lines(old, new, L)                                            # (the first run filled the break track: the break starts with the Pass)
        return
    if k == "place_building":
        t = a.get("type", "?")
        what = f"an additional {t}" if a.get("extra") else enclosure(t) if t.startswith("size-") else ("an " if t[:1] in "aeiou" else "a ") + t.replace("-", " ")
        pending = (old.prompt.args.get("pending") if old.prompt is not None else None) or []
        if any(e.get("placeback") and e.get("type") == t for e in pending):         # Reconstruction: a building that was picked up goes back on the map
            L.add(f"{who} repositions {what}", None, f"You reposition {what}")
        else:
            bonus_gain = _placement_gains(old, seat, a)                       # what the covered placement bonuses pay at once (several under one building are effects of their own, logged when chosen)
            spent = -delta["money"] + bonus_gain.get("money", 0)
            free = card(OWN_BUILDING[t]) if t in OWN_BUILDING else what        # (a sponsor's own building is called by its card, not by the engine's word for it: "victory")
            L.add(f"{who} pays {spent} for building {what}" if spent > 0 else f"{who} adds {free} for free")
            for res, n in bonus_gain.items():
                L.add(f"{who} gains {n} {'xtoken' if res == 'x_tokens' else res} (placement bonus)")
            if t == "pavilion":
                L.add(f"{who} gains 1 appeal (pavilion)")
    elif k == "play_animal":
        c = a.get("card", "?")
        spent = -delta["money"]
        src = " from display" if a.get("from_display") else ""
        where = _enclosure_at(old, new, seat, a.get("x"), a.get("y")) if "x" in a else "its enclosure"
        put = "adds it to the herd" if a.get("flock") else f"places it in {where}"
        L.add(f"{who} {'buys' if a.get('from_display') else 'plays'} {card(c)}{src} for {max(spent, 0)} and {put}")
        got = _gain_words({kk: delta[kk] + (spent if kk == 'money' else 0) for kk in delta})
        if got:
            L.add(f"{who} gains {' and '.join(got)} ({card(c)})")
        if _hired(old, new, seat) and any(str((ab.get("keyword") or {}).get("name", "")).lower() == "full-throated" for ab in (data.cards_by_key().get(c) or {}).get("abilities") or []):
            _worker_line(L, who, "Full-throated")                              # (the ability hires the worker as the animal is played)
        _display_refill(old, new, L)
    elif k == "play_sponsor":
        c = a.get("card", "?")
        spent = old.display.index(c) + 1 if a.get("from_display") and c in old.display else 0            # (money paid for a card of the display: the position; a sponsor's own money gain must not be netted against it)
        if a.get("from_display") and spent > 0:
            L.add(f"{who} pays {spent} to buy {card(c)} from display")
        else:
            L.add(f"{who} {'buys' if a.get('from_display') else 'plays'} {card(c)}{' from display' if a.get('from_display') else ''}")
        got = _gain_words({kk: delta[kk] + (spent if kk == 'money' else 0) for kk in delta})
        if got:
            L.add(f"{who} gains {' and '.join(got)} ({card(c)})")
        _display_refill(old, new, L)
    elif k == "take_cards":
        mode = a.get("mode")
        if mode == "deck":
            drawn, _ = _hand_change(old, new, seat)
            sx = REP_BONUS if _from_rep_track(old, "take") else ""
            L.secret(f"{who} draws {names_of(drawn)} from the deck{sx}", f"{who} draws {n_cards(len(drawn))} from the deck{sx}", f"You draw {names_of(drawn)} from the deck{sx}")
        else:
            c = a.get("card", "?")
            sx = REP_BONUS if _from_rep_track(old, "take") else ""
            L.add((f"{who} snaps {card(c)} from the display" if mode == "snap" else f"{who} takes {card(c)} from reputation range") + sx)          # (BGA: "... in reputation range from the display"; our words, owner 2026-12-11)
            _display_refill(old, new, L)
    elif k == "discard_cards":
        cards = list(a.get("cards", []))
        phase = "during break" if a.get("mode") == "break" else ""
        L.secret(f"{who} discards {names_of(cards)} {phase}".strip(), f"{who} discards {n_cards(len(cards))} {phase}".strip(), f"You discard {names_of(cards)} {phase}".strip())
    elif k == "sponsor_break":
        moved = new.break_position - old.break_position
        sp = f"{moved} space" + ("" if moved == 1 else "s")
        L.add(f"{who} advances the break token {sp} (now at {new.break_position}/9)" if new.break_position < 9 else f"{who} advances the break token {sp} to the last space of the Break track")
        paid = sum((ag["gain"].get("money", 0) for ag in getattr(new, "auto_gains", ()) if ag["seat"] == seat), 0)          # (the money sponsors' extra gets its own line)
        if delta["x_tokens"] > 0:                                           # (the engine's order: the token reaches the last space and gives the X token, then the money)
            L.add(f"{who} gains {delta['x_tokens']} xtoken (causing the break)")
        if delta["money"] - paid > 0:
            L.add(f"{who} gains {delta['money'] - paid} money (break)")
    elif k == "association_task":
        _association(old, act, new, L, who, delta)
    elif k == "choose_slot":                                                 # the project and its slot are one line, sent when the slot is chosen
        pr = ((old.prompt.args.get("project") if old.prompt is not None else None) or {})
        key = pr.get("key")
        L.add(f"{who} supports a conservation project: {card(key)}" if key else f"{who} supports a conservation project")
    elif k == "choose_bonus":                                                # the notepad bonus a supported project unlocks (was the engine's "choose bonus: bonus 4")
        from ark_nova.engine import association
        b = dict(association.notepad_bonuses(old, old.players[seat])).get(a.get("bonus")) or {}
        if b and b.get("type") in association.PAID_AT_ONCE and _gain_words(delta):          # paid with the choice (association._finish_project), named as the break's income names the bonus spaces (owner 2026-12-09: BGA's "map bonus space" is not wanted)
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} (project bonus)", None, f"You gain {' and '.join(_gain_words(delta))} (project bonus)")
        else:
            what = _bonus_words(b) if b else f"bonus {a.get('bonus')}"
            L.add(f"{who} unlocks the {what} bonus", None, f"You unlock the {what} bonus")
    elif k == "skip_effect":
        e = _effect(old, act)
        if e.get("kind") == "rep_bonus" and _gain_words(delta):                 # 16 reputation, the 1 appeal taken instead of the bonus (the engine's skip pays it): BGA's source words (owner 2026-12-15: the appeal had no line)
            g = ' and '.join(_gain_words(delta))
            L.add(f"{who} gains {g} (maxing out reputation)", None, f"You gain {g} (maxing out reputation)")
        elif e.get("kind") == "search_discard" and not e.get("optional"):          # Horse Whisperer with no Petting Zoo animal in the discard pile
            L.secret(f"{who} couldn't take a petting zoo animal from the discard because there weren't any", f"{who} couldn't take a petting zoo animal from the discard because there weren't any",
                     "You didn't keep a petting zoo from the discard because there weren't any")
        else:
            L.quiet = True                                                   # (BGA logs nothing when a player passes on an effect)
    elif k == "donate":
        got = _gain_words({kk: delta[kk] for kk in delta if kk != "money"})
        spent = -delta["money"]
        L.add(f"{who} donates {spent} money to get {' and '.join(got)}" if spent > 0 else f"{who} donates for free to get {' and '.join(got)}")
    elif k == "choose_effect":
        _effect_line(old, act, new, L, who, delta)
    elif k == "animals_single":
        L.add(f"{who} chooses to play 1 animal and ignore 1 condition", None, "You choose to play 1 animal and ignore 1 condition")
    elif k == "self_clever":
        L.add(f"{who} does nothing and takes another action (Self-clever Association)")
    elif k == "take_instead":
        L.add(f"{who} takes a card instead of a donation (Self-clever Association)")
    elif k in ("go_extra", "skip_extra", "skip_snap"):
        pass
    elif k == "finish_build" or k in ("finish_sponsors", "finish_animals", "finish_association"):
        pass
    else:
        L.fallback(old, act, new)
        _display_refill(old, new, L)
    # the end of an action: BGA moves the action card to the first slot
    ca = old.current_action
    repeat = new.prompt is not None and new.prompt.kind == "choose_action_card" and bool(new.prompt.args.get("repeat"))          # (a Multiplier on the card: the action may be done again, the card stays until the last repetition or the Pass, as on BGA)
    ended = new.current_action is None or (new.current_action.get("type") == "break" and ca is not None and ca.get("type") != "break")          # (an action that triggers the break: the break is the new current action)
    if ca and ended and not repeat and k not in ("undo_last", "restart_turn") and ca.get("seat") == seat and not ca.get("skipped") and ca.get("type") in ACTION_NAMES:
        t = ACTION_NAMES.get(ca.get("type"), str(ca.get("type")))
        L.add(f"{who} places action card {t} at position 1 (finishing action)")
    _break_lines(old, new, L)


def _association(old: GameState, act: Action, new: GameState, L: Lines, who: str, delta: dict) -> None:
    a = act.args
    task = a.get("task")
    got = _gain_words(delta)
    def hired() -> int:
        n = lambda s: sum(1 for t in s.players[act.player].tokens if t.type == "worker" and not t.location.startswith("supply_"))
        return n(new) - n(old)
    ordinal = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
    extra = int(a.get("extra") or 0)
    if extra:                                                            # Hire Association II: the extra workers placed on the task (owner 2026-12-21)
        L.add(f"{who} spends {extra} worker{'s' if extra != 1 else ''} to reduce action strength (Hire Association)")
    if task == "partner":
        L.add(f"{who} takes a new partner zoo" + (f" ({a['continent']})" if a.get("continent") else ""))
        if hired() > 0:                                                  # the 3rd partner zoo brings a worker
            k_ = sum(1 for t in new.players[act.player].tokens if t.location.startswith("partner_"))
            _worker_line(L, who, f"{ordinal.get(k_, str(k_) + 'th')} partner zoo")
    elif task == "university":
        seat = act.player
        before = Counter(t.type for t in old.players[seat].tokens if t.location.startswith("university_"))
        added = [t.type for t in new.players[seat].tokens if t.location.startswith("university_") and not before.get(t.type)]
        L.add(f"{who} takes <UNI:{added[0]}>" if added else f"{who} takes a new university")                 # (the tile that was taken, drawn by the page)
        if got:
            L.add(f"{who} gains {' and '.join(got)} (from university)")
    elif task == "hire":
        _worker_line(L, who, "Hire Association")
    elif task == "conservation":
        if a.get("project"):
            L.quiet = True                                                   # (the line comes with the slot: `choose_slot`)
        else:
            L.add(f"{who} supports a conservation project")
    elif task == "reputation":
        L.add(f"{who} gains {' and '.join(got) or '2 reputation'}")
    else:
        L.fallback(old, act, new)



def _bonus_tile_words(bonus: dict) -> str:
    """A bonus tile (the conservation track's 5 / 8, the 16 reputation space) in the log's words: "5 money" (the viewer draws the money icon) or <BONUS:type_value>
    (the viewer draws the bonus's pentagon, web/js/log-labels.js); a type with odd characters keeps its words."""
    from ark_nova.replay.options import placement_bonus_name
    def word(t_, v_):
        if t_ == "money":
            return f"{v_} money"
        if re.fullmatch(r"[A-Za-z0-9-]+", str(t_)):
            return f"<BONUS:{t_}_{v_ if isinstance(v_, int) else 0}>"
        return placement_bonus_name({"type": t_, "value": v_}).replace("Placement bonus: ", "")
    return ", ".join(word(t_, v_) for t_, v_ in (bonus or {}).items()) or "bonus"

def _effect_line(old: GameState, act: Action, new: GameState, L: Lines, who: str, delta: dict) -> None:
    a = act.args
    e = _effect(old, act)
    kind = e.get("kind")
    src = _source(old, act)
    if kind == "gain" and e.get("source") == "reputation track":
        src = "reputation bonus"                                            # (the track's X token / conservation / appeal beyond 15)
    elif kind == "gain" and e.get("label"):
        src = str(e["label"]) if e.get("source") == "mapT2" else str(e["label"]).capitalize()                                  # an ability's gain: "(Pack)", not the card that has it
    sfx = f" ({src})" if src else ""
    seat = act.player
    if kind == "pay_appeal":
        L.add(f"{who} spends 2 money to gain 1 appeal", None, "You spend 2 money to gain 1 appeal")
    elif kind == "waza" and a.get("waza"):
        size = "small" if a["waza"] == "small" else "large"
        L.add(f"{who} focuses on {size} animals and can no longer play the other type", None, f"You focus on {size} animals and can no longer play the other type")
        got = _hand_change(old, new, seat)[0]                                 # the first animal of that kind in the deck (public, as BGA's "(Waza Special Assignement)" draw)
        L.add(f"{who} draws {names_of(got) if got else 'no card'} from the deck (Waza Special Assignment)", None, f"You draw {names_of(got) if got else 'no card'} from the deck (Waza Special Assignment)")
    elif kind == "ability" and e.get("name"):
        L.add(f"{who} activated {e['name']}" + (f" {e['value']}" if e.get("value") and str(e["value"]) not in str(e["name"]) else ""), None,
              f"You activated {e['name']}" + (f" {e['value']}" if e.get("value") and str(e["value"]) not in str(e["name"]) else ""))
    elif kind in ("venom", "constrict"):                                    # the tokens that went on the other player's action cards
        token = "Venom" if kind == "venom" else "Constriction"
        other = 1 - seat
        cards = [ACTION_NAMES.get(n.type, n.type) for o, n in zip(old.players[other].action_cards, new.players[other].action_cards) if n.tokens.count(token) > o.tokens.count(token)]
        oname = L.names[other] if 0 <= other < len(L.names) else "the opponent"
        word = token.lower() + (" token" if len(cards) <= 1 else " tokens")
        if cards:
            tail = f" and {cards[1]}" if len(cards) > 1 else ""
            L.add(f"{who} placed {word} on {oname} {cards[0]}{tail}", None, f"You placed {word} on {oname} {cards[0]}{tail}")
        else:
            L.add(f"{who} used {token}, but no token was placed", None, f"You used {token}, but no token was placed")
    elif kind == "continent" and a.get("continent"):
        L.add(f"{who} removed a marker from the <{str(a['continent']).upper()}> continent", None, f"You removed a marker from the <{str(a['continent']).upper()}> continent")
        if _gain_words(delta):
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} (continent marker)")
    elif kind == "hypnosis":
        L.quiet = True                                                      # (the extra action says it all: "X hypnotize Y and use ...")
    elif kind == "pilfer" and a.get("start"):
        victim = e.get("player")
        vname = L.names[victim] if isinstance(victim, int) and 0 <= victim < len(L.names) else "the other player"
        if any(x.get("kind") == "pilfer" and x.get("started") for x in ((new.prompt.args.get("pending") or []) if new.prompt is not None else [])):
            L.add(f"{who} starts the Pilfering effect: {vname} must give 5 money or a card", None, f"You start the Pilfering effect: {vname} must give 5 money or a card",
                  other=f"{who} starts the Pilfering effect: you must give 5 money or a card")
        else:
            L.add(f"{vname} is not affected by the Pilfering effect", None, f"{vname} is not affected by the Pilfering effect", other="You are not affected by the Pilfering effect")
    elif kind == "pilfer" and not a.get("nothing"):
        what = "5 money" if a.get("pay") else "1 card"
        paid = max(-delta["money"], 0)
        if a.get("pay") and paid != 5:
            what = f"{paid} money"
        thief = e.get("to")
        tname = L.names[thief] if isinstance(thief, int) and 0 <= thief < len(L.names) else "the other player"
        given = a.get("give")
        if a.get("give_random"):                                            # (a random card of the hand: the one that left it)
            left = list(old.players[seat].hand)
            for x in new.players[seat].hand:
                if x in left:
                    left.remove(x)
            given = left[0] if left else None
        if given:                                                           # the victim names the card, so does the player who gets it; the spectators read a count
            c = card(given)
            L.add(f"{who} gave {c} for the Pilfering effect", f"{who} gave {what} for the Pilfering effect", f"You gave {c} for the Pilfering effect",
                  other=f"You get {c} from {who} for the Pilfer effect")
        else:
            L.add(f"{who} gave {what} for the Pilfering effect", None, f"You gave {what} for the Pilfering effect", other=f"You get {what} from {who} for the Pilfer effect")
    elif kind == "extra_shift" and a.get("worker") is not None:
        zones = {"association_2": "reputation", "association_3": "partner zoo", "association_4": "university", "association_5": "project"}
        t = next((t for t in old.players[seat].tokens if t.id == a["worker"]), None)
        zone = zones.get(t.location, "association") if t is not None else "association"
        L.add(f"{who} take back a worker from the {zone} zone", None, f"You take back a worker from the {zone} zone")
    elif kind == "trade" and a.get("trade"):
        L.add(f"{who} trades {'1 xtoken for 5 money' if a['trade'] == 'money' else '5 money for 1 xtoken'}{sfx}")
    elif kind == "donation":                                                 # Publications: the words of the Association's donation, with the card
        got = ' and '.join(_gain_words({kk: delta[kk] for kk in delta if kk != "money"}))
        L.add(f"{who} donates {-delta['money']} money to get {got}{sfx}" if delta["money"] < 0 else f"{who} donates for free to get {got}{sfx}")
    elif kind == "species_bonus":                                            # map BDW1: the second icon of a species
        icon = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(e.get("icon") or ""))
        if _gain_words(delta):
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} (second {icon} icon)")
        else:
            L.quiet = True                                                  # (a snap or Marketing: the effect it becomes logs itself)
    elif kind == "symbiosis" and a.get("ability"):
        L.add(f"{who} activated {a['ability']} (Symbiosis effect)", None, f"You activated {a['ability']} (Symbiosis effect)")
    elif kind == "gain":
        got = _gain_words(delta)
        if got:
            L.add(f"{who} gains {' and '.join(got)}{sfx}")
        else:
            _no_gain(old, act, new, L, who, str(e.get("res") or ""), int(e.get("n") or 0), sfx)
    elif a.get("apply") == "income_sponsor":                              # a sponsor's break income: BGA names the card ("X gains 3 money (Federal Grants)"), whatever it pays
        spk = a.get("source") or e.get("source")
        got = _gain_words(delta)
        if got:
            L.add(f"{who} gains {' and '.join(got)} ({card(spk) if spk else 'sponsor income'})")
        else:
            L.quiet = True
    elif a.get("apply", "").startswith("income_") or kind == "income":
        name = {"income_kiosk": "kiosk income", "income_appeal": "appeal income"}.get(a.get("apply", ""), "map income")
        if delta["money"] > 0:
            L.add(f"{who} gains {delta['money']} money ({name})")
        else:
            L.quiet = True                                                 # (nothing to collect: BGA logs nothing)
    elif kind == "break_discard":
        cards = list(a.get("cards", []))
        L.secret(f"{who} discards {names_of(cards)} during break", f"{who} discards {n_cards(len(cards))} during break", f"You discard {names_of(cards)} during break")
    elif kind == "expedition":                                              # Marine Research Expedition: a person sponsor goes away, or Scuba Dive 3 is taken instead
        if a.get("scuba"):
            L.add(f"{who} chooses Scuba Dive 3 (Marine Research Expedition)")
        elif a.get("send"):
            L.add(f"{who} sends {card(a['send'])} away on an expedition (Marine Research Expedition)")
            if delta["conservation"] > 0:
                L.add(f"{who} gains {delta['conservation']} conservation (Marine Research Expedition)")
        else:
            L.fallback(old, act, new)
    elif kind == "reveal":
        x = int(e.get("x", 0) or 0)
        top = list(old.main_deck[:x])
        kept = _hand_change(old, new, seat)[0]
        rest = list((Counter(top) - Counter(kept)).elements())
        some = lambda cards: names_of(cards) or "no card"
        pname = {"animal": "hunter", "any": "perception", "sponsor": "scuba dive"}.get(e.get("filter", "any"), "reveal")
        if not (e.get("revealed") and not a.get("reveal")):                       # (the draw is told when the effect is activated, the choice when it is made)
            L.secret(f"{who} draws {names_of(top)} for {pname} effect", f"{who} draws {n_cards(len(top))} for {pname} effect", f"You draw {names_of(top)} for {pname} effect")
        if a.get("reveal"):
            return
        if pname == "scuba dive" and not kept:                                 # none of the revealed cards is a sponsor: all of them are discarded
            L.add(f"{who} discards {len(top)} cards from Scuba Dive effect (no sponsor)", None, f"You discard {len(top)} cards from Scuba Dive effect (no sponsor)")
            return
        if pname == "perception":                                              # (the sheet: the opponent sees nothing of a Perception)
            L.secret(f"{who} keeps {some(kept)} and discards {some(rest)}", f"{who} keeps {n_cards(len(kept)) if kept else 'no card'}", f"You keep {some(kept)} and discard {some(rest)}")
        else:                                                                  # Hunter / Scuba Dive: the kept card is public
            L.secret(f"{who} keeps {some(kept)} and discards {some(rest)}", f"{who} keeps {some(kept)}", f"You keep {some(kept)} and discard {some(rest)}")
    elif kind in ("upgrade", "threshold2") and isinstance(a.get("upgrade"), str):
        c = next((c for c in new.players[seat].action_cards if c.type == a["upgrade"]), None)
        L.add(f"{who} upgrades {ACTION_NAMES.get(a['upgrade'], a['upgrade'])}{LEVEL.get(c.level, 'II') if c else 'II'}" + (REP_BONUS if e.get("source") == "reputation track" else ""))
    elif kind == "threshold2" and a.get("hire"):
        _worker_line(L, who, "conservation bonus")                     # (the choice of the 2 conservation space; before 2026-12-09 it was worded as the reputation track's)
    elif kind == "slot1":
        L.add(f"{who} places action card {ACTION_NAMES.get(a.get('type'), a.get('type'))} at position 1 (Clever)")
    elif kind == "wave" or (kind == "pbonus" and (e.get("bonus") or {}).get("type") == "wave" and not _nothing_changed(old, new)):          # (a fork: the Wave of a list of bonuses only becomes its own effect, which logs it: no line here)
        shown = [c for c in old.display if c]
        L.add(f"{who} placement bonus: wave" if kind == "pbonus" else f"{who} triggers a wave")
        if shown:
            L.add(f"{card(shown[0])} is removed from the display by the wave")
        _display_refill(old, new, L, start=shown[1:])
    elif kind == "threshold_bonus" and a.get("option") is not None:         # the bonus that was chosen on the conservation space, named
        from ark_nova.replay.options import placement_bonus_name
        opts = list((old.conservation_options or {}).get(str(e.get("t"))) or [])
        j = int(a["option"])
        bonus = {"money": 5} if j == len(opts) else (opts[j] if 0 <= j < len(opts) else {})
        label = _bonus_tile_words(bonus)
        at = f" at {e.get('t')} conservation" if e.get("t") else ""          # ("8 conservation": the viewer shows the amount as the conservation points icon, like "5 money")
        L.add(f"{who} chooses {label} as a bonus{at}", None, f"You choose {label} as a bonus{at}")
        if _gain_words(delta):
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} (conservation bonus)")
    elif kind == "project_bonus" and _hired(old, new, seat):
        # the bonus is a worker (owner 2026-12-01: "You gains 2 conservation (project bonus)" was the map's last worker space): the worker, then what its space pays
        from ark_nova.engine import bonuses
        _worker_line(L, who, "project bonus")
        if _gain_words(delta):
            left = len(bonuses.worker_tokens(new.players[seat], "supply_"))
            space = "last worker" if left == 0 else "worker space"
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} ({space})", None, f"You gain {' and '.join(_gain_words(delta))} ({space})")
    elif kind == "take_tile" and (a.get("partner") or a.get("university")):  # a partner zoo / university taken as a bonus (a placement bonus of the map, a conservation reward): the association task's words
        if a.get("partner"):
            L.add(f"{who} takes a new partner zoo ({a['partner']})")
        else:
            L.add(f"{who} takes <UNI:{a['university']}>")
        if _hired(old, new, seat):                                          # (the 3rd partner zoo brings a worker)
            k_ = sum(1 for t in new.players[seat].tokens if t.location.startswith("partner_"))
            nth = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}.get(k_, f"{k_}th")
            _worker_line(L, who, f"{nth} partner zoo")
        if _gain_words(delta):
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} (association)")
    elif kind == "archaeologist":                                           # the Archaeologist's placement bonus (owner 2026-12-12): what it pays, with the card as the source, like any other gain
        if _hired(old, new, seat):
            _worker_line(L, who, "Archaeologist")
        if _gain_words(delta):
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} (Archaeologist)", None, f"You gain {' and '.join(_gain_words(delta))} (Archaeologist)")
        elif not _hired(old, new, seat) and _nothing_changed(old, new):
            L.quiet = True                                                  # (a bonus that becomes its own effect (Clever, a card draw, Shark Attack ...): that effect logs itself)
    elif kind == "pbonus" and _hired(old, new, seat):                         # a placement bonus that is a worker
        _worker_line(L, who, "placement bonus")
        if _gain_words(delta):
            L.add(f"{who} gains {' and '.join(_gain_words(delta))} (placement bonus)")
    elif kind == "rep_bonus" and a.get("rep_bonus") is not None:             # the bonus tile of the 16 reputation space, named like the conservation track's bonus tiles (owner 2026-12-16; was the engine's "rep bonus")
        opts = list((old.conservation_options or {}).get("99") or [])
        j = int(a["rep_bonus"])
        label = _bonus_tile_words(opts[j] if 0 <= j < len(opts) else {})
        L.add(f"{who} gains {label} (maxing out reputation)", None, f"You gain {label} (maxing out reputation)")
    elif kind in ("pbonus", "project_bonus", "take_tile", "rep_bonus") and _gain_words(delta):
        label = {"pbonus": "placement bonus", "project_bonus": "project bonus", "take_tile": "association", "rep_bonus": "reputation bonus"}[kind]
        L.add(f"{who} gains {' and '.join(_gain_words(delta))} ({label})")
    elif kind in ("pbonus", "project_bonus") and _nothing_changed(old, new):          # (a project's bonus too: "project bonus: upgrade / 1 snap / size-2 enclosure" only turned it into its own effect, owner 2026-12-06)
        L.quiet = True                                                      # (a placement bonus that only turns into its own effect (Store, Clever, Digging ...) changes nothing: the effect says it all)
    elif kind in ("pbonus", "project_bonus") and _one_bonus(e)[0] == "Determination":
        L.add(f"{who} gets an extra action (Determination)")
    elif kind in ("pbonus", "project_bonus") and _one_bonus(e)[0] in ("xtoken", "reputation"):          # (nothing gained: the limit)
        _no_gain(old, act, new, L, who, *_one_bonus(e), " (placement bonus)" if kind == "pbonus" else " (project bonus)")
    elif kind in ("pbonus", "project_bonus") and _one_bonus(e)[0] == "Clever":
        L.quiet = True                                                      # (Clever: its own effect says it all, also when the step changed something else)
    elif kind == "project_bonus" and _one_bonus(e)[0] == "border-capacity":          # (map BDW4: the words of `choose_bonus`)
        L.add(f"{who} unlocks the border capacity bonus")
    elif kind == "endgame_discard":
        c = a.get("card")
        L.secret(f"{who} discards {card(c) if c else 'a scoring card'} (scoring card)", f"{who} discards 1 scoring card(s)", f"You discard {card(c) if c else 'a scoring card'} (scoring card)")
    elif kind == "pouch":
        c = a.get("card")
        L.secret(f"{who} discards {card(c) if c else 'a card'} for the Pouch ability", f"{who} discards 1 card for the Pouch ability", f"You discard {card(c) if c else 'a card'} for the Pouch ability")
    elif kind in ("adapt", "scavenge", "search_discard", "assertion") and a.get("reveal"):          # (a game played in the page: the move that shows the cards, engine/effects.py `SHOWN_FIRST`; the choice gets its own lines)
        name = {"adapt": "Resistance" if e.get("keep_hand") else "Adapt", "scavenge": "Scavenging", "search_discard": "Horse Whisperer", "assertion": "Assertion"}[kind]
        got = list((ne.get("cards") or [])) if kind == "scavenge" and (ne := _pending_effect(new, a.get("index"))) else []
        if got:
            L.secret(f"{who} draws {names_of(got)} from the discard pile for the {name} ability", f"{who} draws {len(got)} card(s) from the discard pile for the {name} ability", f"You draw {names_of(got)} from the discard pile for the {name} ability")
        else:
            L.add(f"{who} uses the {name} ability")
    elif kind == "adapt":
        drawn = list((Counter(new.players[seat].endgame_hand) - Counter(old.players[seat].endgame_hand)).elements())
        gone = list(a.get("discard") or [])
        if drawn:
            L.secret(f"{who} draws {names_of(drawn)} for the Adapt ability", f"{who} draws {len(drawn)} scoring cards for the Adapt ability", f"You draw {names_of(drawn)} for the Adapt ability")
        L.secret(f"{who} discards {names_of(gone)} for the Adapt ability", f"{who} discards {len(gone)} scoring cards for the Adapt ability", f"You discard {names_of(gone)} for the Adapt ability")
    elif kind == "scavenge":
        c = a.get("keep")
        L.secret(f"{who} takes {card(c) if c else 'a card'} from the discard pile for the Scavenging ability", f"{who} takes a card from the discard pile for the Scavenging ability",
                 f"You take {card(c) if c else 'a card'} from the discard pile for the Scavenging ability")
    elif kind == "mark" and isinstance(a.get("card"), str):
        L.add(f"{who} marks {card(a['card'])} from display")
    elif kind == "shark" and a.get("cards"):
        L.add(f"{who} removes {names_of(a['cards'])} from the display (shark attack)")
        if delta["appeal"] > 0:
            L.add(f"{who} gains {delta['appeal']} appeal (shark attack)")
        _display_refill(old, new, L)
    elif kind == "glide" and a.get("cards") is not None:
        from ark_nova.engine.icons import card_icons
        cards = list(a.get("cards", []))
        n = sum(card_icons(c, old.config.marine_worlds)["SeaAnimal"] for c in cards)
        icons = f"{n} sea animal icon" + ("" if n == 1 else "s")
        L.secret(f"{who} glided {names_of(cards)} for {icons}", f"{who} glided {n_cards(len(cards))} for {icons}", f"You glided {names_of(cards)} for {icons}")
    elif kind == "glide_gain":
        words = {"reputation": "gained 1 reputation", "appeal": "gained 2 appeal", "kiosk": "will place a kiosk for free"}
        L.add(f"{who} {words.get(a.get('gain'), 'gained a bonus')} (Glide effect)")
    elif kind == "cut_down" and a.get("building") is not None:
        b = next((b for b in old.players[seat].buildings if [b.x, b.y] == list(a["building"])), None)
        size = b.type.replace("size-", "") if b is not None else "?"
        gained = max(delta["money"], 0)
        L.add(f"{who} used cutdown on an empty size {size} enclosure and gained {gained} money", None, f"You used cutdown on an empty size {size} enclosure and gained {gained} money")
    elif kind == "enlarge" and a.get("building") is not None:
        b = next((b for b in old.players[seat].buildings if [b.x, b.y] == list(a["building"])), None)
        n = int(b.type.replace("size-", "")) if b is not None and b.type.startswith("size-") else 0
        tail = " and gained 2 appeal" if b is not None and b.occupied and delta["appeal"] >= 2 else ""          # (a game played on the site: the appeal is a step of its own)
        L.add(f"{who} enlarged an enclosure ({n} -> {n + 1}){tail}", None, f"You enlarged an enclosure ({n} -> {n + 1}){tail}")
    elif kind == "move_in" and a.get("move"):
        dest = next((b for b in old.players[seat].buildings if [b.x, b.y] == list(e.get("building") or [])), None)
        src = next((b for b in old.players[seat].buildings if [b.x, b.y] == list(a.get("from") or [])), None)
        into = dest.type.replace("-", " ") if dest is not None else "special enclosure"
        freed = f" and free up a {src.type if src.type.startswith('size-') else src.type.replace('-', ' ')} enclosure" if src is not None and src.type.startswith("size-") else (f" and free up space in the {src.type.replace('-', ' ')}" if src is not None else "")
        L.add(f"{who} moved {card(a['move'])} into the {into}{freed}", None, f"You moved {card(a['move'])} into the {into}{freed}")
    elif kind == "reposition" and a.get("remove") is not None:
        L.quiet = True                                                      # (picking the buildings up says nothing: each one is logged when it is put back)
    elif kind == "release" and a.get("release"):
        src = next((b for b in old.players[seat].buildings if [b.x, b.y] == list(a.get("building") or [])), None)
        where = f" from a {src.type} enclosure" if src is not None and src.type.startswith("size-") else (f" from the {src.type.replace('-', ' ')}" if src is not None else "")
        lost = max(-delta["appeal"], 0)
        tail = f" and lost {lost} appeal" if lost else ""
        L.add(f"{who} released {card(a['release'])}{where}{tail}", None, f"You released {card(a['release'])}{where}{tail}")
    elif kind == "magnet":
        got = _hand_change(old, new, seat)[0]
        nm = str(e.get("name") or "Magnet")
        listed = names_of(got) if got else "no card"
        L.add(f"{who} draw {listed} with {nm} effect", None, f"You draw {listed} with {nm} effect")
    elif kind == "gain_worker":
        s_ = str(e.get("source", ""))
        _worker_line(L, who, "reputation bonus" if s_ == "reputation track" else str(e["label"]) if e.get("label") else "Full-throated" if re.match(r"A\d", s_) else src or "reputation bonus")
    elif kind == "boost" and a.get("slot") is not None:
        name = ACTION_NAMES.get(e.get("type"), str(e.get("type")))
        L.add(f"{who} put the {name} action at {int(a['slot'])} (Boost effect)", None, f"You put the {name} action at {int(a['slot'])} (Boost effect)")
    elif kind == "multiplier" and a.get("multiplier"):
        name = ACTION_NAMES.get(a["multiplier"], str(a["multiplier"]))
        L.add(f"{who} put a multiplier token on the {name} action", None, f"You put a multiplier token on the {name} action")
    elif kind == "marketing" and isinstance(a.get("card"), str):                  # the sponsor and its price are public
        # two lines (owner, 2026-12-01): the price, then what the sponsor gives when it is played (Federal Grants: pays 4, gains 3), never the two netted into one number
        from ark_nova.engine import sponsors_action
        c = a["card"]
        try:
            price = 0 if e.get("free") else int(sponsors_action.level_for(old, seat, c))
        except Exception:                                                   # noqa: BLE001 (the price as the change of money, as before)
            price = max(-delta["money"], 0)
        paid = f"for {price} money" if price else "for free"
        L.add(f"{who} plays {card(c)} {paid} (Marketing)", None, f"You plays {card(c)} {paid} (Marketing)")
        got = _gain_words({kk: delta[kk] + (price if kk == "money" else 0) for kk in delta})
        if got:
            L.add(f"{who} gains {' and '.join(got)} ({card(c)})", None, f"You gain {' and '.join(got)} ({card(c)})")
    elif kind == "jumping":
        L.add(f"{who} jumps {e.get('n', 1)}", None, f"You jump {e.get('n', 1)}")
        if _gain_words(delta):
            L.add(f"{who} gains {' and '.join(_gain_words(delta))}{sfx}")
    elif kind == "take" and a.get("refill"):                                # Snapping 2: the display is replenished between the two snaps
        L.add(f"{who} uses Snapping 2", None, "You use Snapping 2")
        _display_refill(old, new, L)
    elif kind == "store":
        c = a.get("store")
        L.secret(f"{who} stored {card(c) if c else 'a card'}", f"{who} stored a card", f"You stored {card(c) if c else 'a card'}")
    elif kind == "search_discard" and a.get("card"):
        c = a["card"]
        L.secret(f"{who} keeps {card(c)} from the discard", f"{who} keeps 1 petting zoo animal from the discard", f"You keep {card(c)} from the discard")
    elif kind == "assertion" and a.get("card"):
        c = a["card"]
        L.secret(f"{who} kept {card(c)} with the Assertion effect", f"{who} kept a card with the Assertion effect", f"You kept {card(c)} with the Assertion effect")
    elif kind == "dominance":
        if "P108" in old.base_projects_unused:
            L.add(f"{who} put the Primates project into their hand", None, f"You put the Primates project into your hand")
        else:
            L.add(f"{who} couldn't take Primates project because it's not available", None, "You couldn't take Primates project because it's not available")
    elif kind == "sell":
        cards = list(a.get("cards", []))
        m = max(delta["money"], 0)
        L.secret(f"{who} discards {names_of(cards)} for the Sunbathing ability and gained {m} money", f"{who} discards {len(cards)} cards for the Sunbathing ability and gained {m} money",
                 f"You discard {names_of(cards)} for the Sunbathing ability and gained {m} money")
    elif kind == "digging":
        drawn, gone = _hand_change(old, new, seat)
        if a.get("rescue"):                                                    # Map 10: the animal goes to the Rescued zone, which everybody sees: also a card of the hand is named
            key = a.get("display") or a.get("hand") or (gone[0] if gone else "?")
            L.add(f"{who} rescues {card(key)} (Map 10 effect)")
            if "display" in a:
                _display_refill(old, new, L)
            if drawn:
                L.secret(f"{who} draws {names_of(drawn)} from the deck", f"{who} draws {n_cards(len(drawn))} from the deck", f"You draw {names_of(drawn)} from the deck")
        elif "display" in a:
            L.add(f"{who} digs {card(a['display'])} from the display")
            _display_refill(old, new, L)
        else:
            L.secret(f"{who} digs {names_of(gone)} from their hand", f"{who} digs a card from their hand", f"You dig {names_of(gone)} from your hand")
            if drawn:
                L.secret(f"{who} draws {names_of(drawn)} from the deck", f"{who} draws {n_cards(len(drawn))} from the deck", f"You draw {names_of(drawn)} from the deck")
    elif kind == "search_sponsor":                                          # maps 8 / 8a: the first sponsor of the deck (public, as BGA's "(Map 8 effect)")
        got = _hand_change(old, new, seat)[0]
        L.add(f"{who} draws {names_of(got) if got else 'no card'} from the deck ({'Promotion Team' if e.get('person') else 'Map 8'} effect)")
    elif kind == "tutor":                                                   # a project's Tutor (P134-P139): the first card of a species from the deck; public like every targeted draw (owner, 2026-12-22; BGA names the card too)
        got = _hand_change(old, new, seat)[0]
        tag = str(e.get("tag", ""))
        icon = "SEAANIMAL" if tag in ("seaAnimal", "marine") else tag.upper()
        L.add(f"{who} draws {names_of(got) if got else 'no card'} with the <SEARCH-{icon}> effect", None, f"You draw {names_of(got) if got else 'no card'} with the <SEARCH-{icon}> effect")
    elif kind == "search_category":
        got = _hand_change(old, new, seat)[0]
        cat = str(e.get("category", ""))
        icon = "<SEARCH-" + ("SEAANIMAL" if cat == "marine" else cat.upper()) + ">"
        L.add(f"{who} draws {names_of(got) if got else 'no card'} with the {icon} effect")
    else:
        L.fallback(old, act, new)
        _display_refill(old, new, L)


def _pending_effect(state, i):
    pr = state.prompt
    pending = (pr.args.get("pending") or []) if pr is not None else []
    return pending[i] if isinstance(i, int) and 0 <= i < len(pending) else None
