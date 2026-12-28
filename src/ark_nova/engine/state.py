"""Game state model (pure data, JSON serializable). See docs/engine_design.md for the reasoning.

Conventions
- Cards are referenced by their key (`A414`, `S231`, `P127`, `F003`); every card exists once. Marine Worlds variants are
  selected by `GameConfig.marine_worlds`, never stored per card.
- Seats are 0/1 (`GameConfig.player_ids[seat]` is the BGA player id). Seat 0 is the first player.
- Meeples/tokens mirror the BGA model (`Token.location` uses the BGA location strings) so the log parser needs no translation:
  `bonus_N` (map bonus slots), `supply_N`/`reserve` (workers), `association_N` / `association_N_N`, `partner_N`,
  `university_N`, `actionCard_N`, `notepad`, card locations such as `PN_SpeciesDiversity_N`, `SN_OkapiStable`, `AN_Koala`.
- Derived values (icons, sizes, income, score, hand limit, reputation range) are NOT stored; they are computed from the
  state (engine/derive.py, later) and checked against the log's `args.infos`.
"""
import copy
import pickle
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from ark_nova.engine.serialize import from_jsonable, to_jsonable


def clone(obj):
    """A deep copy of a state (or of any plain data): a pickle round trip, about twice as fast as `copy.deepcopy` on a game state and the same result (shared
    objects stay shared, enum members stay the members). Something that cannot be pickled falls back to `copy.deepcopy`."""
    try:
        return pickle.loads(pickle.dumps(obj, pickle.HIGHEST_PROTOCOL))
    except (pickle.PicklingError, TypeError, AttributeError):
        return copy.deepcopy(obj)

STATE_VERSION = 1
DISPLAY_SIZE = 6


class Phase(str, Enum):
    SETUP = "setup"                # initial selections (map, action cards, keep 4 of 8, keep 1 endgame card)
    TURN = "turn"                  # a player's turn: choose an action card, resolve its effects
    BREAK = "break"                # break resolution (discard down to hand limit, income, refill)
    FINAL_TURNS = "final_turns"    # end of game triggered, the others get a last turn
    SCORING = "scoring"            # final scoring (endgame cards)
    OVER = "over"


@dataclass
class ActionCardChoice:
    """One of a player's 5 action cards as chosen before the game: BGA type name + variant (0 = standard, 1-4 = alternative side)."""
    type: str            # animals | association | build | cards | sponsors
    variant: int = 0


@dataclass
class GameConfig:
    """Everything that is fixed for the whole game and given by the user / the log index."""
    marine_worlds: bool
    player_ids: list[str]                 # BGA ids, index = seat
    maps: list[str]                       # map id per seat ('1'..'14', '1a'..'8a', 'T1'); empty = a new game that selects its maps first (engine/map_select.py)
    base_projects: list[str]              # the 3 base conservation projects in play (entered by the user)
    player_names: list[str] = field(default_factory=list)
    # per seat: the 5 action cards in initial strength-slot order (slot 1 first); None = standard cards in the standard order
    action_cards: Optional[list[list[ActionCardChoice]]] = None
    # the 2 random bonuses drawn at the start for the 5 and 8 conservation thresholds ({"5": [b, b], "8": [b, b]}, bonus = {type: n});
    # from the log (parser/conservation.py) or entered by the user; the 5-money option is always there
    conservation_bonuses: Optional[dict[str, list[dict[str, Any]]]] = None
    map_known: list[bool] = field(default_factory=lambda: [True, True])    # False when a test had to guess the map of a seat
    table_id: int = 0                     # the BGA table (0 = unknown): a few rules were implemented differently by BGA in older tables (data/map_quirks.py)
    game_mode: str = "random-mirrored"    # a new game without `maps`: original (2 maps dealt to each player, each picks one) | random-mirrored (one random map for both) | free-select (any map of the pool)
    maps_to_exclude: list[str] = field(default_factory=list)   # map ids left out of the pool of a new game ('3', '3a', '11', 'T1' ...)
    draft_action_cards: bool = False      # a new game: the players draft their action card variants first (engine/draft.py); False = `action_cards` (or the standard cards) are given
    confirm_turns: bool = False           # live play: a turn ends with an explicit confirm, undo / restart turn are offered meanwhile (engine/turns.py)
    strict_actions: bool = False          # an action card must do something: an Animals action plays an animal, an Association action does a task (an Extra Shift token has to be used
                                          # when no worker is free); always on in live play, self-play turns it on, replays leave it off (old BGA logs have such turns)
    bga_break_tokens: bool = False        # BGA lets a notepad token (Marketing, Extra Shift) be used during the break's income; the rules do not. Only the states built from
                                          # a BGA log turn it on (replay/config.py game_from_log), so the replays follow the log; a fork turns it off again (replay/fork.py reorder_decks)
    reveal_first: bool = False            # forks and the sandbox (replay/fork.py, replay/sandbox.py): a reveal effect (Hunter, Perception, Scuba Dive) shows its cards with a move of its own first,
                                          # which cannot be taken back, as in live play (`confirm_turns`); replays leave it off (BGA's log reveals and keeps in one go)
    one_player: bool = False              # forks and the sandbox (replay/fork.py, replay/sandbox.py): one person plays both seats, so a move that gives the other seat a decision (the scoring card
                                          # discard at 10 conservation, a Pilfering) or a move of the other seat does not end the undo of the turn (engine/turns.py `irreversible`); live play leaves it off
    manual_display: bool = False          # the sandbox (replay/sandbox.py): the display is never replenished from the deck, its cards only move up; the player fills the empty folders
    peaceful: bool = False                # the game variant where the hostile effects (Venom, Constriction, Pilfering, Hypnosis) are replaced
    promo_cards: bool = False             # the promo cards (Capybara A341, Promotion Team S282; not on BGA) are in the deck: an option of our own games, off by default; a BGA log never has it, so its replays and forks do not either
    map_options: dict = field(default_factory=dict)   # a new game: which maps are in the pool, see engine/map_select.py `normalize` ({pack1, pack2, bdw, alt}); empty = the maps 1-8
    bdw_maps: bool = False                # OLD, only read: states saved before the BDW maps became the map pack `map_options.bdw` (map_select.pool reads it as `bdw`); new code never sets it
    rules: dict[str, Any] = field(default_factory=dict)   # the ruleset of the game (engine/ruleset.py: upgrade_order, no_upgrade); {} = the standard game
    ark_choose: bool = False              # game_mode ark960: each player chooses their own map at the start (engine/map_select.py), instead of one drawn map for both
    custom_map: Optional[dict[str, Any]] = None    # game_mode custom-map: the map made in the map editor that both players play (the normalized record of engine/custom_map.py; the state carries it so a reload needs no store)


def played(config: "GameConfig") -> bool:
    """A game played by people in the page (a fork, the sandbox, live play), not a replay of a BGA log: the rules' own freedoms and limits apply (the order of a card's
    effects, the reveal as a move of its own, a sponsor's printed gains as effects, a building's placement bonuses resolved with it). Replays follow BGA's log instead."""
    return bool(config.confirm_turns or config.reveal_first)


@dataclass
class SeedSpec:
    """Deck order: known prefix (from the log) + random rest (see engine/rng.py `build_deck`)."""
    tail_seed: int = 0
    main_order: list[str] = field(default_factory=list)       # main deck, top first
    endgame_order: list[str] = field(default_factory=list)    # endgame deck, top first


@dataclass
class Token:
    id: int
    type: str            # worker, token, partner-Asia, fac-science-rep, Multiplier, Venom, bonus-icon, ...
    location: str        # BGA location string


@dataclass
class ActionCardState:
    type: str            # animals | association | build | cards | sponsors
    variant: int = 0     # 0 standard, 1-4 alternative card (see ActionCardChoice)
    level: int = 1       # 1 or 2 (upgraded)
    tokens: list[str] = field(default_factory=list)   # Multiplier / Venom / Constriction ... sitting on the card


@dataclass
class Building:
    id: int
    type: str            # size-1..size-5, kiosk, pavilion, petting-zoo, small-aquarium, large-aquarium, reptile-house, ...
    x: int
    y: int
    rotation: int = 0    # 0..5, footprint anchor + rotation as in the BGA log
    # Ark Nova has no link between an animal and an enclosure (owner, 2026-11-25; docs/no_animal_enclosure_link.md): a building holds no card key.
    occupied: bool = False   # standard enclosures (size-1 .. size-5): an animal occupies it
    cubes: int = 0           # special enclosures (petting zoo, reptile house, aviary, aquariums, tunnel): the cubes on its spaces (engine/cubes.py)


def upgrade_building(d: dict) -> dict:
    """A building of a state saved before 2026-11-25 (records, live tables, forks): `animal` -> `occupied`, per-card `cubes` -> their sum (plus the size of each
    listed animal without an entry, as the old `cubes.used` counted), `animals` dropped."""
    if "animal" not in d and "animals" not in d and not isinstance(d.get("cubes"), dict):
        return d
    out = {k: v for k, v in d.items() if k not in ("animal", "animals", "cubes")}
    out["occupied"] = bool(d.get("occupied") or d.get("animal"))
    old = d.get("cubes")
    if isinstance(old, dict):
        n = sum(int(v) for v in old.values())
        listed = [k for k in d.get("animals") or [] if k not in old]
        if listed:
            from ark_nova.engine import cubes as _cubes
            n += sum(_cubes.size_of(k) for k in listed)
        out["cubes"] = n
    else:
        out["cubes"] = int(old or 0)
    if not str(d.get("type", "")).startswith("size-"):
        out["occupied"] = False
    return out


@dataclass
class PlayerState:
    seat: int
    map_id: str
    money: int = 25
    appeal: int = 0
    conservation: int = 0
    reputation: int = 0
    x_tokens: int = 0
    action_cards: list[ActionCardState] = field(default_factory=list)   # strength slot order: index 0 = slot 1 ... index 4 = slot 5
    hand: list[str] = field(default_factory=list)
    endgame_hand: list[str] = field(default_factory=list)
    animals: list[str] = field(default_factory=list)            # played animal cards
    sponsors: list[str] = field(default_factory=list)           # played sponsor cards
    released: list[str] = field(default_factory=list)           # animals released into the wild
    stored: list[str] = field(default_factory=list)             # cards stored under the notepad (Caves)
    pouched: list[str] = field(default_factory=list)            # cards slid under the map (pouch)
    rescued: list[str] = field(default_factory=list)            # animals in the Rescued zone of map 10 (Rescue Station): not played, but their icons and size count
    under: dict[str, list[str]] = field(default_factory=dict)   # cards pouched under a card in play (Expert on Australia, some animals)
    buildings: list[Building] = field(default_factory=list)
    tokens: list[Token] = field(default_factory=list)
    uni_cards: dict[str, str] = field(default_factory=dict)     # category university (bird, predator, ..., marine) -> the card its search found (public: BGA shows it to everybody)
    flags: dict[str, int] = field(default_factory=dict)         # once-per-turn/break markers, map- and card-specific counters
    initial_offer: list[str] = field(default_factory=list)      # the 8 dealt cards while the initial discard is pending
    initial_undo: Optional[dict[str, Any]] = None               # live play: {"hand", "cards", "stats"} = the dealt hand, the cards given up and the counters before the choice, while the other player still chooses (`undo_initial` takes the choice back); None otherwise
    icons: dict[str, int] = field(default_factory=dict)         # icon counters (icons.TRACKED), kept in step with the zoo by icons.sync_icons
    ark960: Optional[dict[str, Any]] = None                     # Ark960: the drawn upgrades / conservation points of the zoo map and the bonuses of the quarters of map 13 (`ark960.extras_for`); None = the map's own
    bonus_layout: Optional[list[dict[str, Any]]] = None         # Ark960: the placement bonuses of the map at their new hexes (entries like the geometry's `placement_bonuses`); None = the map's own


@dataclass
class Effect:
    """A pending effect waiting to be resolved (BGA state 91/93: the engine's effect list)."""
    kind: str                                   # gain, build_free, draw, upgrade_card, add_worker, ...
    args: dict[str, Any] = field(default_factory=dict)
    source: Optional[str] = None                # card key / 'placement bonus' / 'break' ... for display and validation
    optional: bool = False


@dataclass
class Prompt:
    """The decision the active player has to make right now."""
    kind: str                                   # choose_action_card, choose_effect, choose_cards, place_building, ...
    player: int
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class Result:
    scores: list[int]
    winner: Optional[int] = None                # None = tie
    conceded: Optional[int] = None


@dataclass
class GameState:
    version: int
    config: GameConfig
    seed: SeedSpec
    rng: int                                    # Rng state (engine/rng.py)
    phase: Phase = Phase.SETUP
    turn: int = 0                               # completed turns
    active_player: int = 0
    break_position: int = 0                     # break track marker (max 9 in a 2-player game)
    round: int = 1                              # starts at 1, +1 at the end of every break
    main_deck: list[str] = field(default_factory=list)          # top first
    main_discard: list[str] = field(default_factory=list)       # any card, incl. base projects discarded after an Assertion
    discard_order: Optional[list[str]] = None                   # a fork only (replay/fork.py `reorder_decks`): the order the discard pile is taken from, top first (Scavenging, an empty draw pile); cards discarded since it was last read are not in it yet and go to random places when it is read (engine/cards.py `settle_discard`); None = no fixed order, the pile is shuffled each time
    endgame_deck: list[str] = field(default_factory=list)
    endgame_discard: list[str] = field(default_factory=list)
    display: list[Optional[str]] = field(default_factory=lambda: [None] * DISPLAY_SIZE)   # slot 0 = pool-1
    base_projects: list[str] = field(default_factory=list)      # the 3 in play (locations base_0..base_2)
    base_projects_unused: list[str] = field(default_factory=list)   # reachable only through Assertion
    projects_in_play: list[str] = field(default_factory=list)   # non-base projects played by players
    board_tokens: list[Token] = field(default_factory=list)     # tokens that belong to no player (partner zoos / universities on offer)
    conservation_options: dict[str, list[dict[str, Any]]] = field(default_factory=dict)   # remaining random bonuses per threshold
    endgame_discard_done: bool = False                          # the one-time endgame card discard at 10 conservation (or before final scoring)
    players: list[PlayerState] = field(default_factory=list)
    pending: list[Effect] = field(default_factory=list)
    prompt: Optional[Prompt] = None
    current_action: Optional[dict[str, Any]] = None             # the action card chosen this turn: seat, id, slot, strength
    stats: list[dict[str, Any]] = field(default_factory=list)   # the statistics of the game, one dict per player (engine/gamestats.py)
    checkpoint: Optional[dict[str, Any]] = None                 # live play (`confirm_turns`): the state this turn can be taken back to and the actions since (engine/turns.py)
    end_triggered_by: Optional[int] = None
    final_turns: list[int] = field(default_factory=list)       # seats that still have a last turn after the end of the game was triggered
    result: Optional[Result] = None
    map_select: Optional[dict[str, Any]] = None                 # the map selection of a new game (engine/map_select.py); kept after it for the viewer
    draft: Optional[dict[str, Any]] = None                      # the action card draft of the setup (engine/draft.py); kept after it for the viewer
    study: Optional[dict[str, Any]] = None                      # Ark960: the study time of the map before the draft (engine/ark960.py): `seconds` and `ready` per seat

    def to_dict(self) -> dict:
        d = to_jsonable(self)
        d["rng"] = str(d["rng"])                # (a 64-bit number: JavaScript, which the keeper and the browser are, rounds it to 53 bits, and every draw after a reload would differ)
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "GameState":
        if not isinstance(data, dict):
            raise ValueError("a game state is a JSON object")
        if isinstance(data.get("rng"), str):
            data = {**data, "rng": int(data["rng"])}
        try:
            if any("animal" in b or "animals" in b or isinstance(b.get("cubes"), dict) for p in data.get("players") or [] for b in p.get("buildings") or []):
                data = {**data, "players": [{**p, "buildings": [upgrade_building(b) for b in p.get("buildings") or []]} for p in data.get("players") or []]}
            state = from_jsonable(cls, data)
        except AttributeError as e:                                # (a member of another shape than the state's own, e.g. a list where an object belongs: bad input, not a fault of the engine)
            raise ValueError(f"the game state cannot be read: {e}") from e
        if state.config.custom_map:                                # (the engine reads every map through `ark_nova.data`: a map that is not in the data has to be made known again)
            from ark_nova import data as game_data
            game_data.register_map(state.config.custom_map)
        return state

    def other(self, seat: int) -> int:
        return 1 - seat
