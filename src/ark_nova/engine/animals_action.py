"""The Animals action (rulebook p.11-13), standard action card (variant 0).

Level I plays 1 animal (2 with a strength of at least 5) from the hand; level II plays 1 (2 with a strength of at least 3), from the hand or
from the display within the reputation range (paying the folder number extra), and gains 1 reputation first at a strength of at least 5.
An animal needs: its conditions (icons, partner zoo, upgraded action, ...), its cost (the price minus 3 per continent icon of the animal
that a partner zoo covers) and an enclosure: an empty standard enclosure of at least its size next to enough water / rock spaces, or (if
the card allows it) room in a special enclosure. Then its printed appeal / reputation / conservation points and its ability are gained and
its icons are played into the zoo (triggers of the cards in play).

Animal abilities: only animals whose play is known are implemented (`data/animal_play_effects.json`, from `scripts/infer_animal_effects.py`:
what the logs show for every animal); the others raise NotImplementedError.
"""
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from ark_nova import data
from ark_nova.data.map_quirks import base_map_id
from ark_nova.engine import animal_abilities, bonuses, cards_action, cubes, gamestats, map_rules, marks, sponsor_extras, recorder
from ark_nova.engine.actions import Action
from ark_nova.engine.board import board_of, footprint_cells, neighbours
from ark_nova.engine.icons import icon_counts, requirement
from ark_nova.engine.state import GameState, played as played_here

CAPACITY = {"petting-zoo": 3, "reptile-house": 5, "large-bird-aviary": 5, "small-aquarium": 2, "large-aquarium": 5, "underwater-tunnel": 2}
SPECIAL_TYPES = {"Petting Zoo": ("petting-zoo",), "Reptile House": ("reptile-house",), "Large Bird Aviary": ("large-bird-aviary",),
                 "Aquarium": ("small-aquarium", "large-aquarium", "underwater-tunnel")}      # (the Underwater Tunnel of S279 takes sea animals, 2 markers)
CONTINENT_TAGS = {"africa": "Africa", "europe": "Europe", "asia": "Asia", "americas": "Americas", "australia": "Australia"}
_ICON = {"science": "Science", "primate": "Primate", "reptile": "Reptile", "bird": "Bird", "predator": "Predator", "herbivore": "Herbivore",
         "seaAnimal": "SeaAnimal", "americas": "Americas", "africa": "Africa", "europe": "Europe", "asia": "Asia", "australia": "Australia",
         "bear": "Bear", "pet": "Pet"}
PARTNER_DISCOUNT = 3
_EFFECTS = Path(data.__file__).with_name("animal_play_effects.json")


def _g():
    from ark_nova.engine import game
    return game


def _fx():
    from ark_nova.engine import effects
    return effects


@lru_cache(maxsize=None)
def play_effects() -> dict:
    return json.loads(_EFFECTS.read_text()) if _EFFECTS.exists() else {}


def card(key: str) -> dict:
    return data.cards_by_key()[key]


def live_level(p, a: dict) -> int:
    """The level of the Animals card now: an upgrade during the action (reputation track, conservation) counts at once."""
    return max(a["level"], max((c.level for c in p.action_cards if c.type == "animals"), default=0))


def max_animals(level: int, strength: int, variant: int = 0) -> int:
    return (1 if strength < 5 else 2) if level < 2 else (1 if strength < 3 else 2)


SUPPORTED_ABILITIES = ("Hunter", "Sunbathing", "Snapping 1", "Snapping 2", "Perception 4", "Clever", "Boost: Association", "Boost: Sponsors",
                       "Boost: Animal", "Boost: Card", "Boost: Building")
_BOOST_TYPE = {"Association": "association", "Sponsors": "sponsors", "Animal": "animals", "Card": "cards", "Building": "build"}


def abilities(key: str) -> list:
    return [(ab["keyword"]["name"], ab.get("value")) for ab in card(key).get("abilities") or []]


def supported(name: str) -> bool:
    return name in SUPPORTED_ABILITIES or animal_abilities.supported(name)


def implemented(key: str) -> bool:
    """Animals without an ability or with abilities implemented here, and those whose play the logs show to be a fixed gain."""
    return not unsupported_abilities(key)


def unsupported_abilities(key: str) -> list:
    return [name for name, _ in abilities(key) + reef_abilities(key) if not supported(name)]


def own_gain(key: str) -> dict:
    e = play_effects().get(key, {})
    return dict(e.get("gain", {})) if e.get("kind") == "fixed" else {}


def reef_abilities(key: str) -> list:
    """The Reef Dweller effect of a sea animal: it triggers whenever another animal is placed in the same aquarium."""
    c = card(key)
    if "reefDwellerEffect" not in c:
        return []
    return [(ab["keyword"]["name"], ab.get("value")) for ab in c["reefDwellerEffect"] or []]


def own_abilities(key: str, b) -> list:
    """What the animal does when it is played: its abilities, and in an aquarium also its own Reef Dweller effect (when that is not the very
    same effect as the ability: the two lists are identical for some cards)."""
    pairs = abilities(key)
    reef = reef_abilities(key)
    if b is not None and b.type in ("small-aquarium", "large-aquarium", "underwater-tunnel") and reef != pairs:
        pairs = pairs + reef
    return pairs


def aquarium_animals(state, seat: int) -> list:
    """The animals whose Reef Dweller effects trigger when an animal is placed in an aquarium: every Sea Animal card of the zoo (owner's ruling, 2026-11-25:
    no animal is tied to an enclosure, so where it was played does not matter). Animals rescued with the Rescue Station are not in `p.animals` and never trigger."""
    p = state.players[seat]
    return [k for k in p.animals if "seaAnimal" in (card(k).get("tags") or [])]


def reef_effects(state, key: str, b) -> list:
    """A Reef Dweller (a sea animal with a Reef Dweller effect) placed in an aquarium makes every other sea animal in the aquariums of the zoo trigger its Reef Dweller
    effect (confirmed by the user: 724827313 T68, a Cowfish in the small aquarium, the new animal in the large one). Sea animals without one (their effect is only an ability) neither trigger nor are triggered (checked on the logs)."""
    if b is None or b.type not in ("small-aquarium", "large-aquarium", "underwater-tunnel") or not reef_abilities(key):
        return []
    out = []
    seat = next(i for i, pl in enumerate(state.players) if b in pl.buildings)
    zoo = aquarium_animals(state, seat)
    for other in zoo:
        if other != key:
            pairs = reef_abilities(other)
            if any(not supported(n) for n, _ in pairs):
                raise NotImplementedError(f"the Reef Dweller effect of {other}: {[n for n, _ in pairs if not supported(n)]} (see ISSUES.md)")
            out += [{**x, "reef": True} for x in ability_effects(state, other, pairs)]          # (marked: the bar shows these as "reef icon: bonus")
    return out


def ability_effects(state, key: str, pairs=None) -> list:
    """Pending effects of the animal's abilities: Hunter X (reveal X, keep an animal), Perception X (reveal X, keep one), Sunbathing X
    (sell up to X cards), Snapping N (take N cards from the display, any)."""
    out = []
    for name, value in (abilities(key) if pairs is None else pairs):
        if name == "Hunter":
            out.append({"kind": "reveal", "source": key, "x": int(value), "filter": "animal", "optional": False})
        elif name.startswith("Perception"):
            out.append({"kind": "reveal", "source": key, "x": int(name.split()[1]), "filter": "any", "optional": False, "n": int(name.split()[1]) // 2})        # (Perception 4: draw 4, keep 2)
        elif name == "Sunbathing":
            out.append({"kind": "sell", "source": key, "max": int(value), "optional": True})
        elif name.startswith("Boost: "):        # the X action card goes to slot 1 or slot 5 at the end of the action (player's choice)
            state.current_action.setdefault("after", []).append({"kind": "boost", "type": _BOOST_TYPE[name[7:]], "source": key, "optional": True})
        elif name == "Clever":                  # any action card may go to slot 1 at the end of the action
            state.current_action.setdefault("after", []).append({"kind": "slot1", "source": key, "optional": True})
        elif name.startswith("Snapping"):
            n = int(name.split()[1])
            out += [{"kind": "take", "source": key, "snap": True, "optional": False, **({"pair": True} if n == 2 else {})} for _ in range(n)]      # (`pair`: Snapping 2, the display may be refilled between its two snaps; the snap must be taken, owner 2026-12-10)
        elif animal_abilities.supported(name):
            out += animal_abilities.effects_for(state, state.current_action["seat"], key, name, value)
    return out


def is_small(c: dict) -> bool:
    return c["size"] <= 2


def is_large(c: dict) -> bool:
    return c["size"] >= 4


def cost(state: GameState, seat: int, key: str, folder: int = 0, bonus: dict | None = None) -> int:
    """The price of the animal; the folder number of a display card is added before the discounts (BGA: 671385258 turn 42, a 4-money Stoat in folder 4 cost 2 with 6 of discounts)."""
    p = state.players[seat]
    c = card(key)
    mine = Counter(t.type.split("-", 1)[1].lower() for t in p.tokens if t.type.startswith("partner-"))
    price = c["price"] + folder - PARTNER_DISCOUNT * sum(mine[tag] for tag in c.get("tags", []) if tag in CONTINENT_TAGS)
    if "S229" in p.sponsors and is_small(c):                 # Expert in Small Animals
        price -= 3
    if "S230" in p.sponsors and is_large(c):                 # Expert in Large Animals
        price -= 4
    a = state.prompt.args if state.prompt is not None and state.prompt.kind == "animals_play" else {}
    if a.get("variant") == 3 and a.get("level") == 1 and not a.get("played"):     # Discount Animals, level I: the first animal costs 2 less
        price -= 2
    if bonus is not None and bonus["type"] == "play-animal-discount":              # map T2: the placement bonus that plays it (engine/bonus_animal.py)
        price -= bonus["n"]
    return max(0, price)


OVERSIZE_DISCOUNT = 5                                     # BDW4 (Vast Valley): an animal placed in an oversized standard enclosure costs 5 less


def oversize_discount(state: GameState, seat: int, key: str, b) -> int:
    """BDW4: the discount for placing the animal in the standard enclosure `b` when that enclosure is larger than the animal needs (its capacity counts: the border space of the blue notepad space)."""
    p = state.players[seat]
    if p.map_id != "BDW4" or b is None or not b.type.startswith("size-"):
        return 0
    return OVERSIZE_DISCOUNT if effective_size(p, b, board_of(p)) > card(key)["size"] else 0


def price_in(state: GameState, seat: int, key: str, folder: int, b) -> int:
    """The price of the animal in the enclosure `b` (None: not known yet / no enclosure)."""
    return max(0, cost(state, seat, key, folder) - oversize_discount(state, seat, key, b))


def waza_allows(p, c: dict) -> bool:
    """Waza Special Assignment (S227): the kind that was not chosen (small 1-2 / large 4-5) can no longer be played."""
    chosen = p.flags.get("waza")
    cls = sponsor_extras.size_class(c)
    return not chosen or cls is None or cls == ("small" if chosen == sponsor_extras.WAZA_SMALL else "large")


def failed_conditions(state: GameState, seat: int, key: str, level: int) -> list:
    """The conditions of the animal that the zoo does not meet (a missing icon counts once per missing icon)."""
    p = state.players[seat]
    icons = icon_counts(state, seat)
    failed = []
    for req, n in Counter(card(key).get("requirements", [])).items():
        if req == "animalsII":
            missing = 0 if level >= 2 else 1
        elif req == "university":
            missing = 0 if any(t.location.startswith("university_") for t in p.tokens) else 1
        elif req == "Partner Zoo":      # a partner zoo (of any continent) or a university, checked on the logs
            tags = {x for x in card(key).get("tags", []) if x in CONTINENT_TAGS}
            missing = 0 if any(t.type.startswith("partner-") and t.type.split("-", 1)[1].lower() in tags for t in p.tokens) else 1      # (the partner zoo of one of the animal's continents, given by the user; plays without it use Ignore Animals, the map 6 / 6a Research Institute, the token ...)
        elif req.startswith("reputation_"):                    # (Compass Jellyfish: reputation 3)
            missing = 0 if p.reputation >= int(req.split("_")[1]) else 1
        elif req in _ICON:
            missing = max(0, n - icons[_ICON[req]])
        else:
            continue
        failed += [req] * missing
    return failed


def conditions_met(state: GameState, seat: int, key: str, level: int, bonus: dict | None = None) -> bool:
    """Camouflage: an animal played after it in the same action may ignore one of its conditions (one missing icon or other condition)."""
    if not waza_allows(state.players[seat], card(key)):
        return False
    failed = failed_conditions(state, seat, key, level)
    token = any(t.type == "bonus-ignore-conditions" for t in state.players[seat].tokens)       # (the rock / water of the enclosure still counts)
    left = len(failed) - len(credits(state, seat, key, bonus))          # (the credits add up: Camouflage and the Research Institute ignore 2 icons, 831125835 T63)
    return left <= 0 or (token and left <= TOKEN_IGNORES)          # (the token ignores up to 3 of what the credits leave)


TOKEN_IGNORES = 3                                                  # the "Ignore 3" bonus token ignores up to 3 conditions of one animal


def token_need(state: GameState, seat: int, key: str, level: int, bonus: dict | None = None) -> int:
    """How many conditions only the Ignore 3 token covers when the animal is played now (0: it is not spent)."""
    return max(0, len(failed_conditions(state, seat, key, level)) - len(credits(state, seat, key, bonus)))


def credits(state: GameState, seat: int, key: str, bonus: dict | None = None) -> list:
    """What ignores one condition of the animal each: map T2's placement bonus that plays it (`bonus`), Ignore Animals, the Research Institute, the Waza Large Animal Program, Camouflage (in this order of use)."""
    p = state.players[seat]
    return ([c for c, on in (("map_bonus", bonus is not None and bonus["type"] == "play-animal-ignore"), ("ignore", ignore_credit(state)), ("institute", institute_connected(p)),
                              ("waza", "S263" in p.sponsors and sponsor_extras.size_class(card(key)) == "large"),
                              ("camouflage", bool(state.current_action and state.current_action.get("camouflage")))) if on])


def institute_connected(p) -> bool:
    """Maps 6 / 6a: while the Research Institute is connected (a building on its space (0, 11)) each animal played ignores 1 condition."""
    from ark_nova.engine.build_action import footprint, knows_shape
    return base_map_id(p.map_id) in ("6", "6a") and any((0, 11) in footprint(b.type, b.x, b.y, b.rotation) for b in p.buildings if knows_shape(b.type))


def ignore_credit(state) -> bool:
    """Ignore Animals: when the strength allows 2 animals the player may choose, before playing any, to play only 1 and ignore 1 of its conditions."""
    a = state.prompt.args if state.prompt is not None and state.prompt.kind == "animals_play" else {}
    return bool(a.get("single")) and not a["played"]


def can_single(a) -> bool:
    return a.get("variant") == 1 and max_animals(a["level"], a["strength"]) == 2 and not a["played"] and not a.get("single")


def action_args(state: GameState):
    """The arguments of the Animals action under way (its prompt, or the start effects before it: the reputation of level II at strength 5), None outside one."""
    pr = state.prompt
    if pr is None:
        return None
    if pr.kind == "animals_play":
        return pr.args
    resume = pr.args.get("resume") or {} if pr.kind == "effects" else {}
    return resume.get("args") if resume.get("kind") == "prompt" and resume.get("prompt_kind") == "animals_play" else None


def can_play_any(state: GameState, seat: int) -> bool:
    """Whether an animal can be played in the Animals action under way, as the hand, the display, the money and the zoo are now (an animal already played: True).
    The Animals action must play an animal (owner 2026-12-10, BGA's rule): with Ignore Animals the single-animal choice (ignore 1 condition) counts too."""
    import copy
    from ark_nova.engine.state import Prompt
    a = action_args(state)
    if a is None or a.get("played"):
        return True
    s2 = copy.deepcopy(state)
    s2.prompt = Prompt(kind="animals_play", player=seat, args=copy.deepcopy(a))
    if any(x.kind == "play_animal" for x in legal(s2, s2.players[seat])):
        return True
    if can_single(s2.prompt.args):
        s2.prompt.args["single"] = True
        return any(x.kind == "play_animal" for x in legal(s2, s2.players[seat]))
    return False


def choose_single(state: GameState, action: Action) -> None:
    a = state.prompt.args
    if not can_single(a):
        raise _fx().IllegalEffect("no single animal choice now")
    a["single"] = True


def effective_size(p, b, bd) -> int:
    """Expansion Area (S272): 3-space enclosures on at least 1 border space count as 5-space enclosures."""
    from ark_nova.engine.build_action import footprint
    n = int(b.type[5:])
    cells = footprint(b.type, b.x, b.y, b.rotation)
    if n == 3 and "S272" in p.sponsors and any(c in bd.border for c in cells):
        n = 5
    if base_map_id(p.map_id) in ("2", "2a") and any(g in neighbours(c) for c in cells for g in _gates(p.map_id)):       # maps 2 / 2a: each standard enclosure next to the gate has +2 capacity (the logs show it on both)
        n += 2
    if map_rules.border_capacity(p) and any(c in bd.border for c in cells):          # BDW4 (Vast Valley): with the blue space unlocked every standard enclosure on the border holds one more
        n += 1
    return n


def _gates(map_id: str) -> list:
    return [(s["x"], s["y"]) for s in data.map_by_id(map_id)["geometry"]["special_hexes"] if s["kind"] == "gate"]


def _around(bd, cells) -> set:
    return {n for c in cells for n in neighbours(c) if n not in cells}


def flock_free(state: GameState, seat: int, key: str) -> bool:
    """Flock Animal X: the animal needs no enclosure when the zoo has a herbivore of at least size X (the ability belongs to the animal, not to an enclosure)."""
    from ark_nova.engine import build_action
    p = state.players[seat]
    for name, value in abilities(key):
        if name == "Flock Animal" and any("herbivore" in card(o).get("tags", []) and (card(o).get("size") or 0) >= int(value) for o in list(p.animals) + list(p.rescued)):
            return True        # (owner's ruling, 2026-11-25: a Herbivore whose CARD size is X or more, rescued ones included; no enclosure is looked at)
    return False


def hosts(state: GameState, seat: int, key: str, occupied: bool = False) -> list:
    """[(building, satisfies the water / rock requirements)] of the enclosures that fit the animal: the empty ones (to play it), or the occupied
    ones (to release it: the flipped enclosure is not tied to an animal)."""
    from ark_nova.engine.build_action import footprint, knows_shape
    p = state.players[seat]
    c = card(key)
    bd = board_of(p)
    overbuild = "S219" in p.sponsors                          # Diversity Researcher ignores water and rock requirements
    out = []

    covered = {c for b in p.buildings if knows_shape(b.type) and b.type != "underwater-tunnel" for c in footprint(b.type, b.x, b.y, b.rotation)}      # a rock / water hex under a building (Terrain Build) no longer counts; the water under a tunnel still does

    def near_ok(b) -> bool:
        cells = footprint(b.type, b.x, b.y, b.rotation)
        around = _around(bd, set(cells)) - covered
        own_water = sum(bd.terrain.get(n) == "water" for n in cells) if b.type == "underwater-tunnel" else 0         # (the tunnel is built on water: its own spaces count)
        return overbuild or (sum(bd.terrain.get(n) == "water" for n in around) + own_water >= requirement(key, "water", state.config.marine_worlds)
                             and sum(bd.terrain.get(n) == "rock" for n in around) >= requirement(key, "rock", state.config.marine_worlds))

    if c.get("canBeInStandardEnclosure") is not False:
        for b in p.buildings:
            if b.type.startswith("size-") and b.occupied == occupied and effective_size(p, b, bd) >= c["size"]:
                out.append((b, near_ok(b)))
    from ark_nova.engine import cubes
    for spec in c.get("specialEnclosures") or []:
        pool = spec["type"] == "Aquarium"                                   # the aquariums of a zoo share their spaces: an animal's cubes may lie in several
        aq = [b for b in p.buildings if b.type in SPECIAL_TYPES["Aquarium"]] if pool else []
        free = sum(CAPACITY[b.type] for b in aq) - sum(cubes.used(p, b) for b in aq)
        if pool and not occupied and played_here(state.config):
            free = sum(cubes.free(b) for b in aq if near_ok(b))             # (every aquarium that takes a cube of the animal has the rock / water it asks for)
        held = sum(cubes.used(p, b) for b in aq)
        for t in SPECIAL_TYPES.get(spec["type"], ()):
            for b in p.buildings:
                # (owner, 2026-11-22 / 25: no animal is tied to an enclosure; a special enclosure holds cubes. A release can empty it when it holds the animal's
                # cubes (the aquariums' together: any aquarium with cubes when they hold enough), it has room when its free spaces (the aquariums' together) cover them)
                if b.type != t:
                    continue
                if occupied:
                    ok = (cubes.used(p, b) > 0 and held >= spec["size"]) if pool else cubes.used(p, b) >= max(1, spec["size"])
                else:
                    ok = free >= spec["size"] if pool else CAPACITY[t] - cubes.used(p, b) >= spec["size"]
                if ok:
                    out.append((b, near_ok(b)))
    return out


def enclosure_options(state: GameState, seat: int, key: str) -> list:
    """[(x, y)] anchors of the buildings the animal can go to."""
    return [(b.x, b.y) for b, ok in hosts(state, seat, key) if ok]


def _special_size(animal_key: str) -> int:
    return max((s["size"] for s in card(animal_key).get("specialEnclosures") or []), default=1)


def _cost_ok(state: GameState, seat: int, key: str, from_display: bool, folder: int) -> bool:
    p = state.players[seat]
    if p.map_id == "BDW4":                                    # the discount depends on the enclosure: the cheapest place decides
        return any(price_in(state, seat, key, folder if from_display else 0, b) <= p.money for b, ok in hosts(state, seat, key) if ok)             or cost(state, seat, key, folder if from_display else 0) <= p.money
    return cost(state, seat, key, folder if from_display else 0) <= p.money


def playable(state: GameState, seat: int, level: int) -> list:
    """(card key, from_display, folder) that can be played now."""
    p = state.players[seat]
    out = []
    for k in sorted(set(p.hand)):
        if k.startswith("A") and conditions_met(state, seat, k, level) and _cost_ok(state, seat, k, False, 0) \
                and (enclosure_options(state, seat, k) or flock_free(state, seat, k)):
            out.append((k, False, 0))
    if level >= 2:
        for folder, k in enumerate(state.display[:cards_action.reputation_range(p.reputation)], start=1):
            if k and k.startswith("A") and conditions_met(state, seat, k, level) and _cost_ok(state, seat, k, True, folder) \
                    and (enclosure_options(state, seat, k) or flock_free(state, seat, k)):
                out.append((k, True, folder))
    return out


# ---- the action ------------------------------------------------------------------------------------------------------------------

def open_action(state: GameState, seat: int, level: int, strength: int, variant: int = 0) -> None:
    from ark_nova.engine.state import Prompt
    if level >= 2 and strength >= 5:
        _g()._gain(state, seat, reputation=1)                 # at the very beginning, so that the reputation range is already higher
    args = {"level": level, "strength": strength, "played": [], "variant": variant}
    if variant == 4:                                          # Mark Animals: a mark at the end of the action
        state.current_action.setdefault("after", []).append({"kind": "mark", "source": "animals4", "optional": False})
    from ark_nova.engine import bonuses, effects
    pending = bonuses.drain(state)                            # the reputation of the strength 5 bonus may have reached a track bonus (upgrade ...): resolved first
    if pending:
        effects.open_prompt(state, seat, pending, {"kind": "prompt", "prompt_kind": "animals_play", "args": args})
    else:
        state.prompt = Prompt(kind="animals_play", player=seat, args=args)


def small_extra(p, a) -> bool:
    """Waza Small Animal Program (S228): when only small animals were played, one more small animal from the hand may follow."""
    return ("S228" in p.sponsors and bool(a["played"]) and len(a["played"]) == max_animals(live_level(p, a), a["strength"])
            and all(sponsor_extras.size_class(card(k)) == "small" for k in a["played"]))


def _fits_money(state: GameState, p, key: str, from_display: bool, folder: int, x: int, y: int) -> bool:
    """BDW4: whether the player can pay for the animal in the enclosure at (x, y) (the discount depends on the enclosure)."""
    b = next(b for b in p.buildings if (b.x, b.y) == (x, y))
    return price_in(state, p.seat, key, folder if from_display else 0, b) <= p.money


def _turns():
    from ark_nova.engine import turns
    return turns


def legal(state: GameState, p) -> list:
    a = state.prompt.args
    acts = []
    extra = small_extra(p, a)
    if can_single(a):                                       # Ignore Animals: the choice has to be made before the first animal is played
        acts.append(Action(p.seat, "animals_single", {}))
    if (len(a["played"]) < (1 if a.get("single") else max_animals(live_level(p, a), a["strength"])) and not a.get("capped")) or extra:
        for k, d, folder in playable(state, p.seat, live_level(p, a)):
            if extra and (d or sponsor_extras.size_class(card(k)) != "small"):
                continue
            for x, y in enclosure_options(state, p.seat, k):
                if p.map_id == "BDW4" and not _fits_money(state, p, k, d, folder, x, y):
                    continue
                acts.append(Action(p.seat, "play_animal", {"card": k, "from_display": d, "x": x, "y": y}))
            if flock_free(state, p.seat, k):                      # Flock Animal: no enclosure is flipped
                acts.append(Action(p.seat, "play_animal", {"card": k, "from_display": d, "flock": True}))
        for k in sorted(set(p.stored)):                          # map 11: an animal of the storage is played directly (the price is the same)
            if k.startswith("A") and conditions_met(state, p.seat, k, live_level(p, a)) and _cost_ok(state, p.seat, k, False, 0):
                acts += [Action(p.seat, "play_animal", {"card": k, "from_display": False, "x": x, "y": y, "stored": True}) for x, y in enclosure_options(state, p.seat, k)
                         if p.map_id != "BDW4" or _fits_money(state, p, k, False, 0, x, y)]
                if flock_free(state, p.seat, k):
                    acts.append(Action(p.seat, "play_animal", {"card": k, "from_display": False, "flock": True, "stored": True}))
    if a["played"] or (not acts and (not played_here(state.config) or not _turns().rewind_actions(state))):          # (with no animal that can be played the player can only end the action: found by self-play; in a game played in the page only when the turn cannot be taken back, else it would be stuck)
        acts.append(Action(p.seat, "finish_animals", {}))                    # (a game played in the page: never before the first animal, the action must play one: Undo / Restart, owner 2026-12-10)
    return acts


def play(state: GameState, action: Action) -> None:
    fx = _fx()
    p = state.players[action.player]
    a = state.prompt.args
    if (Action(action.player, action.kind, {k_: v_ for k_, v_ in action.args.items() if k_ != "cubes"}) if "cubes" in action.args else action) not in legal(state, p):      # (`cubes`: the log's cube counts, not a choice)
        raise fx.IllegalEffect(f"that animal cannot be played now: {action.args}")
    if not _g()._open_effects(state, p.seat, put_into_zoo(state, action, a), {"kind": "animals_play", "args": a}):
        after_step(state, p.seat)


def put_into_zoo(state: GameState, action: Action, a: dict, bonus: dict | None = None) -> list:
    """The animal of `action` is paid for and goes into its enclosure; returns its pending effects. `a`: the arguments of the Animals action (a["played"] gets the animal);
    `bonus`: the placement bonus of map T2 that plays it outside an Animals action (engine/bonus_animal.py)."""
    g, fx = _g(), _fx()
    p = state.players[action.player]
    k, from_display = action.args["card"], bool(action.args["from_display"])
    mark_rep = False
    if not implemented(k):
        raise NotImplementedError(f"the play of animal {k} ({card(k)['name']}) is not implemented yet: {unsupported_abilities(k)} (see ISSUES.md)")
    failed = failed_conditions(state, p.seat, k, live_level(p, a))
    if failed:
        need = len(failed)
        for name in credits(state, p.seat, k, bonus):
            if need <= 0:
                break
            need -= 1
            if name == "institute":                          # maps 6 / 6a: an animal played with the Research Institute
                gamestats.map_count(state, p.seat, "ignore_animals")
            if name == "ignore":
                a["capped"] = True                           # Ignore Animals: that was the only animal of the action
        if need > 0:                                         # the bonus token that ignores the conditions is used up
            p.tokens.remove(next(t for t in p.tokens if t.type == "bonus-ignore-conditions"))
    # The next actual animal consumes pending Camouflage even if it needs no bypass,
    # or another credit covers its requirements. Its own abilities may activate it anew below.
    if state.current_action is not None:
        state.current_action.pop("camouflage", None)
    c = card(k)
    folder = state.display.index(k) + 1 if from_display else 0
    price = cost(state, p.seat, k, folder, bonus)
    if p.map_id == "BDW4" and not action.args.get("flock"):
        price = price_in(state, p.seat, k, folder, next(b for b in p.buildings if (b.x, b.y) == (action.args["x"], action.args["y"])))
    if from_display:
        i = state.display.index(k)
        state.display[i] = None
        if a.get("variant") == 4 and a["level"] >= 2 and marks.owner(state, k) == p.seat:      # Mark Animals, level II: 1 reputation for an animal with the player's own mark, whatever the source of the mark (user)
            if played_here(state.config):
                mark_rep = True                                  # (a game played in the page: a button "[1 reputation] Mark Animals" with the animal's gains, owner 2026-12-10)
            else:
                g._gain(state, p.seat, reputation=1)
        marks.taken(state, k)
    elif action.args.get("stored"):
        p.stored.remove(k)
    else:
        p.hand.remove(k)
    p.money -= price
    rng_part = min(folder, max(price, 0))                       # (the price includes the folder number of a card of the display: that part is spent on the range)
    gamestats.spent(state, p.seat, price - rng_part, "animals")
    gamestats.spent(state, p.seat, rng_part, "range")
    b = None if action.args.get("flock") else next(b for b in p.buildings if (b.x, b.y) == (action.args["x"], action.args["y"]))
    if b is None:
        pass                                                  # Flock Animal: it lives with the herd, no enclosure is flipped
    elif b.type.startswith("size-"):
        b.occupied = True
    else:                                                     # special enclosures: its cubes (the log's counts, else this one first, then the other aquariums)
        cubes.place(p, b, k, action.args.get("cubes"), set(enclosure_options(state, p.seat, k)) if played_here(state.config) else None)
    p.animals.append(k)
    gamestats.count(state, p.seat, "animals_played")
    a["played"].append(k)
    recorder.mark(state, "animal")  # (fork / sandbox: a board per log line, recorder.py)
    own = own_gain(k)
    waza = p.flags.get("waza")                                # Waza Special Assignment: appeal for every animal of the chosen kind (an effect of its own)
    waza_effect = []
    if waza and sponsor_extras.size_class(c) == ("small" if waza == sponsor_extras.WAZA_SMALL else "large"):
        waza_effect = [{"kind": "gain", "source": "S227", "res": "appeal", "n": sponsor_extras.WAZA_APPEAL[waza], "optional": False}]
    pairs = own_abilities(k, b)
    # the printed appeal, reputation and conservation points are effects of their own, resolved in any order the player likes
    printed = [{"kind": "gain", "source": k, "res": res, "n": n, "optional": False}
               for res, n in (("appeal", (c.get("appeal") or 0) + own.get("appeal", 0)), ("reputation", (c.get("reputation") or 0) + own.get("reputation", 0)),
                              ("conservation", (c.get("conservationPoint") or 0) + own.get("conservation", 0))) if n]
    printed += waza_effect
    if bonus is not None and bonus["type"] == "play-animal-appeal":           # map T2: half of the printed appeal once more, rounded down
        half = (card(k).get("appeal") or 0) // 2
        if half:
            printed.append({"kind": "gain", "source": "mapT2", "res": "appeal", "n": half, "label": "Map T2", "optional": False})
    if mark_rep:
        printed.append({"kind": "gain", "source": "animals4", "res": "reputation", "n": 1, "label": "Mark Animals", "optional": False})
    g._gain(state, p.seat, money=own.get("money", 0), x_tokens=own.get("xtoken", 0))
    if a.get("variant") == 3 and a["level"] >= 2:            # Discount Animals, level II: pay 2 for 1 appeal, once per animal
        printed.append({"kind": "pay_appeal", "source": k, "optional": True})
    if b is not None and b.type.startswith("size-") and state.config.map_known[p.seat]:        # (a map that had to be guessed is not trusted with the tower)
        tower = map_rules.tower_appeal(p, b)                                     # map 1: the Observation Tower (an effect of its own: a Venom of the same animal looks at the appeal before it)
        if tower:
            printed.append({"kind": "gain", "source": "map1", "res": "appeal", "n": tower, "optional": False})
    reef_pairs = reef_abilities(k) if b is not None and b.type in ("small-aquarium", "large-aquarium", "underwater-tunnel") else []
    own_effects = []
    for pair in pairs:                                                           # (an effect that is the animal's Reef Dweller effect in an aquarium is marked: the bar shows the coral icon on it)
        own_effects += [{**x, "reef": True} if pair in reef_pairs else x for x in ability_effects(state, k, [pair])]
    pending = printed + own_effects + reef_effects(state, k, b) + fx.fire_icons(state, p.seat, k) + map_rules.continent_effects(state, p, k, b)
    if b is not None and p.map_id == "BDW2":                                      # Construction Yard: the flipped enclosure next to the crane may be repositioned (an effect of its own)
        pending += map_rules.crane_effects(p, b, k, state.config.marine_worlds)
    if bonus is None and "S228" in p.sponsors and len(a["played"]) == max_animals(live_level(p, a), a["strength"]) + 1 and all(sponsor_extras.size_class(card(x)) == "small" for x in a["played"]) and not a.get("s228"):
        a["s228"] = True                                          # Waza Small Animal Program: the extra small animal is played, the snap is one of its effects (the player orders them: 889209922 turn 46)
        pending.append({"kind": "take", "source": "S228", "snap": True, "small": True, "optional": False})
    return pending


def finish(state: GameState, action: Action) -> None:
    acts = legal(state, state.players[action.player])
    if action not in acts and any(a.kind == "play_animal" for a in acts):
        raise _fx().IllegalEffect("play an animal first")                  # (with nothing that can be played the action may be ended)
    _end(state, action.player)


def _end(state: GameState, seat: int) -> None:
    """End of the action; Waza Small Animal Program: after only small animals one small animal may be snapped from the display."""
    p = state.players[seat]
    a = state.prompt.args
    if a.get("variant") == 2:                                                   # Hunter Animals: no animals left in hand: Hunter 4 (level I) / 6 (level II); checked when the effect is resolved (a pouch of a later action counts)
        state.current_action.setdefault("after", []).append({"kind": "reveal", "source": "animals2", "x": 4 if a["level"] == 1 else 6,
                                                              "filter": "animal", "optional": True, "cond": "no_animals"})
    if "S228" in p.sponsors and a["played"] and not a.get("s228") and all(sponsor_extras.size_class(card(k)) == "small" for k in a["played"]):
        state.current_action.setdefault("after", []).append({"kind": "take", "source": "S228", "snap": True, "small": True, "optional": False})
    _g()._end_turn(state)


def after_step(state: GameState, seat: int) -> None:
    acts = [x for x in legal(state, state.players[seat]) if x.kind != "animals_single"]
    if not acts or all(x.kind == "finish_animals" for x in acts):
        a = state.prompt.args
        if acts and played_here(state.config) and a["played"] and not a.get("single") and not a.get("capped") \
                and len(a["played"]) < max_animals(live_level(state.players[seat], a), a["strength"]):
            return                                                    # a game played in the page: the next animal's step is shown with only Pass, as on BGA (owner 2026-12-10)
        if acts and _g().harbor_ready(state, seat) and (any(k.startswith("A") for k in state.players[seat].hand) or (state.prompt.args.get("level", 1) >= 2 and any(k and k.startswith("A") for k in state.display))):
            return                                                    # Commercial Harbor: a sale may pay for one more animal, the player ends the action
        _end(state, seat)
