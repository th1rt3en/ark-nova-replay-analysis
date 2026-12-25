"""Effects of sponsor cards: what happens when one is played and the passive triggers of the cards in play.

Playing a sponsor (see `sponsors_action`) puts it into the zoo; its icons are 'played into the zoo', which fires the triggers of every
card in play (`card_programs.TRIGGERS`, once per icon). Plain gains apply at once; anything with a decision becomes a pending effect of
the prompt `effects` (`state.prompt.args["pending"]`): free buildings, cards to take, cards revealed, sold or pouched. Mandatory
effects (the sponsor's own building, taking a card) must be resolved, optional ones can be skipped (`skip_effect`). When nothing is
pending the Sponsors action goes on (`resume` holds the previous prompt).
"""
from collections import Counter
from itertools import combinations

from ark_nova import data
from ark_nova.engine import association, animal_abilities, bonus_animal, bonuses, gamestats, marks, project_effects, sponsor_extras, venom, build_action, card_programs as prog, cards_action, recorder
from ark_nova.engine.actions import Action
from ark_nova.engine.board import board_of
from ark_nova.engine.cards import ensure_main_deck, peek_main_deck
from ark_nova.engine.icons import card_icons, icon_counts, requirement
from ark_nova.engine.state import played


class IllegalEffect(Exception):
    pass


def _g():
    from ark_nova.engine import game          # (game imports this module: resolved lazily)
    return game


def build_rules(card_key: str, marine_worlds: bool = False) -> tuple:
    """(building type, placement rules) of the sponsor that places a building when played."""
    t, extra = prog.UNIQUE_BUILD[card_key]
    card = data.cards_by_key()[card_key]
    rules = dict(extra)
    if requirement(card_key, "rock", marine_worlds):
        rules["rock"] = requirement(card_key, "rock", marine_worlds)
    if requirement(card_key, "water", marine_worlds):
        rules["water"] = requirement(card_key, "water", marine_worlds)
    return t, rules


def _buildings(p) -> list:
    return [(b.type, b.x, b.y, b.rotation) for b in p.buildings]


def build_options(state, seat: int, t: str, rules: dict) -> list:
    p = state.players[seat]
    if rules.get("reposition"):                              # BDW2: the occupied enclosure next to the crane moves (the places are the legal placements of this effect)
        from ark_nova.engine import map_rules
        b = next((b for b in p.buildings if [b.x, b.y] == list(rules["reposition"]) and b.type == t), None)
        return map_rules.crane_targets(state, p, b, rules=rules) if b is not None and map_rules.crane_hex(p) is not None else []
    if t in build_action.UNIQUE and any(b.type == t for b in p.buildings):
        return []
    if t in build_action.AQUARIUMS and not state.config.marine_worlds:
        return []
    level = max((c.level for c in p.action_cards if c.type == "build"), default=1)      # flagged spaces need the upgraded Build action
    if "S219" in p.sponsors:
        rules = {**rules, "overbuild": True}
    from ark_nova.engine import map_rules as _mr
    if _mr.crane_hex(p) is not None:                             # Construction Yard: a building may also touch the crane
        rules = {**rules, "crane": _mr.crane_hex(p)}
    if p.map_id == "BDW3":                                       # Enigma Isle: anything may go on water and rock, for 1 money a space (a free building too)
        from ark_nova.engine import map_rules
        rules = {**rules, "terrain_ok": True}
        return [(x, y, k) for x, y, k in build_action.valid_placements(board_of(p), _buildings(p), t, level, rules)
                if map_rules.terrain_fee(p, t, build_action.footprint(t, x, y, k)) <= p.money]
    return build_action.valid_placements(board_of(p), _buildings(p), t, level, rules)


def can_play(state, seat: int, card_key: str, from_display: bool = False) -> bool:
    """A sponsor that places a building can only be played when the building fits (a game played in the page: together with the sponsor buildings already
    pending, or for Okapi Stable after its own Marketing, engine/order.py)."""
    if card_key in prog.UNIQUE_BUILD:
        t, rules = build_rules(card_key, state.config.marine_worlds)
        if t in ("pavilion", "kiosk") or card_key == "S272":      # (Landscape Gardener played with no room for its pavilion: logs 851985853 turn 58; Expansion Area with no room for its size-3: 662887436 turn 74)
            return True
        if not build_action.knows_shape(t):
            return True
        if played(state.config):
            from ark_nova.engine import order
            return order.can_place_sponsor(state, seat, card_key, t, rules, from_display)
        return bool(build_options(state, seat, t, rules))
    return True


def unsupported(card_key: str):
    return prog.UNSUPPORTED_PLAY.get(card_key)


def special_on_play(state, seat: int, key: str, total) -> list:
    return sponsor_extras.special_on_play(state, seat, key, total)


def has_program(card_key: str) -> bool:
    return (card_key in prog.PRINTED_ONLY or card_key in prog.GAIN_PER_ICON or card_key in prog.SCUBA_DIVE
            or card_key in prog.SEARCH_DISCARD_PET or card_key in prog.UNIQUE_BUILD or card_key in prog.TAKE_ONE_CARD
            or card_key in prog.HIRE_WORKER or card_key in prog.DONATION or card_key in prog.SPECIAL_PROGRAMS)


# ---- playing a sponsor ---------------------------------------------------------------------------------------------------

def on_play(state, seat: int, card_key: str) -> list:
    """Own effects and triggers of a sponsor that has just been put into the zoo. Returns the pending effects."""
    g = _g()
    pending: list = []
    total = icon_counts(state, seat)
    if card_key in prog.GAIN_PER_ICON:
        res, icon, mult, *div = prog.GAIN_PER_ICON[card_key]
        n_ = mult * (total[icon] // (div[0] if div else 1))
        if played(state.config) and res in ("appeal", "reputation", "conservation"):
            if n_:
                pending.append({"kind": "gain", "source": card_key, "res": res, "n": n_, "optional": False})          # (a game played in the page: a button, in any order with the card's other effects)
        else:
            g._gain(state, seat, **{"x_tokens" if res == "xtoken" else res: n_}, source=card_key)
    pending += special_on_play(state, seat, card_key, total)
    if card_key in prog.UNIQUE_BUILD:
        t, rules = build_rules(card_key, state.config.marine_worlds)
        if not build_action.knows_shape(t):
            raise NotImplementedError(f"the shape of the {t} building is unknown (see data/unique_shapes.json)")
        pending.append({"kind": "build", "source": card_key, "type": t, "rules": rules, "optional": card_key in (prog.OPTIONAL_BUILD_PLAYED if played(state.config) else prog.OPTIONAL_BUILD) or card_key in prog.PER_PAVILION_APPEAL or (t in ("pavilion", "kiosk", "size-3") and not build_options(state, seat, t, rules)),          # (no room for the building of a card that can be played without it: passed)
                        "double": card_key in prog.DOUBLE_PLACEMENT_BONUS})
    if card_key in prog.PER_PAVILION_APPEAL:          # Landscape Gardener: the free pavilion (optional) and the appeal for the pavilions (mandatory) are two effects in any order
        pending.append({"kind": "gain", "source": card_key, "res": "appeal", "n": 0, "per_pavilion": True, "optional": False})
    if card_key in prog.TAKE_ONE_CARD:
        pending.append({"kind": "take", "source": card_key, "optional": False})
    if card_key in prog.HIRE_WORKER:
        if played(state.config):                       # a game played in the page: a button of its own, like Full-throated (owner 2026-12-10)
            if bonuses.worker_tokens(state.players[seat], "supply_"):
                pending.append({"kind": "gain_worker", "source": card_key, "optional": False})
        else:
            bonuses.hire_worker(state, seat)
    if card_key in prog.DONATION:
        ca = state.current_action
        if played(state.config) and ca is not None and ca.get("type") not in ("break", "window"):          # (a game played in the page: Publications' donation at the END of the action, like the Association's; owner 2026-12-16)
            ca.setdefault("after", []).append({"kind": "donation", "source": card_key, "optional": True, "player": seat})
        else:
            pending.append({"kind": "donation", "source": card_key, "optional": True})
    if card_key in prog.SEARCH_DISCARD_PET and (any(_is_pet(k) for k in state.main_discard) or state.config.confirm_turns):         # (a live game tells the player when there was no animal to take)
        pending.append({"kind": "search_discard", "source": card_key, "optional": False})
    pending += fire_icons(state, seat, card_key) + fire_person(state, seat, card_key)
    for e in pending:
        e.setdefault("player", seat)                    # (a sponsor played in the break belongs to the player whose income it is)
    return pending


def is_person(key: str) -> bool:
    c = data.cards_by_key()[key]
    return c["card_type"] == "sponsor" and c.get("type") == "HUMAN"


def fire_person(state, seat: int, card_key: str) -> list:
    """Promotion Team: a person sponsor has just been played into `seat`'s zoo. The owner's own card: one effect (appeal | money, like the Explorer's); the other player's card: paid at once,
    like the Polar Bear Exhibit (it is not the owner's turn)."""
    pending: list = []
    if not is_person(card_key):
        return pending
    for owner in (seat, 1 - seat):
        for s in state.players[owner].sponsors:
            gain = prog.PERSON_TRIGGERS.get(s)
            if not gain:
                continue
            if owner == seat:
                pending.append({"kind": "gain", "source": s, "res": "appeal", "n": gain["appeal"], "also": {"money": gain["money"]}, "optional": False, "player": owner})
            else:
                if not hasattr(state, "auto_gains"):
                    state.auto_gains = []
                state.auto_gains.append({"seat": owner, "source": s, "gain": dict(gain)})             # (read by live/bgalog.py)
                _g()._gain(state, owner, **gain, source=s)
    return pending


def _is_pet(key: str) -> bool:
    return key.startswith("A") and "pet" in data.cards_by_key()[key].get("tags", [])


def fire_icons(state, seat: int, card_key: str) -> list:
    """Triggers of the cards in play for every icon of the card that was just played into `seat`'s zoo."""
    return fire_icon_counter(state, seat, card_icons(card_key, state.config.marine_worlds), card_key)


MERGED_GAINS = {"appeal", "reputation", "conservation", "xtoken"}      # the gains a trigger pays ONCE per card, multiplied by its icons, in the gameplay modes (fork, sandbox, live play); every other trigger (Hunter, build, reveal, sell, Pouch, Mark, expedition ...) stays one per icon, and replays keep one per icon like BGA's log


EXPLORER_BUG = {"S250": {"SeaAnimal"}}       # BGA bug (user-confirmed, 656606572 turn 27): the Sea Turtle Tank's Sea Animal icon does not count as a new icon for Explorer


def fire_icon_counter(state, seat: int, own: Counter, card_key: str = None) -> list:
    """The same for any icons that have just entered the zoo (a partner zoo or university tile is 'played into the zoo' too)."""
    g = _g()
    total = icon_counts(state, seat)
    before = Counter(total)
    before.subtract(own)
    pending: list = []
    explorer = False
    for owner in (seat, 1 - seat):
        for s in state.players[owner].sponsors:
            for icon, scope, eff in prog.TRIGGERS.get(s, []):
                if scope == "self" and owner != seat:
                    continue
                if eff[0] == "explorer":
                    explorer = owner == seat
                    continue
                count = own[icon]
                if count > 1 and eff[0] == "gain" and set(eff[1]) <= MERGED_GAINS and played(state.config):          # several icons of one card for a gain trigger: ONE gain of the sum (owner 2026-12-16: Aquarium + 2 water icons = one "4 appeal" button)
                    eff = ("gain", {res_: n_ * count for res_, n_ in eff[1].items()})
                    count = 1
                for _ in range(count):
                    if eff[0] == "gain" and eff[1].get("reputation") and len(eff[1]) == 1:        # a reputation gain of a trigger is an effect of its own (an upgrade of the Cards action may lift the cap of 9 first: 726284828 turn 59)
                        pending.append({"kind": "gain", "source": s, "res": "reputation", "n": eff[1]["reputation"], "optional": False, "player": owner})
                    elif eff[0] == "gain" and not prog.trigger_is_automatic(s, owner, seat) and not (s == "S248" and played(state.config)):          # (Rhesus Monkey Park's X token: silent in the page, owner 2026-12-10)          # an effect of its own: the owner resolves it when they like (before or after a Pilfering, a Constriction ...)
                        for res_, n_ in eff[1].items():
                            pending.append({"kind": "gain", "source": s, "res": res_, "n": n_, "optional": False, "player": owner})
                    elif eff[0] == "gain":
                        v = eff[1]
                        if not hasattr(state, "auto_gains"):
                            state.auto_gains = []
                        state.auto_gains.append({"seat": owner, "source": s, "gain": dict(v)})             # (read by live/bgalog.py: this gain has no effect of its own to log)
                        g._gain(state, owner, money=v.get("money", 0), appeal=v.get("appeal", 0), x_tokens=v.get("xtoken", 0),
                                reputation=v.get("reputation", 0), conservation=v.get("conservation", 0), source=s)
                    elif eff[0] == "build":
                        pending.append({"kind": "build", "source": s, "type": eff[1], "rules": {}, "optional": True, "double": False, "player": owner})
                    elif eff[0] == "reveal":
                        pending.append({"kind": "reveal", "source": s, "x": eff[1], "filter": eff[2] if len(eff) > 2 and isinstance(eff[2], str) else "any", "optional": False, "player": owner})
                    elif eff[0] == "hunter":
                        pending.append({"kind": "reveal", "source": s, "x": total["Predator"], "filter": "animal", "optional": False, "player": owner, "icons": ["Predator"]})          # (X counts the predator icons when the cards are revealed: both Hunters of 870114927 turn 3 / 888478305 turn 9 show 3 cards)
                    elif eff[0] == "sell":
                        pending.append({"kind": "sell", "source": s, "max": eff[1], "optional": True, "player": owner})
                    elif eff[0] == "pouch":
                        pending.append({"kind": "pouch", "source": s, "optional": True, "player": owner})
                    elif eff[0] == "slot1" and (state.current_action is None or state.current_action.get("type") == "break" or (state.current_action.get("type") == "window" and state.players[owner].flags.get("post_break"))):      # (a sponsor played in the break or in the window after it: at once, free; 643733401 turn 78)
                        pending.append({"kind": "slot1", "source": s, "optional": True, "cost": 0, "player": owner})
                    elif eff[0] == "slot1":              # the used action card only goes to slot 1 at the end of the action
                        state.current_action.setdefault("after", []).append({"kind": "slot1", "source": s, "optional": True})
                    elif eff[0] == "mark" and (state.current_action is None or state.current_action.get("type") == "break"):      # (a Europe icon played in the break, e.g. by a map bonus hex: at once, 868399197 turn 32)
                        pending.append({"kind": "mark", "source": s, "optional": False, "player": owner})
                    elif eff[0] == "mark":                # Conference on Europe: one mark per Europe icon, at the end of the action
                        state.current_action.setdefault("after", []).append({"kind": "mark", "source": s, "optional": False})
                    elif eff[0] == "expedition":
                        pending.append({"kind": "expedition", "source": s, "optional": True, "player": owner})
                    elif eff[0] == "enlarge":
                        pending.append({"kind": "enlarge", "source": s, "optional": True, "player": owner})
                    elif eff[0] == "marketing_cube":                # a cube of the card pays for one Marketing effect (optional)
                        loc = association.token_location(s)
                        left = sum(1 for t in state.players[owner].tokens if t.location == loc) - sum(1 for e in pending if e.get("cube") == s)
                        if left > 0:
                            pending.append({"kind": "marketing", "source": s, "optional": True, "cube": s, "player": owner})
                    elif eff[0] == "unsupported":
                        raise NotImplementedError(eff[1])
    if explorer:
        new = [i for i in prog.EXPLORER_ICONS if own[i] and not before[i]]
        if card_key in EXPLORER_BUG and not played(state.config):          # BGA replays only (owner 2026-12-22): the Sea Turtle Tank pays for one new icon only (656606572 turn 27: Reptile and Sea Animal both new, one payment; 789679971 turn 26: Sea Animal alone, one payment)
            new = new[:1]
        if new and played(state.config):                   # a game played in the page: the Explorer's payment is an effect of its own (appeal and money in one button, as on BGA), taken with a click like every appeal gain
            pending.append({"kind": "gain", "source": "S262", "res": "appeal", "n": len(new), "also": {"money": 2 * len(new)}, "optional": False, "player": seat})
        else:
            g._gain(state, seat, appeal=len(new), money=2 * len(new), source="S262")
        if new and not played(state.config):               # (kept for the replay harness: BGA quirk, see docs/bga_quirks.md)
            if not hasattr(state, "explorer_paid"):
                state.explorer_paid = []
            state.explorer_paid.append({"seat": seat, "turn": state.turn, "icons": list(new)})
        if new and not played(state.config) and state.current_action is not None:
            state.current_action["late_appeal"] = state.current_action.get("late_appeal", 0) + len(new)      # (BGA logs the Explorer's gains after a Pilfering of the same animal: it does not count there, 739415597 turn 76)
    if state.players[seat].map_id == "BDW1":                  # Management Zoo: the second icon of a species pays a bonus
        from ark_nova.engine import map_rules
        pending += map_rules.species_effects(seat, before, total)
    return pending


# ---- the prompt `effects` --------------------------------------------------------------------------------------------------

def open_prompt(state, seat: int, pending: list, resume) -> None:
    from ark_nova.engine.state import Prompt
    state.prompt = Prompt(kind="effects", player=seat, args={"pending": pending, "resume": resume})


def extra_can_go_first(pending: list) -> bool:
    """The extra action may come before the pending effects when they are all end-of-action triggers (Clever, Boost, Mark, the Snap Sponsor's
    optional take) that wait for the end of the extra action (824357500 turn 80: Boosts and a Clever after an Association)."""
    return bool(pending) and all(e["kind"] in ("slot1", "boost", "mark") or (e["kind"] == "take" and e.get("source") == "S228") or e.get("cond") == "no_animals"
                                 for e in pending)


SHOWN_FIRST = ("adapt", "search_discard", "scavenge", "assertion")      # effects whose cards are hidden until a move of their own shows them (a game played in the page): that move cannot be taken back, the choice after it can


def _waits_for_reveal(state, e: dict) -> bool:
    return e["kind"] in SHOWN_FIRST and played(state.config) and not e.get("revealed")


def legal(state, p0) -> list:
    a = state.prompt.args
    out = []
    resume = a.get("resume") or {}
    if resume.get("kind") == "end" and resume.get("extra") and a["pending"]             and extra_can_go_first(a["pending"]):
        out.append(Action(state.prompt.player, "go_extra", {}))        # the extra action first, the Clever / Boost after it
    for i, e in enumerate(a["pending"]):
        k = e["kind"]
        p = state.players[e.get("player", p0.seat)]
        if _waits_for_reveal(state, e):                         # Adapt / Resistance, Horse Whisperer, Scavenging, Assertion: first the cards are shown (draw-like, cannot be taken back)
            out.append(Action(p.seat, "choose_effect", {"index": i, "reveal": True}))
            if e.get("optional"):
                out.append(Action(p.seat, "skip_effect", {"index": i}))
            continue
        if k == bonus_animal.KIND:                              # map T2: an animal of the hand is played at once (or not: the bonus is gone)
            out += bonus_animal.legal(state, e, i, p.seat) + [Action(p.seat, "skip_effect", {"index": i})]
            continue
        if k in bonuses.KINDS:
            out += bonuses.legal(state, e, i, p.seat)
            continue
        if k in project_effects.KINDS:
            mine = project_effects.legal(state, e, i, p.seat)
            out += mine
            if not mine:
                out.append(Action(p.seat, "skip_effect", {"index": i}))          # nothing to do (no animal to release, no aquarium with Reef Dwellers)
            continue
        if k in sponsor_extras.KINDS:
            out += sponsor_extras.legal(state, e, i, p.seat)
            if e.get("optional"):
                out.append(Action(p.seat, "skip_effect", {"index": i}))
            continue
        if k in animal_abilities.KINDS:
            mine = animal_abilities.legal(state, e, i, p.seat)
            out += mine
            if (e.get("optional") and not (k == "magnet" and played(state.config))) or not mine:          # (a Magnet, Sponsor / Sea Animal / Animal, is never optional in a game played in the page: owner 2026-12-10)
                out.append(Action(p.seat, "skip_effect", {"index": i}))
            continue
        if k == "build":
            start = len(out)
            for t in e.get("types", [e["type"]]):
                for x, y, r in build_options(state, p.seat, t, e["rules"]):
                    out.append(Action(p.seat, "place_building", {"type": t, "x": x, "y": y, "rotation": r, **({"move": True} if e["rules"].get("reposition") else {})}))      # (BDW2's crane: `move` tells the move of an enclosure from a new building)
            if not any(a.kind == "place_building" and a.player == p.seat for a in out[start:]) \
                    and not (played(state.config) and not e.get("optional") and str(e.get("source", "")).startswith("S") and not e["rules"].get("reposition") and not e.get("placeback")):
                out.append(Action(p.seat, "skip_effect", {"index": i}))      # (found by self-play: no placement for a non-optional building left the player with no move; a game played in the page
                                                                             #  never skips a sponsor's building: it cannot be played without one, engine/order.py)
        elif k == "take":
            if e.get("snap"):                              # Snapping: any card of the display (Waza Small Animal Program: a small animal)
                start = len(out)
                out += [Action(p.seat, "take_cards", {"mode": "snap", "card": c}) for c in dict.fromkeys(state.display)
                        if c and (not e.get("small") or _small_animal(c))]
                if None in state.display and _second_snap(state, e):        # Snapping 2: the player may refill the display before the second snap (and at no other time)
                    out.append(Action(p.seat, "choose_effect", {"index": i, "refill": True}))
                if len(out) == start:                      # Snapping is never optional, whatever gives it (an animal's Snapping 1 / 2, a project's or the notepad's bonus, the bonus with the
                    out.append(Action(p.seat, "skip_effect", {"index": i}))          # bigger hand, Waza Small Animal Program; owner 2026-12-10): passed only when nothing can be snapped (no card, or
                                                                                     # no small animal for Waza, and no gap to refill; found by self-play: the player had no move at all)
                continue
            if (state.main_deck or state.main_discard) and not venom.blocked(state, p.seat):      # (an empty draw pile is reshuffled from the discard pile)
                out.append(Action(p.seat, "take_cards", {"mode": "deck", "count": 1}))
            for c in state.display[:cards_action.reputation_range(p.reputation)]:
                if c:
                    out.append(Action(p.seat, "take_cards", {"mode": "range", "card": c}))
        elif k == "reveal" and e.get("cond") == "no_animals" and any(c.startswith("A") for c in p.hand):
            out.append(Action(p.seat, "skip_effect", {"index": i}))            # Hunter Animals: only when the hand holds no animal when the effect is resolved
            continue
        elif k == "reveal" and venom.blocked(state, p.seat):
            out.append(Action(p.seat, "skip_effect", {"index": i}))            # drawing cards is not allowed before Venom is paid
            continue
        elif k == "reveal" and (state.config.confirm_turns or state.config.reveal_first) and not e.get("revealed"):
            out.append(Action(p.seat, "choose_effect", {"index": i, "reveal": True}))       # (live play, forks, the sandbox: the cards are revealed first, which cannot be taken back; the choice among them can)
            if e.get("optional"):
                out.append(Action(p.seat, "skip_effect", {"index": i}))
            continue
        elif k == "reveal":
            _refresh_reveal(state, p.seat, e)
            if not e.get("revealed") and animal_abilities.reveal_helps_marketing(state, p.seat, e):
                out.append(Action(p.seat, "choose_effect", {"index": i, "reveal": True}))       # (a Marketing may play one of the revealed sponsors first)
            top = peek_main_deck(state, e["x"])                     # (the draw pile is reshuffled from the discard pile when the cards are revealed: the options are those of the cards that will be on top)
            opts = [c for c in top if _reveal_ok(e, c)]
            if e.get("n", 1) > 1:                                   # Perception 4: 4 cards are drawn, 2 are kept
                out += [Action(p.seat, "choose_effect", {"index": i, "keep": sorted(c)}) for c in sorted(set(combinations(sorted(opts), e["n"])))]
                continue
            for c in dict.fromkeys(opts):
                out.append(Action(p.seat, "choose_effect", {"index": i, "keep": c}))
            if not opts:
                out.append(Action(p.seat, "choose_effect", {"index": i, "keep": None}))
        elif k == "donation":
            from ark_nova.engine import association
            if association.donation_cost(state, p) <= p.money:
                out.append(Action(p.seat, "choose_effect", {"index": i, "donate": True}))
        elif k == "sell":
            hand = sorted(p.hand)
            for n in range(1, e["max"] + 1):
                for c in sorted(set(combinations(hand, n))):
                    out.append(Action(p.seat, "choose_effect", {"index": i, "cards": list(c)}))
        elif k == "pouch":
            for c in sorted(set(p.hand)):
                out.append(Action(p.seat, "choose_effect", {"index": i, "card": c}))
        elif k == "slot1":
            if e.get("cost", 0) <= p.money:                      # Clever cards of level I: 2 money
                for c in p.action_cards:
                    out.append(Action(p.seat, "choose_effect", {"index": i, "type": c.type}))
        elif k == "search_discard":
            for c in sorted(set(state.main_discard)):
                if _is_pet(c):
                    out.append(Action(p.seat, "choose_effect", {"index": i, "card": c}))
        if e.get("optional") or (k == "search_discard" and not any(_is_pet(c) for c in state.main_discard)):          # (Horse Whisperer with no Petting Zoo animal in the discard pile: nothing to take)
            out.append(Action(p.seat, "skip_effect", {"index": i}))
    return out


def _small_animal(key: str) -> bool:
    return key.startswith("A") and sponsor_extras.size_class(data.cards_by_key()[key]) == "small"


def _refresh_reveal(state, seat: int, e: dict) -> None:
    """A reveal whose number counts icons (Scuba Dive X) is counted when its cards are revealed, not when the animal is played."""
    if e.get("icons") and not e.get("revealed"):
        from ark_nova.engine.icons import icon_counts
        counts = icon_counts(state, e.get("player", seat))
        e["x"] = sum(counts[n] for n in e["icons"])
    elif e.get("per_icon") and not e.get("revealed"):
        from ark_nova.engine.icons import icon_counts
        e["x"] = max(e["x"], icon_counts(state, e.get("player", seat))[e["per_icon"]] // e["every"])


def _reveal_ok(e, card: str) -> bool:
    if e["filter"] == "animal":
        return card.startswith("A")
    if e["filter"] == "sponsor":
        return card.startswith("S")
    return True


def _find(state, kind: str, match=None) -> int:
    hits = [i for i, e in enumerate(state.prompt.args["pending"]) if e["kind"] == kind and (match is None or match(e))]
    if not hits:
        raise IllegalEffect(f"no matching pending {kind} effect")
    return next((i for i in hits if state.prompt.args["pending"][i].get("focus")), hits[0])          # (a building's placement bonuses come first: `focus`)


def _done(state, i: int) -> None:
    a = state.prompt.args
    seat = a["pending"][i].get("player", state.prompt.player)
    gone = a["pending"].pop(i)
    if gone.get("xor") and not gone.get("skipped"):                  # one of several alternatives was taken: the others are gone
        a["pending"][:] = [e for e in a["pending"] if e.get("xor") != gone["xor"]]
    if any(e.get("source") == "map13" and e.get("area") for e in a["pending"]):          # map 13: an area that is no longer covered (a Cut Down) pays nothing any more
        from ark_nova.engine import map_rules
        a["pending"][:] = [e for e in a["pending"] if not (e.get("source") == "map13" and e.get("area")
                                                           and e["area"] not in map_rules.quarters_done(state.players[e.get("player", state.prompt.player)]))]
    if not a["pending"]:
        _g()._resume_after_effects(state)
    # (break income: the refill between the two players' incomes is breaks.run step "income2"; the incomes no longer share one prompt. The refill that was here, when one
    # player's effects ran out, also fired on the other player's scoring-card discard in the middle of the first income: 715122906 turn 52)


def resolve_build(state, action: Action) -> None:
    g = _g()
    p = state.players[action.player]
    t, x, y, k = action.args["type"], int(action.args["x"]), int(action.args["y"]), int(action.args["rotation"])
    def fits(e):
        return (t in e.get("types", [e["type"]]) and e.get("player", p.seat) == p.seat and bool(e["rules"].get("reposition")) == bool(action.args.get("move"))
                and (x, y, k) in build_options(state, p.seat, t, e["rules"]))

    try:                                            # a building that was picked up (Reconstruction) goes back before a new one is built
        want = action.args.get("placeback")               # (the replay names the building that goes back: its place before it was picked up, 835139386 turn 53)
        try:
            i = _find(state, "build", lambda e: bool(e.get("placeback")) and fits(e) and (want is None or list(e["placeback"].get("from") or want) == list(want)))
        except IllegalEffect:
            i = _find(state, "build", lambda e: bool(e.get("placeback")) and fits(e))
    except IllegalEffect:                           # the most specific effect first (a kiosk-only trigger before Posturing's kiosk or pavilion)
        i = min((j for j, e in enumerate(state.prompt.args["pending"]) if e["kind"] == "build" and fits(e)),
                key=lambda j: (not state.prompt.args["pending"][j].get("focus"), len(state.prompt.args["pending"][j].get("types", [1]))), default=None)          # (a placement bonus's building first: `focus`)
        if i is None:
            raise IllegalEffect("no matching pending build effect")
    e = state.prompt.args["pending"][i]
    if e["rules"].get("reposition"):                # BDW2 (the crane): the enclosure moves, it keeps its animal
        b = next(b for b in p.buildings if [b.x, b.y] == list(e["rules"]["reposition"]))
        g.reposition_building(state, p.seat, b, x, y, k)
        _done(state, i)
        return
    if e.get("placeback"):                          # Reconstruction: a building that was picked up goes back on the map (no bonuses)
        from ark_nova.engine.state import Building
        pb = e["placeback"]
        from ark_nova.engine import map_rules
        areas_before = map_rules.quarters_done(p)
        fee = map_rules.terrain_fee(p, t, build_action.footprint(t, x, y, k))              # BDW3: the new location is paid for like any other
        if fee:
            g._pay(state, p, fee, "buildings")
        from ark_nova.engine.state import upgrade_building
        old = upgrade_building({"type": t, **{x_: pb[x_] for x_ in ("animal", "animals", "cubes", "occupied") if x_ in pb}})      # (an effect saved before 2026-11-25 carries the old fields)
        p.buildings.append(Building(id=pb["id"], type=t, x=x, y=y, rotation=k, occupied=bool(old.get("occupied")), cubes=int(old.get("cubes") or 0)))
        p.flags.setdefault("built_now", []).append(pb["id"])
        g.hydrologist_geologist(state, p.seat, build_action.footprint(t, x, y, k))          # (the building that is put back pays the Hydrologist / Geologist again)
        for name in sorted(map_rules.quarters_done(p) - areas_before):          # map 13: an area that is covered again pays its bonus again
            map_rules.quarter_bonus(state, p.seat, name)
        _done(state, i)
        return
    g._put_building(state, p.seat, t, x, y, k, double=e["double"])
    if e.get("map_space") and t == "size-2":
        gamestats.count(state, p.seat, "free_twos")
    _done(state, i)


def resolve_take(state, action: Action) -> None:
    p = state.players[action.player]
    mode = action.args["mode"]
    i = _find(state, "take", lambda e: bool(e.get("snap")) == (mode == "snap") and e.get("player", p.seat) == p.seat
              and (not e.get("small") or _small_animal(action.args.get("card", ""))))
    map_space = bool(state.prompt.args["pending"][i].get("map_space"))      # (a card of the notepad's bonus: BGA's "map bonus space")
    if mode == "snap":
        card = action.args["card"]
        if card not in state.display:
            raise IllegalEffect("that card is not in the display")
        state.display[state.display.index(card)] = None
        marks.taken(state, card)
        p.hand.append(card)
        gamestats.count(state, p.seat, "snapped")
        if map_space:
            gamestats.count(state, p.seat, "project_snaps")
    elif mode == "deck":
        ensure_main_deck(state, 1)
        if not state.main_deck:
            raise NotImplementedError("the draw pile and the discard pile together hold fewer cards than this needs (the discard pile is reshuffled into the draw pile, but both are nearly empty): drawing fewer cards is not implemented")
        venom.settle(state, p.seat)
        p.hand.append(state.main_deck.pop(0))
        if map_space:
            gamestats.count(state, p.seat, "bonus_draws")
    elif mode == "range":
        card = action.args["card"]
        if card not in state.display[:cards_action.reputation_range(p.reputation)]:
            raise IllegalEffect("that card is not within the reputation range")
        state.display[state.display.index(card)] = None
        marks.taken(state, card)
        p.hand.append(card)
        gamestats.count(state, p.seat, "from_range")
        if map_space:
            gamestats.count(state, p.seat, "bonus_draws")
    else:
        raise IllegalEffect(f"unknown mode {mode!r}")
    recorder.mark(state, "take")  # (fork / sandbox: a board per log line, recorder.py)
    _done(state, i)


def _second_snap(state, e: dict) -> bool:
    """`e` is the second snap of a Snapping 2 animal (its first one is resolved or skipped)."""
    if not e.get("pair"):
        return False
    return sum(1 for x in state.prompt.args["pending"] if x.get("kind") == "take" and x.get("pair") and x.get("source") == e.get("source")) == 1


def resolve_choice(state, action: Action) -> None:
    g = _g()
    p = state.players[action.player]
    i = int(action.args["index"])
    if not 0 <= i < len(state.prompt.args["pending"]):
        raise IllegalEffect("no such pending effect")
    e = state.prompt.args["pending"][i]
    k = e["kind"]
    if (animal_abilities.pilfer_owner(state, e) if k == "pilfer" else e.get("player", state.prompt.player)) != action.player:
        raise IllegalEffect("this effect belongs to the other player")
    if k in SHOWN_FIRST and played(state.config):
        if action.args.get("reveal"):
            if e.get("revealed"):
                raise IllegalEffect("the cards of this effect are already shown")
            if k == "scavenge" and "cards" not in e:
                e["cards"] = animal_abilities.take_discard(state, min(int(e.get("x", 0)), len(state.main_discard)))
                e["optional"] = not e["cards"]
            e["revealed"] = True
            return
        if not e.get("revealed"):
            raise IllegalEffect("the cards of this effect are shown first")
    if action.args.get("refill"):                       # only between the snaps of Snapping 2 (owner 2026-11-19: the display is never refilled on demand otherwise; gaps stay until the end of the turn)
        if not (k == "take" and e.get("snap") and None in state.display and _second_snap(state, e)):
            raise IllegalEffect("the display can only be refilled between two snaps")
        _g()._refill_display(state)
        return
    if k in bonuses.KINDS:
        bonuses.resolve(state, action, e, i)
        return
    if k in project_effects.KINDS:
        project_effects.resolve(state, action, e, i)
        return
    if k in sponsor_extras.KINDS:
        sponsor_extras.resolve(state, action, e, i)
        return
    if k in animal_abilities.KINDS:
        animal_abilities.resolve(state, action, e, i)
        return
    if k == "reveal":
        _refresh_reveal(state, action.player, e)
        ensure_main_deck(state, e["x"])
        if action.args.get("reveal"):
            e["revealed"] = True
            return
        if len(state.main_deck) < e["x"]:
            raise NotImplementedError("the draw pile and the discard pile together hold fewer cards than this needs (the discard pile is reshuffled into the draw pile, but both are nearly empty): drawing fewer cards is not implemented")
        top = state.main_deck[:e["x"]]
        keep = action.args.get("keep")
        options = [c for c in top if _reveal_ok(e, c)]
        if e.get("n", 1) > 1:
            keep_list = list(keep or [])
            if len(keep_list) != e["n"] or any(keep_list.count(c) > top.count(c) for c in keep_list):
                raise IllegalEffect("keep the right number of the revealed cards")
            venom.settle(state, p.seat)
            del state.main_deck[:e["x"]]
            for c in keep_list:
                top.remove(c)
                p.hand.append(c)
            state.main_discard.extend(top)
            _done(state, i)
            return
        if (keep is None and options) or (keep is not None and keep not in options):
            raise IllegalEffect("keep one of the revealed cards of the right kind")
        venom.settle(state, p.seat)
        del state.main_deck[:e["x"]]
        if keep is not None:
            top.remove(keep)
            p.hand.append(keep)
        state.main_discard.extend(top)
    elif k == "donation":
        from ark_nova.engine import association
        association.make_donation(state, p)
    elif k == "sell":
        cards = list(action.args["cards"])
        if not 1 <= len(cards) <= e["max"] or any(cards.count(c) > p.hand.count(c) for c in cards):
            raise IllegalEffect("cannot sell those cards")
        for c in cards:
            p.hand.remove(c)
        state.main_discard.extend(cards)
        g._gain(state, p.seat, money=prog.sell_price(len(cards)))
        gamestats.not_income(state, p.seat, prog.sell_price(len(cards)))
    elif k == "pouch":
        c = action.args["card"]
        if c not in p.hand:
            raise IllegalEffect("that card is not in hand")
        p.hand.remove(c)
        if e["source"] == "map":
            p.pouched.append(c)                         # (a Pouch bonus of the map: the card goes under the zoo map)
            gamestats.map_count(state, p.seat, "pouched")
        else:
            p.under.setdefault(e["source"], []).append(c)
        g._gain(state, p.seat, appeal=prog.POUCH_APPEAL, source=e["source"])
    elif k == "slot1":
        if e.get("cost", 0) > p.money:
            raise IllegalEffect("not enough money")
        g._gain(state, p.seat, money=-e.get("cost", 0))
        t = action.args["type"]
        j = next((j for j, c in enumerate(p.action_cards) if c.type == t), None)
        if j is None:
            raise IllegalEffect("no such action card")
        p.action_cards = [p.action_cards[j]] + p.action_cards[:j] + p.action_cards[j + 1:]
        recorder.mark(state, "card_back")  # (fork / sandbox: a board per log line, recorder.py)
        gamestats.count(state, p.seat, "clever")
        if e.get("map_space"):
            gamestats.map_count(state, p.seat, "clever_map")
    elif k == "search_discard":
        c = action.args["card"]
        if c not in state.main_discard or not _is_pet(c):
            raise IllegalEffect("that card is not a Petting Zoo animal in the discard pile")
        state.main_discard.remove(c)
        p.hand.append(c)
    else:
        raise IllegalEffect(f"{k} effects are not resolved with choose_effect")
    _done(state, i)


def skip(state, action: Action) -> None:
    i = int(action.args["index"])
    if not 0 <= i < len(state.prompt.args["pending"]):
        raise IllegalEffect("no such pending effect")
    e = state.prompt.args["pending"][i]
    always = (e["kind"] == "take" and e.get("snap")) or (e["kind"] == "magnet" and played(state.config))          # (Snapping, and a Magnet in a game played in the page, are never optional: `legal`)
    if (always or not e.get("optional")) and e["kind"] not in bonuses.KINDS and not _nothing_to_do(state, e, i):
        raise IllegalEffect("this effect is mandatory")
    e["skipped"] = True
    if e["kind"] == "rep_bonus":                        # at 15 reputation: the point is not wasted but pays 1 appeal when the bonus is declined
        _g()._gain(state, state.prompt.args["pending"][i].get("player", state.prompt.player), appeal=1)
    _done(state, i)


def _nothing_to_do(state, e: dict, i: int) -> bool:
    """A mandatory animal ability effect without any legal choice can be skipped."""
    if e["kind"] == "mark":                              # a mark must be placed unless every animal of the display has one already (or there is none)
        from ark_nova.engine import marks
        return not marks.markable(state)
    if e["kind"] == "build":                             # no place for the building: nothing to do
        return not any(build_options(state, state.prompt.player, t, e["rules"]) for t in e.get("types", [e["type"]]))
    if e["kind"] == "search_discard":                    # Horse Whisperer with no Petting Zoo animal in the discard pile
        return not any(_is_pet(k) for k in state.main_discard)
    if e["kind"] in project_effects.KINDS:
        return not project_effects.legal(state, e, i, state.prompt.player)
    if e["kind"] == "take" and e.get("snap"):            # nothing to snap (and no refill before Snapping 2's second snap)
        p = state.players[e.get("player", state.prompt.player)]
        return not any((a.kind == "take_cards" and a.args.get("mode") == "snap") or (a.kind == "choose_effect" and a.args.get("index") == i and a.args.get("refill"))
                       for a in legal(state, p) if a.player == p.seat)
    return e["kind"] in animal_abilities.KINDS and not animal_abilities.legal(state, e, i, state.prompt.player)


def search_for_category(state, seat: int, category: str) -> None:
    """A category university: take the first card of that category from the deck (a search: the other cards keep their order)."""
    from ark_nova.engine.cards import search_deck
    tag = "seaAnimal" if category == "marine" else category
    found = search_deck(state.main_deck, ("tag", tag))
    if found:
        state.players[seat].hand.append(found)
        state.players[seat].uni_cards[category] = found                 # (the viewer shows it when the university is hovered)
        recorder.mark(state, "search")  # (a targeted draw: the board of its own line in the fork / sandbox / live play, so the card arrives with "draws ..." and the page plays the search, recorder.py)
