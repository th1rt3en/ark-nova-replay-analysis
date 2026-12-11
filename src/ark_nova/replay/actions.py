"""Turn the events of one turn of a log into engine `Action`s (only what the engine implements so far).

A turn is the run of events between two turn markers (BGA state 20 = "choose an action card", see `ParsedLog.turn_markers`);
it includes the automatic display refill at its end. `turn_actions` returns the actions (each with the index of the move it
comes from, used to line up BGA's own list of legal placements), or a string saying why the turn is not supported yet
(unknown event, unexplained X-token change, ...).
"""
from dataclasses import dataclass, field
from typing import Union

from ark_nova import data
from ark_nova.engine.actions import Action
from ark_nova.engine import card_programs as prog
from ark_nova.engine.build_action import SIZES, knows_shape
from ark_nova.parser.model import Event, ParsedLog
from ark_nova.parser.setup import parse_action_type

_PASSIVE = {"skipTurnOfPlayer", "midmessage", "advanceBreak", "fillPool", "gameStateChangePrivateArg", "endOfGame", "timeJokerUsed", "enableMultiplier", "gameResultNeutralized", "switchToTurnbased", "zombieModeFail"}        # automatic consequences the engine reproduces itself (a player quit: "has quit the game and is going to lose this game whatever happens")
_SPONSOR_SOURCES = {None, "Map 13 quarter bonus", "Animals3 ability", "increasing card strength", "triggering break", "buying sponsor card", "playing sponsor from reputation range",
                    "maxing out reputation", "reputation track bonus", "placement bonus", "building a pavilion", "filling the map", "max strength Animals", "playing animal from reputation range",
                    "last worker bonus", "Petting Zoo Animal action", "Jumping action", "Pack action", "Iconic animal", "Inventive", "Glide effect",
                    "Shark Attack", "Sponsors2 effect", "Sponsors3", "Build4", "Animals4 bonus", "Map 1 bonus", "Map 9 effect", "1st worker bonus", "2nd worker bonus", "Cards4 effect", "Venom", " from university", "partner zoo", "university"}
_RESOURCE_BONUSES = {"xtoken", "money", "appeal", "reputation", "conservation"}   # plain gains the engine applies itself (pavilion, placement bonuses, X token payment)


def _is_space_reward_gain(events: list, e) -> bool:
    """The gain right after the `takeBonus` of a conservation space reward (5 / 8 / ...: "gets 5 x money"): a choice of its own, also in a free action before the card is chosen."""
    i = events.index(e)
    prev = events[i - 1] if i else None
    return prev is not None and prev.type == "takeBonus" and isinstance(prev.args, dict) and ((prev.args.get("bonus_desc") or {}).get("args") or {}).get("bonus_source_type") == "bonus"


@dataclass
class TurnPlan:
    actions: list[Action]
    moves: list[int]                 # move index of each action
    chose: bool
    level_ii_build_open: bool = False
    orders: list[int] = field(default_factory=list)     # `order` of the event each action comes from


def turn_events(parsed: ParsedLog) -> list[list[Event]]:
    """Events of every turn, cut at the turn markers (events before the first marker are the setup)."""
    marks = [o for o, _ in parsed.turn_markers]
    turns: list[list[Event]] = [[] for _ in marks]
    k = -1
    for m in parsed.moves:
        for e in m.events:
            while k + 1 < len(marks) and marks[k + 1] < e.order:
                k += 1
            if k >= 0:
                turns[k].append(e)
    return turns


def _cubes(buildings) -> dict:
    """{"cubes": [[x, y, count], ...]}: the cubes BGA shows on the special enclosures the event names (engine/cubes.py), or nothing."""
    from ark_nova.replay.builder import cube_totals
    t = cube_totals([b for b in buildings or [] if b])
    return {"cubes": t} if t else {}


def _key(card_id: str) -> str:
    return data.parse_bga_card_id(card_id)[0]


def _ability_names(key: str) -> list:
    return [ab["keyword"]["name"] for ab in data.cards_by_key()[key].get("abilities") or []]


def _sponsor_cards(e: Event, seat: int, seat_of: dict, add, revealed: list, st: dict = None):
    """Card events of the effects of a sponsor (see `engine.effects`). Returns a reason when the event is not supported."""
    a, t, log = e.args, e.type, e.log
    cards = [_key(c["id"]) for c in a.get("cards", [])]
    st = st if st is not None else {}
    after_dig, st["dig"] = st.get("dig"), False
    if t == "pDrawCards" and after_dig and log == "You draw ${card_names} from the deck":
        return None                                                # the card drawn after a dig: the engine does it itself
    if t == "pDrawCards" and "(Map 8 effect)" in log:
        add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"apply": "search_sponsor"}), e)         # the first sponsor of the deck (Hollywood H): its place among the other draws is the log's
        return None
    if t == "pDrawCards" and ( "worker bonus" in str(a.get("source", "")) or "gaining a new university" in log or "(Map 14 effect)" in log):
        return None                                                # the engine finds these cards itself (Hollywood H, worker bonuses of map 14, the university search)
    if t == "pDrawCards" and "with <" in log and a.get("source"):
        add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"apply": "tutor"}), e)       # a management plan: the first card of that kind in the deck
        return None
    if t == "pDrawCards" and "monkey gang effect" in log:
        add(Action(seat, "choose_effect", {"activate": True}), e)      # the engine searches the deck for the first primate itself
        return None
    if t == "pDrawCards" and "sprint effect" in log:
        add(Action(seat, "choose_effect", {"activate": True}), e)
        return None
    if t == "pDrawCards" and any(w in log for w in ("with Dominance", "for adapt effect", "for resistance effect")):
        return None                                                # the engine draws these itself
    if t == "pDrawCards" and "for scavenging effect" in log:
        st["scav"] = cards
        add(Action(seat, "choose_effect", {"activate": True}), e)
        return None
    if t == "pDiscardCards" and "for scavenging effect" in log:
        add(Action(seat, "choose_effect", {"keep": _key(a["card"]["id"]), "drawn": st.pop("scav", []) or [_key(a["card"]["id"])] + cards}), e)
        return None
    if t == "pDiscardCards" and ("for adapt effect" in log or "for resistance effect" in log):
        add(Action(seat, "choose_effect", {"discard": sorted(cards)}), e)
        return None
    if t == "pDrawCards" and "with Assertion" in log:
        add(Action(seat, "choose_effect", {"card": cards[0]}), e)
        return None
    if t == "pDiscardCards" and "Sponsors3 effect" in log:
        add(Action(seat, "sponsor_side", {"op": "discard_strength" if "to increase" in log else "discard_money", "card": cards[0]}), e)
        return None
    if t == "pDiscardCards" and "Sponsors4 effect" in log and "snap" in log:
        st["s4snap"] = cards[0]                                   # the snapped sponsor follows
        st["s4snap_order"] = e.order
        return None
    if t == "pDiscardCards" and "Sponsors4 effect" in log:
        st["s4"] = cards[0]                                       # the sponsor played for it follows
        st["s4_order"] = e.order
        return None
    if t == "pDiscardCards" and "Pilfering effect" in log and log.startswith("You give"):
        add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"give": cards[0]}), e)
        return None
    if t == "pDrawCards" and "Pilfering effect" in log:
        return None
    if t == "pDiscardCards" and log.startswith("You dig"):
        st["dig"] = True
        add(Action(seat, "choose_effect", {"hand": cards[0]}), e)
        return None
    if t == "pDiscardCards" and "Glide effect" in log:
        add(Action(seat, "choose_effect", {"cards": sorted(cards)}), e)
        return None
    if t == "snapCard" and "reputation range" in log:
        add(Action(seat, "take_cards", {"mode": "range", "card": cards[0]}), e)
    elif t == "snapCard" and "snaps" in log and st.get("s4snap"):
        add(Action(seat, "sponsor_side", {"op": "discard_snap", "card": st.pop("s4snap"), "take": cards[0]}), e)
    elif t == "snapCard" and "snaps" in log:
        add(Action(seat, "take_cards", {"mode": "snap", "card": cards[0]}), e)
    elif t == "pDrawCards" and log == "You draw ${card_names} from the deck":
        add(Action(seat, "take_cards", {"mode": "deck", "count": 1}), e)
    elif t == "pDrawCards" and any(w in log for w in ("perception effect", "hunter effect", "scuba dive effect")):
        revealed[:] = cards                                       # the choice is made by the discard that follows
    elif t == "pDiscardCards" and revealed and ("keep" in log or "(no animal)" in log or "(no sponsor)" in log):
        kept = list(a["cards2"] and [_key(c["id"]) for c in a["cards2"]]) if "cards2" in a else [c for c in revealed if c not in cards]
        if "cards2" in a:
            cards2 = kept
        if (len(kept) > 1 and len(kept) != 2) or (kept and "(no" in log):
            return "unsupported reveal"
        add(Action(seat, "choose_effect", {"keep": sorted(kept) if len(kept) == 2 else (kept[0] if kept else None), "shown": len(revealed)}), e)       # ("shown": how many cards were revealed: it says which reveal effect this was)
        revealed.clear()
    elif t == "wazaSpecial":
        add(Action(seat, "choose_effect", {"waza": a["type"]}), e)
    elif t == "pDiscardCards" and log.startswith("You sell") and (a.get("bonuses") or {}).get("money") == 3 and len(cards) == 1:
        add(Action(seat_of[str(e.player or a.get("player_id"))], "harbor_sell", {"card": cards[0]}), e)           # map 4 Commercial Harbor
    elif t == "pDiscardCards" and log.startswith("You sell") and not cards:
        pass                                                         # a sale of no card: nothing happens
    elif t == "pDiscardCards" and log.startswith("You sell"):
        if (a.get("bonuses") or {}).get("money") != 4 * len(cards):       # Sunbathing pays 4 a card, other abilities differ (Commercial Harbor)
            return "sell for another reason than Sunbathing"
        add(Action(seat, "choose_effect", {"cards": sorted(cards)}), e)
    elif t == "pDiscardCards" and log.startswith("You pouch"):
        for c in cards:
            add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"card": c, **({"psrc": _key(a["pouch"])} if isinstance(a.get("pouch"), str) and a["pouch"][:1] in "AS" else {})}), e)      # (the log names the card that the pouched card goes under)
    elif t == "pDiscardCards" and "(scoring card)" in log:
        add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"card": cards[0]}), e)
    elif t == "pDrawCards" and "Waza Special" in log:
        pass                                                           # the first animal of the chosen kind: the engine takes it itself
    elif t == "pDrawCards" and "Horse Whisperer" in log and cards[0].startswith("A"):
        add(Action(seat, "choose_effect", {"card": cards[0]}), e)
    else:
        return f"unsupported sponsor card event: {t} {log[:40]}"
    return None


def _special_card_event(e) -> bool:
    """A card event of the Cards action that belongs to an effect (dig, pouch, hunter ...) and not to the Cards action itself."""
    if e.type == "pDiscardCards":
        return e.log != "You discard ${card_names}"
    if e.type == "pDrawCards":
        return e.log != "You draw ${card_names} from the deck"
    return False


CONSUMED_MARKS: set = set()           # the markCard events that earlier turns have taken (set by the differential harness)

_NOT_HANDLED = object()


def _draw_after_rescue(events: list, e) -> bool:
    """The first draw from the deck after a hand card went to the Rescue Station, with only gains in between."""
    i = events.index(e)
    for x in reversed(events[:i]):
        if x.type == "buyAnimal" and isinstance(x.args, dict) and (x.args.get("card") or {}).get("location") == "rescueStation":
            before = [y for y in events[:events.index(x)] if y.type not in ("gameStateChange", "gameStateChangePrivateArg")]
            return not (before and before[-1].type == "pDrawCards" and before[-1].log == "You draw ${card_names} from the deck")      # (a draw right before the tuck was its own)
        if x.type not in ("getBonuses", "gameStateChange", "gameStateChangePrivateArg"):
            return False
    return False


def nxt_event(events: list, e):
    """The next event of the turn that is not noise."""
    i = events.index(e) + 1
    while i < len(events) and events[i].type in ("gameStateChangePrivateArg", "fillPool"):
        i += 1
    return events[i] if i < len(events) else None


def _bonus_tile(seat: int, m: dict):
    """A partner zoo / university tile that moved to the player's board without a task (conservation bonus): the choice of the tile."""
    if m["type"].startswith("partner-") and m["location"].startswith("partner_"):
        return Action(seat, "choose_effect", {"partner": m["type"].split("-", 1)[1]})
    if m["type"].startswith("fac-") and m["location"].startswith("university_"):
        generic = m["type"] not in ("fac-rep-hand", "fac-science-rep", "fac-science-science")
        return Action(seat, "choose_effect", {"university": "fac-generic" if generic else m["type"], **({"category": m["type"].split("-", 2)[2]} if generic else {})})
    return None


class _AssocMap:
    """Association turns: BGA logs a task as a worker move (with a log text) followed by the move of the tile / token, and the map
    bonus of a supported project only through its consequences. Returns actions through `add`; `support` is the last conservation
    task, whose notepad bonus is filled in by a later event."""

    def __init__(self, seat: int, add) -> None:
        self.seat, self.add = seat, add
        self.expect = None
        self.support_card = None
        self.support = None
        self.auto_hire = False
        self.bonus_type = None         # what the last takeBonus offered
        self.tile_bonus = None         # a conservation bonus (Partner Zoo / University) whose tile has not moved yet
        self.unknown_before = False
        self.all_supports: list = []
        self.threshold_snaps = 0       # snaps that belong to a conservation bonus (the extra hand size comes with one), not to the notepad
        self.icon_used = False         # a bonus-icon token was spent before the project move
        self.token_used = None         # a sponsor token (S215 / S218) was spent before the project move
        self.variant, self.level = 0, 1  # of the Association card in use
        self.workers = 0               # workers moved by the task that is being logged
        self.built_since = False       # a free building was placed (its placement bonus may move a tile)
        self.extra = {}

    def bonus(self, descriptor: dict) -> bool:
        if self.support is not None and self.support.args.get("bonus") is None:
            self.support.args["bonus"] = descriptor
            return True
        return False

    def handle(self, e: Event):
        a, t = e.args, e.type
        seat = self.seat
        if t == "slideMeeples":
            log = e.log
            self.workers = sum(1 for m in a.get("meeples") or [] if m["type"] == "worker")
            extra = {"workers": self.workers} if self.variant == 2 and self.level >= 2 else {}      # Hire Association: extra workers (the harness counts them)
            if "worker(s) back" in log:                                  # Extra Shift (a space of the map): a worker leaves the association board
                self.add(Action(seat, "choose_effect", {"worker": int(a["meeples"][0]["id"])}), e)
                return None
            if log.endswith("increases reputation"):
                self.add(Action(seat, "association_task", {"task": "reputation", **extra}), e)
            elif log.endswith("(Association2 effect)"):                  # hires a new worker instead of supporting a project
                self.add(Action(seat, "association_task", {"task": "hire"}), e)
            elif log.startswith("${player_name} takes a new Partner"):
                self.expect = "partner"
                self.extra = extra
            elif log.startswith("${player_name} takes a new university"):
                self.expect = "univ"
                self.extra = extra
            elif log.startswith("${player_name} supports a conservation project"):
                self.expect, self.support_card = "support", a["card"]
                self.extra = extra
            elif log == "" and self.expect:
                m = a["meeples"][0]
                if self.expect == "partner" and m["type"].startswith("partner-"):
                    self.add(Action(seat, "association_task", {"task": "partner", "continent": m["type"].split("-", 1)[1],
                                                               **({"supply": True} if self.variant == 1 else {}), **self.extra}), e)
                    self.auto_hire = m["location"] == "partner_3"
                elif self.expect == "univ" and m["type"].startswith("fac-"):
                    generic = m["type"] not in ("fac-rep-hand", "fac-science-rep", "fac-science-science")
                    args = {"task": "university", "kind": "fac-generic" if generic else m["type"], **self.extra}
                    if self.variant == 1 and self.level >= 2:
                        args["supply"] = True
                    if generic:
                        args["category"] = m["type"].split("-", 2)[2]
                    self.add(Action(seat, "association_task", args), e)
                elif self.expect == "support" and m["type"] == "token":
                    card, loc = self.support_card, m["location"]
                    if self.support is not None and self.support.args.get("bonus") is None:
                        self.unknown_before = True                  # an earlier support of the turn (Multiplier repetition) left no trace of its notepad bonus
                    src = "hand" if card["location"] == "hand" else "display" if card["location"].startswith("pool") else "play"
                    self.support = Action(seat, "association_task", {"task": "conservation", "project": _key(card["id"]), "source": src,
                                                                     "slot": int(loc.rsplit("_", 1)[1]), "bonus": None, **self.extra})
                    if self.icon_used:
                        self.support.args["icon"] = True
                        self.icon_used = False
                    if self.token_used:
                        self.support.args["token"] = self.token_used
                        self.token_used = None
                    self.all_supports.append(self.support)
                    self.add(self.support, e)
                else:
                    return f"unsupported association move {self.expect}"
                self.expect = None
            elif log.endswith("gains a new Association worker"):
                if self.bonus_type == "add-worker":                       # the choice at conservation 2 (upgrade or hire): announced by its takeBonus
                    self.bonus_type = None
                    self.add(Action(seat, "choose_effect", {"hire": True}), e)
                elif self.auto_hire or self.bonus({"type": "Worker"}):
                    self.auto_hire = False
                else:
                    self.add(Action(seat, "choose_effect", {"hire": True}), e)
            elif log == "" and _bonus_tile(seat, a["meeples"][0]) is not None:
                m = a["meeples"][0]
                if m["location"] == "partner_3":
                    self.auto_hire = True                                  # the 3rd partner zoo hires a worker by itself
                if self.tile_bonus is None and not self.built_since:        # (a tile right after a free building is the placement bonus of its hex: 757037395 turn 37)
                    self.bonus({"type": "Partner-Zoo" if m["type"].startswith("partner-") else "Fac"})       # (the notepad bonus of the zoo map, when none was named yet)
                self.tile_bonus = None
                self.built_since = False
                self.add(_bonus_tile(seat, m), e)
            elif log == "":
                return "unexplained token move"
            elif log.endswith("donates to an association") and not a.get("meeples"):
                pass                                                   # the announcement of a donation: the `donation` event that follows is the action (594103300 turn 79)
            else:
                return f"unsupported association event: {log[:40]}"
            return None
        if t == "discardTokens" and any(m["location"][:4] in ("S215", "S218") for m in a.get("meeples") or []):
            tokens = [m["location"][:4] for m in a["meeples"] if m["location"][:4] in ("S215", "S218")]      # a token of Breeding Cooperation / Program as an icon (both sponsors may give one: 837033009 turn 74)
            token = tokens[0] if len(tokens) == 1 else sorted(tokens)
            both = any(m["type"] == "bonus-icon" for m in a.get("meeples") or [])             # (the bonus-icon token may go with it in the same event)
            if self.support is not None and self.expect != "support":
                self.support.args["token"] = token
                if both:
                    self.support.args["icon"] = True
            else:
                self.token_used = token
                self.icon_used = self.icon_used or both
            return None
        if t == "discardTokens" and any(m["type"] == "bonus-icon" for m in a.get("meeples") or []):
            if self.support is not None and self.expect != "support":          # (a support that was just announced is a new one: its token is not placed yet)
                self.support.args["icon"] = True
            else:
                self.icon_used = True
            return None
        if t == "discardTokens" and any(m["type"] in ("bonus-sponsor-gray", "bonus-extra-shift") for m in a.get("meeples") or []):
            return _NOT_HANDLED                                      # a token of the notepad used during the action: a free action of its own
        if t == "discardTokens" and a.get("continent"):
            if self.support is not None and self.support.args.get("bonus") is None:
                self.bonus({"type": "continent"})                    # map 9: the notepad bonus unlocks a continent cube
            return _NOT_HANDLED                                      # (the choice of the cube's bonus follows as a takeBonus of the "Map 9 effect")
        if t in ("discardTokens", "moveProjects"):
            return None
        if t == "donation":
            self.add(Action(seat, "donate", {}), e)
            return None
        if t == "takeBonus" and a.get("source") == "Association4":      # Self-clever Association: nothing is done, another action follows
            self.add(Action(seat, "self_clever", {}), e)
            return None
        if t == "takeBonus" and a.get("source") == "Map 9 effect":
            return _NOT_HANDLED
        if t == "takeBonus":
            bd = (a.get("bonus_desc") or {}).get("args") or {}
            bt = bd.get("bonus_type")
            if bt in ("Fac", "Partner-Zoo") and bd.get("bonus_source_type") == "bonus":
                self.tile_bonus = bt
            if bt == "bonus-increased-hand" and bd.get("bonus_source_type") == "bonus":
                self.threshold_snaps += 1
            if bt == "add-worker" and a.get("source") == "reputation track bonus":
                self.auto_hire = True                                # the worker of reputation 8: the engine hires it itself
            elif bt in ("upgrade-card", "add-worker"):
                self.bonus_type = bt
            elif bt and bd.get("bonus_source_type") == "bonus" and bt != "DISCARD_SCORING":
                self.add(Action(seat, "choose_effect", {"bonus_type": bt, "n": bd.get("bonus_n")}), e)     # the choice at conservation 5 / 8
            # else: a tile of the reputation track / a notepad bonus (both automatic), the endgame card discard at 10: no decision
            return None
        if t == "cutDown" and self.support is not None and self.support.args.get("bonus") is None:
            self.bonus({"type": "cut-down", "value": 1})                 # map 13: the notepad bonus was Cut Down
            return _NOT_HANDLED
        if t == "upgradeCard":
            self.add(Action(seat, "choose_effect", {"upgrade": parse_action_type(a["actionCard"]["type"])[0]}), e)
            return None
        if t == "getBonuses" and isinstance(a, dict) and a.get("source") == "map bonus space":
            b = a["bonuses"]
            if len(b) != 1 or not self.bonus({"type": next(iter(b)), "value": next(iter(b.values()))}):
                return "unexpected map bonus"
            return None
        if t == "pDrawCards" and "gaining a new university" in e.log:
            return None                                              # the search of a category university: the engine does it itself
        if t == "snapCard" and "snaps" in e.log and self.threshold_snaps:
            self.threshold_snaps -= 1
        elif t == "snapCard" and "snaps" in e.log and self.support is not None and self.support.args.get("bonus") is None:
            self.bonus({"type": "Snapping"})
        if t == "buyBuilding" and "adds" in e.log:
            self.built_since = True
        if t == "buyBuilding" and "adds" in e.log and a["building"]["type"] == "size-2" and self.support is not None \
                and self.support.args.get("bonus") is None:
            self.bonus({"type": "size-2"})
        if t == "buyBuilding" and "adds" in e.log and a["building"]["type"] in ("large-bird-aviary", "reptile-house", "large-aquarium") and self.support is not None                 and self.support.args.get("bonus") is None:
            self.bonus({"type": "special-enclosure"})                  # map 5 / 5a: the free special enclosure of the notepad
        return _NOT_HANDLED


def _trigger_units(k: str) -> dict:
    """What one icon instance of the trigger of sponsor `k` gives ({resource: n}): the log's line may add several instances (Cable Car: 2 rocks, 4 appeal)."""
    if k == "S227":
        from ark_nova.engine import sponsor_extras
        return {"appeal": min(sponsor_extras.WAZA_APPEAL.values())}
    return {r: n for _, _, e in prog.TRIGGERS.get(k, []) if e[0] == "gain" for r, n in e[1].items()}


def _printed_amounts(k: str) -> dict:
    """What a sponsor gives when it is played, as resources: its printed appeal / reputation / conservation and the fixed gain of its program."""
    from ark_nova.engine import card_programs, sponsors_action
    card = data.cards_by_key()[k]
    printed = card_programs.PRINTED_OVERRIDE[k] if k in card_programs.PRINTED_OVERRIDE else {"appeal": card.get("appeal") or 0, "reputation": card.get("reputation") or 0,
                                                                                         "conservation": card.get("conservationPoint") or 0}
    out = dict(printed)
    for r, v in sponsors_action.own_gain(k).items():
        out[r] = out.get(r, 0) + v
    return {r: v for r, v in out.items() if v}


# the gains of sponsors' triggers that are effects of their own (the owner resolves them in the order they like): the log's line is the moment they chose
TRIGGER_GAINS = {s for s, effs in prog.TRIGGERS.items() if any(e[0] == "gain" and set(e[1]) <= {"appeal", "money", "xtoken", "conservation"} for _, _, e in effs)
                 and s not in prog.AUTOMATIC_TRIGGERS} | {"S227"}

_INCOME_RESOURCE = {"S209": "xtoken", "S220": "money", "S206": "conservation", "S274": "appeal", "S281": "money", "S265": "money", "S257": "money",
                    "S231": "money", "S232": "money", "S233": "money", "S234": "money", "S235": "money"}


def _printed_keys(k: str) -> set:
    """The resources a sponsor gains when it is played (printed gain), as BGA names them."""
    from ark_nova.engine import card_programs, sponsors_action
    card = data.cards_by_key()[k]
    printed = card_programs.PRINTED_OVERRIDE[k] if k in card_programs.PRINTED_OVERRIDE else {"appeal": card.get("appeal") or 0, "reputation": card.get("reputation") or 0,
                                                                                         "conservation": card.get("conservationPoint") or 0}
    own = sponsors_action.own_gain(k)
    return {r for r, v in list(printed.items()) + list(own.items()) if v}


def turn_actions(events: list[Event], seat: int, seat_of: dict[str, int], move_of: dict[int, int], peaceful: bool = False, again: bool = False, extra_follows: bool = False, conceded: bool = False) -> Union[TurnPlan, str]:
    """`move_of` maps an event's `order` to its move index. `conceded`: the other player conceded right after this turn, so its action card was never cleaned up."""
    actions: list[Action] = []
    moves: list[int] = []
    orders: list[int] = []
    if any(e.type == "finalScoring" for e in events):         # the end of the game: the sponsors' end-of-game effects and the final scoring are the engine's own
        last = max((i for i, e in enumerate(events) if e.type in ("actionCardCleanup", "finishBreak", "skipTurnOfPlayer", "gameResultNeutralized", "playerConcedeGame")), default=-1)          # (the last break of the game is played in full; a player kicked or gone in the middle of a turn: what the turn did is before that line, what follows is the scoring: 669214062 turn 77)
        played = {str(e.args["card"]["id"]) for e in events[last + 1:] if e.type == "playSponsor" and isinstance(e.args, dict) and e.args.get("card")}      # (a sponsor played with a token after the last action: its gains still belong to the game)
        cut = next((i for i, e in enumerate(events) if i > last and (e.type == "finalScoring" or (e.type == "getBonuses" and isinstance(e.args, dict)
                    and str(e.args.get("card_id")) not in played and e.args.get("source") not in ("buying sponsor card", "playing sponsor from reputation range")))), None)
        if cut is not None:
            events = events[:cut]
    real = [e for e in events if not e.type.startswith("gameStateChange")]
    if real and not any(e.type == "chooseActionCard" for e in real) and all(e.type in ("discardTokens", "slideMeeples") for e in real):
        for e in real:                                       # a free action between the turns: a notepad token (Extra Shift) used and the worker that comes back
            a = e.args if isinstance(e.args, dict) else {}
            if e.type == "discardTokens" and any(m["type"] == "bonus-extra-shift" for m in a.get("meeples") or []):
                actions.append(Action(seat, "use_token", {"token": "bonus-extra-shift"}))
            elif e.type == "slideMeeples" and "worker(s) back" in e.log:
                actions.append(Action(seat, "choose_effect", {"worker": int(a["meeples"][0]["id"])}))
            else:
                return "free action not supported"
            moves.append(move_of[e.order])
            orders.append(e.order)
        return TurnPlan(actions, moves, False, orders=orders)
    chose = False
    cleanup_type = None
    xdelta = 0
    spend = 0
    unpaid = t1_in = 0
    paid_total = 0                                      # (X tokens paid for the strength of every card choice of the turn: a Multiplier repetition pays its own, 618288190 turn 48)
    built = False
    chosen = None
    variant_of_chosen = 0
    played: set[str] = set()
    in_break = False
    break_player = None                                  # the player who plays a sponsor in the break
    boosts: list = []
    revealed: list = []
    flags: dict = {}
    venomous: set = set()                                # animals played with Venom / Constriction
    m9_continent = None                                  # map 9: the continent whose marker was just removed
    reef_cards = None                                    # the animals whose Reef Dweller effects were activated by a project
    hire_choice = False                                  # a takeBonus announced the hire of the conservation 2 choice
    t1_card = None                                       # map T1: the hand card discarded for +1 strength before the action card is chosen
    person_open = False                                  # map 14: the person sponsor of the income slot is played by the engine itself
    printed_seen: set = set()
    played_in_break: set = set()                        # sponsors played after the break started (a sponsor played earlier in the turn paid its printed gain then: 776662847 turn 10)
    marketing_open = False                               # a bonus-sponsor / sponsor token announced a Marketing effect: the next sponsor played is its choice
    gained: set = set()
    assoc = _AssocMap(seat, lambda act, ev: add(act, ev))
    if any(x.type == "discardTokens" and "multiplier" in x.log for x in events) and 0 < sum(1 for x in events if x.type == "chooseActionCard") < 2:      # (a skipped action repeated with the token has no card choice at all: see below)
        return "multiplier token used without a second action in the log (ISSUES.md)"       # the repetition is not visible in the log

    def add(act: Action, e: Event) -> None:
        actions.append(act)
        moves.append(move_of[e.order])
        orders.append(e.order)

    def free_sponsor(ev) -> bool:
        """A sponsor played with a token before any action card is chosen: its gains (a reputation track bonus ...) are those of a Sponsors action (665716566 turn 45)."""
        return chosen is None and any(x.type == "playSponsor" for x in events[:events.index(ev)])

    for e in events:
        a = e.args
        t = e.type
        if t == "startBreak":
            in_break = True
            continue
        if in_break and t == "playSponsor" and isinstance(a, dict) and a.get("player_id") is not None and str(a["player_id"]) in seat_of:
            played_in_break.add(_key(a["card"]["id"])) if isinstance(a.get("card"), dict) and a["card"].get("id") else None
            break_player = seat_of[str(a["player_id"])]                  # a sponsor played in the break (a Sponsor token / placement bonus): its icons go into this player's zoo, not the zoo of the player whose turn it is
        if t == "getBonuses" and isinstance(a, dict) and a.get("card_id") and a.get("player_id") is not None and _key(a["card_id"]) in TRIGGER_GAINS                 and set(a.get("bonuses") or {}) <= {"appeal", "money", "xtoken", "conservation"} and str(a["player_id"]) in seat_of:
            k_ = _key(a["card_id"])
            owner_ = seat_of[str(a["player_id"])]
            got_ = dict(a["bonuses"])
            units = _trigger_units(k_) if k_ != "S227" else {"appeal": max(1, got_.get("appeal", 1))}          # (one line per animal for the Waza Special Assignment: 2 or 4)
            if k_ in played and k_ not in printed_seen:                  # the sponsor was just played: its printed gain comes first and the engine pays it with the play
                printed_seen.add(k_)
                for r_, n_ in _printed_amounts(k_).items():
                    if r_ in got_:
                        got_[r_] -= n_
            made = False
            for res_, total_ in got_.items():
                unit_ = units.get(res_)
                if unit_ and total_ >= unit_ and not (k_ == "S251" and owner_ != (break_player if in_break and break_player is not None else seat)):          # (the Polar Bear Exhibit pays by itself for a bear in the other zoo)
                    for _ in range(max(1, total_ // unit_)):
                        add(Action(owner_, "choose_effect", {"apply": "gain", "res": res_, "trigger": k_}), e)      # (a trigger: an effect of the owner's own; "from" tells which one when several are pending)
                    made = True
            if made or all(v_ <= 0 for v_ in got_.values()):
                continue
        if t == "fillPool" and not in_break and chose:
            idx_ = events.index(e)
            rest_ = []
            for x_ in events[idx_ + 1:]:
                if x_.type == "actionCardCleanup":
                    break
                rest_.append(x_)
            if not any(x_.type == "actionCardCleanup" for x_ in events[:idx_]) and any(x_.type == "snapCard" for x_ in events[:idx_]) and any(x_.type == "snapCard" for x_ in rest_):
                add(Action(seat, "choose_effect", {"refill": True}), e)      # the display was refilled between two snaps: the player chose it (Snapping 2; 881630407 turn 61)
            continue
        if t == "getBonuses" and isinstance(a, dict) and a.get("source") == "Map 13 quarter bonus":      # a covered area pays (when it is covered and in every break): an effect to resolve
            for res in a["bonuses"]:
                add(Action(seat_of[str(a["player_id"])], "choose_effect", {"apply": "gain", "res": res}), e)
            continue
        if in_break and t == "getBonuses" and isinstance(a, dict) and a.get("source") == "map income":          # an effect of its own, in the player's order (dropped when the map has none)
            add(Action(seat_of[str(a["player_id"])], "choose_effect", {"apply": "income_map"}), e)
            continue
        if in_break and t == "getBonuses" and isinstance(a, dict) and a.get("card_id") and _key(a["card_id"]) == "S276" and "appeal" in (a.get("bonuses") or {}):
            add(Action(seat_of[str(a["player_id"])], "choose_effect", {"apply": "gain", "res": "appeal"}), e)       # Landscape Gardener played in the break: the appeal for the pavilions is an effect of its own
            continue
        if in_break and t == "getBonuses" and isinstance(a, dict) and not a.get("source") and a.get("card_id") and _key(a["card_id"]) in __import__("ark_nova.engine.breaks", fromlist=["INCOME_SPONSORS"]).INCOME_SPONSORS:
            k_ = _key(a["card_id"])
            res_ = _INCOME_RESOURCE[k_]
            if set(a["bonuses"]) != {res_}:
                continue                                              # (a printed gain of the sponsor, not its income)
            if k_ in played and k_ in played_in_break and k_ not in printed_seen and res_ in _printed_keys(k_):
                printed_seen.add(k_)                                  # (the printed gain of a sponsor played in the break: the engine pays it with the play)
                continue
            add(Action(seat_of[str(a["player_id"])], "choose_effect", {"apply": "income_sponsor", "source": _key(a["card_id"])}), e)      # a sponsor's break income: an effect of its own
            continue
        if in_break and t == "getBonuses" and isinstance(a, dict) and a.get("source") == "kiosk income":
            add(Action(seat_of[str(a["player_id"])], "choose_effect", {"apply": "income_kiosk"}), e)
            continue
        if in_break and t == "getBonuses" and isinstance(a, dict) and a.get("source") == "appeal income":     # the appeal income is an effect: appeal gained before it counts
            add(Action(seat_of[str(a["player_id"])], "choose_effect", {"apply": "income_appeal"}), e)
            continue
        if in_break:                                   # the break (engine.breaks): only the hand limit discard is a decision
            if t == "pDiscardCards" and "adapt effect" in e.log:                  # map 12: the Adapt of the income hex (the cards drawn and the one discarded)
                add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"discard": sorted(_key(c["id"]) for c in a["cards"])}), e)
                continue
            if t == "pDrawCards" and "adapt effect" in e.log:
                continue
            if t == "pDiscardCards" and "You pouch" in e.log:                                   # the Pouch space of the income (maps 7 / 7a): a card under the map
                for c in a["cards"]:
                    add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"card": _key(c["id"]), **({"psrc": _key(a["pouch"])} if isinstance(a.get("pouch"), str) and a["pouch"][:1] in "AS" else {})}), e)          # (a card of the zoo that the log names: the Pouch of a sponsor, not the map's, 762482235 turn 63)
                continue
            if t == "pDiscardCards" and "You discard" in e.log and "scoring" not in e.log and "(" not in e.log.split("${card_names}")[-1]:
                add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect",
                           {"cards": sorted(_key(c["id"]) for c in a["cards"])}), e)
                continue
            if t == "discardCardsOnDisplay" and "Shark Attack" in e.log:                  # map 14: the free enclosure of the income covers a Shark Attack hex
                hit_ = [_key(c["id"]) for c in a["cards"]] + [_key(c["id"]) for x in events[events.index(e) + 1:events.index(e) + 3] if x.type == "markAssign" for c in x.args["cards"]]      # (a marked card of the attack goes to the mark's owner: 856281778 turn 51)
                add(Action(seat_of[str(a.get("player_id") or e.player)], "choose_effect", {"cards": sorted(hit_)}), e)
                continue
            if t == "discardCardsOnDisplay" and "expedition" in e.log:                       # Marine Research Expedition played in the break: a person sponsor sent away
                add(Action(seat_of[str(a.get("player_id") or e.player)], "choose_effect", {"send": _key(a["cards"][0]["id"])}), e)
                continue
            if t == "discardCardsOnDisplay" and "Wave bonus placement" in e.log:
                add(Action(seat_of[str(a.get("player_id") or e.player)], "choose_effect", {"apply": "wave"}), e)
                continue
            if t == "discardCardsOnDisplay" and " digs " in e.log and a.get("cards"):          # a Digging in the break (the Rescue Station's special digging, a placement bonus of the free enclosure): a card of the display
                add(Action(seat_of[str(a.get("player_id") or e.player)], "choose_effect", {"display": _key(a["cards"][0]["id"])}), e)
                continue
            if t == "addMeeples" and any(m.get("type") == "Multiplier" for m in a.get("meeples") or []) and a.get("actionCard"):
                add(Action(seat_of[str(a.get("player_id"))], "choose_effect", {"multiplier": parse_action_type(a["actionCard"]["type"])[0]}), e)      # map 4: the Multiplier of the free enclosure's hex
                continue
            if t == "discardTokens" and any(m["type"] in ("bonus-sponsor-gray", "bonus-extra-shift") for m in a.get("meeples") or []):
                m = next(m for m in a["meeples"] if m["type"] in ("bonus-sponsor-gray", "bonus-extra-shift"))          # a token of the notepad used in the break
                add(Action(seat_of[str(m["pId"])], "use_token", {"token": m["type"]}), e)
                continue
            if t == "slideMeeples" and e.log == "" and a.get("meeples") and a["meeples"][0].get("pId") is not None and _bonus_tile(seat_of.get(str(a["meeples"][0]["pId"]), seat), a["meeples"][0]) is not None:
                add(_bonus_tile(seat_of[str(a["meeples"][0]["pId"])], a["meeples"][0]), e)          # the tile of a Partner-Zoo / university placement bonus of the free enclosure
                continue
            if t in ("getBonuses", "discardTokens", "slideMeeples", "addMeeples", "discardCardsOnDisplay", "fillPool", "finishBreak",
                     "updateBreakDiscardSelection", "markAssign", "gainMarked"):
                continue
            if t == "buyBuilding" and "adds" in e.log:                  # the free enclosure of a map bonus space (size 2)
                b = a["building"]
                add(Action(seat_of[str(a["player_id"])], "place_building", {"type": b["type"], "x": b["x"], "y": b["y"], "rotation": b.get("rotation", 0)}), e)
                continue
            if t == "snapCard" or (t == "pDrawCards" and e.log == "You draw ${card_names} from the deck"):         # a card taken as income (map bonus space, Science Lab): either player
                who = seat_of[str(a.get("player_id") or e.player)]
                if t == "pDrawCards" and (_draw_after_rescue(events, e) or (nxt_event(events, e) is not None and nxt_event(events, e).type == "buyAnimal"
                                                                           and (nxt_event(events, e).args["card"] or {}).get("location") == "rescueStation" and not nxt_event(events, e).args.get("fromDisplay"))):          # (a rescue from the display draws nothing: the draw before it is a placement bonus, 869352683 turn 69)
                    continue                                         # the card drawn for a rescued hand card (map 10): the engine draws it itself (855033887 turn 57)
                if t == "pDrawCards":
                    add(Action(who, "take_cards", {"mode": "deck", "count": 1}), e)
                else:
                    for c in a["cards"]:
                        add(Action(who, "take_cards", {"mode": "range" if "reputation range" in e.log else "snap", "card": _key(c["id"])}), e)
                continue
        if chosen == "association" and cleanup_type is None and t not in ("chooseActionCard", "actionCardCleanup"):
            r = assoc.handle(e)
            if isinstance(r, str):
                return r
            if r is not _NOT_HANDLED:
                continue
        if t == "pDiscardCards" and "Map T1 effect" in e.log and (not chose or any(x.type == "chooseActionCard" for x in events[events.index(e) + 1:])):      # (before a Multiplier repetition too)
            t1_card = _key(a["cards"][0]["id"])
            add(Action(seat, "t1_discard", {"card": t1_card}), e)          # (a move of its own, as BGA logs it: the +1 waits for the card choice)
            continue
        if t == "chooseActionCard":
            chose = True
            chosen, variant_of_chosen = parse_action_type(a["actionCard"]["type"])
            hypnotised = str(a["actionCard"].get("pId")) != str(a.get("player_id"))       # an action card of the other player (Hypnosis)
            assoc.variant, assoc.level = variant_of_chosen, int(a["actionCard"]["level"])
            spend = int(a["strength"]) - int(a["actionCard"]["strength"])
            if spend < 0:                                  # Constriction tokens: -2 strength each (the engine knows the tokens)
                spend += 2 * ((-spend + 1) // 2)               # (a token takes 2: -2 is one token and nothing paid, -1 one token and 1 paid, -4 two tokens ...)
            before = events[:events.index(e)]
            for i_prev in range(len(before) - 1, -1, -1):           # (only what was paid since the previous action card of this chain)
                if before[i_prev].type == "chooseActionCard":
                    before = before[i_prev + 1:]
                    break
            paid = -sum((x.args.get("bonuses") or {}).get("xtoken", 0) for x in before
                        if x.type == "getBonuses" and isinstance(x.args, dict) and x.args.get("source") == "increasing card strength")
            t1_in = 1 if t1_card else 0                    # (the strength difference includes the +1 of the Map T1 discard)
            if paid > spend - t1_in:                       # (BGA sometimes reports the card with the strength it has after paying)
                spend = paid + t1_in
            unpaid = max(0, spend - paid - t1_in)      # strength the log shows without X tokens: map 12 (AI) conceals low strengths, the harness checks it
            add(Action(seat, "choose_action_card", {"type": chosen, "spend": spend - unpaid - t1_in, **({"unpaid": unpaid} if unpaid else {}),
                                                    **({"hypnosis": True} if hypnotised else {})}), e)
            paid_total += spend - unpaid - t1_in
            t1_card = None                                 # (the discard counts for this action only: a Multiplier repetition pays its own strength)
        elif t == "getBonuses" and isinstance(a, dict):
            b = a.get("bonuses") or {}
            if a.get("source") == "Map 1 bonus" and set(b) == {"appeal"}:
                add(Action(seat, "choose_effect", {"apply": "gain", "res": "appeal"}), e)                  # the Observation Tower
            if a.get("source") == "Cards4 effect" and b.get("money", 0) < 0 and not any(
                    x.type == "actionCardCleanup" and "Clever" in __import__("ark_nova.replay.view", fromlist=["render_log"]).render_log(x.log, x.args) for x in events[events.index(e):]):
                add(Action(seat, "choose_effect", {"type": chosen}), e)       # Clever Cards: paid, but the card that goes to slot 1 is the one just used (no move in the log)
            if a.get("source") == "Animals3 ability" and chosen == "animals":              # Discount Animals, level II: 2 money for 1 appeal
                add(Action(seat, "choose_effect", {"apply": "pay_appeal"}), e)
            if "(Trade ef" in e.log and chosen == "sponsors":                       # Money Sponsors (1): trade an X token or money for money, an X token, a reputation
                op = ("rep_x" if b.get("xtoken", 0) < 0 else "rep_money") if "reputation" in b else ("trade_money" if b.get("xtoken", 0) < 0 else "trade_x")
                add(Action(seat, "sponsor_side", {"op": op}), e)
            if peaceful and chosen == "animals" and not a.get("card_id") and not a.get("source") and set(b) == {"money"} \
                    and any(n == "Pilfering 1" for k in played for n in _ability_names(k)):
                add(Action(seat, "choose_effect", {"apply": "gain", "res": "money"}), e)                   # peaceful Pilfering 1: 3 money
            if a.get("source") == "Iconic animal" and set(b) == {"appeal"}:
                add(Action(seat, "choose_effect", {"apply": "gain", "res": "appeal"}), e)                  # Iconic Animal: an effect of its own, counted when it is resolved
            if chosen == "association" and not a.get("card_id") and set(b) == {"reputation"} and str(a.get("source", "")).endswith("Management Plan"):
                pk_ = next((k_ for k_, c_ in data.cards_by_key().items() if c_.get("card_type") == "project" and str(c_.get("name", "")).upper() == str(a.get("source")).upper()), None)
                add(Action(seat, "choose_effect", {"apply": "gain", "res": "reputation", **({"trigger": pk_} if pk_ else {})}), e)              # a Management Plan's reputation per icon: counted when it is resolved, in the order the log shows (838437200 turn 68)
            if a.get("source") == "Inventive" and set(b) == {"xtoken"}:
                add(Action(seat, "choose_effect", {"apply": "gain", "res": "xtoken"}), e)                  # Inventive / peaceful Venom: X tokens
            if chosen == "association" and a.get("card_id") and _key(a["card_id"])[:1] == "A" and _key(a["card_id"]) not in played:       # Activate Reef: the effects of the animals of one aquarium
                if reef_cards is None:
                    reef_cards = []
                    add(Action(seat, "choose_effect", {"apply": "reef"}), e)
                reef_cards.append(_key(a["card_id"]))
            if chosen in ("animals", "association") and a.get("card_id") and _key(a["card_id"])[:1] == "A"                     and set(b) <= {"appeal", "reputation", "conservation", "money"}:
                for res in b:                                      # printed gains and Reef Dweller gains: effects of their own
                    add(Action(seat, "choose_effect", {"apply": "gain", "res": res}), e)
            if chosen in ("sponsors", "association", "animals") or (chosen is None and any(x.type == "playSponsor" for x in events[:events.index(e)])):          # (also a sponsor played with a token before the card is chosen)
                if a.get("card_id") and _key(a["card_id"]) in ("S276", "S256") and "appeal" in b:
                    add(Action(seat, "choose_effect", {"apply": "gain", "res": "appeal", "trigger": _key(a["card_id"])}), e)       # Landscape Gardener (the pending gain that belongs to this sponsor: another animal's appeal may be pending too, 664374722 turn 48): the appeal for the pavilions is an effect of its own, in the order the log shows (Water Playground: its appeal comes after the building)
                elif a.get("card_id"):
                    pass                                         # a gain of another card of the zoo (Geologist, Hydrologist, Science Lab ...): the engine computes it, the state comparison checks it
                else:
                    if seat_of.get(str(a.get("player_id"))) != seat:
                        return "effect for the other player"
                    if a.get("source") in ("Hypnosis", "Pilfering"):
                        return "ability of an animal of the other player (Venom / Constriction / ...)"
                    if a.get("source") not in _SPONSOR_SOURCES and chosen != "association":      # (association: universities, partners, project names)
                        return f"unsupported sponsors source {a.get('source')}"
            if a.get("source") == "Venom":                       # the 2 money of a Venom token that was not removed this turn
                xdelta += 0
                if (b.get("money") or 0) < 0 and str(a.get("player_id")) in seat_of:
                    add(Action(seat_of[str(a["player_id"])], "pay_venom", {}), e)          # the player pressed "pay Venom" (when it happens, 808330821 turn 58)
            elif not set(b) <= _RESOURCE_BONUSES or (set(b) != {"xtoken"} and not built and chosen not in ("sponsors", "association", "animals")
                                                     and not (a.get("source") in _SPONSOR_SOURCES | {"Cards4 effect"} and a.get("source") is not None) and not a.get("card_id")
                                                     and not _is_space_reward_gain(events, e)):
                return f"unsupported bonus {sorted(b)}"
            if a.get("source") not in ("triggering break", "reputation track bonus", "placement bonus", "maxing out reputation", "map bonus space", "last worker bonus") and not a.get("card_id"):
                xdelta += b.get("xtoken", 0)                      # (X tokens that the engine grants itself do not count)
            if chosen in ("animals", "association") and not a.get("card_id") and "trades" in e.log and "(Trade ef" in e.log:
                add(Action(seat, "choose_effect", {"trade": "money" if b.get("xtoken", 0) < 0 else "xtoken"}), e)
            elif chosen == "animals" and a.get("source") == "Glide effect":
                add(Action(seat, "choose_effect", {"gain": "appeal" if "appeal" in b else "reputation"}), e)
        elif t == "pDrawCards" and a.get("source") == "Map 14 effect":
            pass                                                     # the person sponsor of the Lagoon: the engine finds it itself
        elif t == "pDrawCards" and e.log == "You draw ${card_names} from the deck" and _draw_after_rescue(events, e):
            pass                                                     # the card drawn for a rescued hand card, logged after the animal's own gains (a Meerkat Den: 837771519 turn 60)
        elif t == "pDrawCards" and e.log == "You draw ${card_names} from the deck" and (nxt_event(events, e) is not None and nxt_event(events, e).type == "buyAnimal" and nxt_event(events, e).args["card"].get("location") == "rescueStation" and not nxt_event(events, e).args.get("fromDisplay")):
            pass                                                     # the card drawn for a rescued hand card: the engine draws it itself
        elif t == "pDiscardCards" and e.log.startswith("You sell") and (a.get("bonuses") or {}).get("money") == 3 and len(a.get("cards") or []) == 1:
            add(Action(seat_of[str(e.player or a.get("player_id"))], "harbor_sell", {"card": _key(a["cards"][0]["id"])}), e)      # map 4 Commercial Harbor: at any time of the turn, also before the action card is chosen
        elif (chosen in ("sponsors", "association", "animals", "build") or free_sponsor(e) or (chosen == "cards" and (_special_card_event(e) or flags.get("dig")))) and t in ("pDrawCards", "snapCard", "pDiscardCards"):
            why = _sponsor_cards(e, seat, seat_of, add, revealed, flags)
            if why:
                return why
        elif t in ("pDrawCards", "snapCard", "pDiscardCards") and chosen != "cards":
            return f"card effect ({t}) outside the Cards action"       # e.g. a card from a placement bonus: not implemented yet
        elif t == "pDrawCards":
            if "from the deck" not in e.log or a.get("scoringCard"):
                return f"unsupported draw: {e.log[:40]}"
            add(Action(seat, "take_cards", {"mode": "deck", "count": len(a["cards"])}), e)
        elif t == "snapCard":
            mode = "range" if "reputation range" in e.log else "snap"
            for c in a["cards"]:
                add(Action(seat, "take_cards", {"mode": mode, "card": _key(c["id"])}), e)
        elif t == "pDiscardCards" and e.log.startswith("You sell") and (a.get("bonuses") or {}).get("money") == 3 and len(a["cards"]) == 1:
            add(Action(seat_of[str(e.player or a.get("player_id"))], "harbor_sell", {"card": _key(a["cards"][0]["id"])}), e)      # map 4 Commercial Harbor
        elif t == "moveAnimal":                                       # an animal moves into a newly built special enclosure and frees the one it left
            bl = a.get("buildings") or []
            if not bl:
                return "moved animal without a freed enclosure"
            add(Action(seat_of[str(a.get("player_id"))], "choose_effect", {"move": _key(a["card"]["id"]), "from": [bl[0]["x"], bl[0]["y"]],
                                                               **_cubes(bl + [a.get("building")])}), e)
        elif t == "pStoreCard":                                       # map 11: a card of the hand goes into the storage
            add(Action(seat_of[str(e.player or a.get("player_id"))], "choose_effect", {"store": _key(a["cards"][0]["id"])}), e)
        elif t == "pDiscardCards":
            if e.log != "You discard ${card_names}":            # selling / pouching / keep-and-discard effects are not the Cards discard
                return f"unsupported discard: {e.log[:30]}"
            add(Action(seat, "discard_cards", {"cards": sorted(_key(c["id"]) for c in a["cards"])}), e)
        elif t == "buyAnimal" and a["card"].get("location") == "rescueStation":
            add(Action(seat, "choose_effect", {"display" if a.get("fromDisplay") else "hand": _key(a["card"]["id"]), "rescue": True}), e)       # map 10 Rescue Station
        elif t == "buyAnimal":
            bs = a.get("buildings") or []
            if len(bs) > 1 and not all("aquarium" in b["type"] or b["type"] == "underwater-tunnel" for b in bs):
                return "animal played with an unusual enclosure list"      # (an aquarium animal can take its spaces in several aquariums: the first one is the anchor)
            played.add(_key(a["card"]["id"]))
            for ab in data.cards_by_key()[_key(a["card"]["id"])].get("abilities") or []:
                if ab["keyword"]["name"] in ("Venom", "Constriction"):
                    venomous.add(_key(a["card"]["id"]))
                if ab["keyword"]["name"].startswith("Boost: "):
                    boosts.append({"Association": "association", "Sponsors": "sponsors", "Animal": "animals", "Card": "cards",
                                   "Building": "build"}[ab["keyword"]["name"][7:]])
            add(Action(seat, "play_animal", {"card": _key(a["card"]["id"]), "from_display": bool(a.get("fromDisplay")),
                                             **({"x": bs[0]["x"], "y": bs[0]["y"]} if bs else {"flock": True}), **_cubes(bs)}), e)
        elif t == "releaseAnimal":
            bl = [b_ for b_ in a.get("buildings") or [] if "x" in b_]      # (a release that frees no enclosure lists {"type": "empty"}: 715758234)
            add(Action(seat, "choose_effect", {"release": _key(a["card"]["id"]), **({"building": [bl[0]["x"], bl[0]["y"]]} if bl else {}),
                                                         **({"also": [[b_["x"], b_["y"]] for b_ in bl[1:]]} if len(bl) > 1 else {}), **_cubes(bl)}), e)      # (the log may name several enclosures that were emptied)    # Release projects
        elif t == "wazaSpecial":
            add(Action(seat, "choose_effect", {"waza": a["type"]}), e)
        elif t == "reconstructionRemove":
            add(Action(seat, "choose_effect", {"remove": sorted([b["x"], b["y"]] for b in a["buildings"])}), e)
        elif t == "reconstructionPlaceBack":
            b = a["building"]
            origin = next(([m["x"], m["y"]] for e_ in events if e_.type == "reconstructionRemove" for m in (e_.args.get("buildings") or []) if m.get("id") == b.get("id")), None)
            add(Action(seat, "place_building", {"type": b["type"], "x": b["x"], "y": b["y"], "rotation": b.get("rotation", 0), **({"placeback": origin} if origin else {})}), e)
        elif t == "playSponsor" and (chosen != "sponsors" or marketing_open or in_break):       # Marketing (animal ability, bonus-sponsor token, a placement bonus in the break): a sponsor of the hand for money
            played.add(_key(a["card"]["id"]))
            if _key(a["card"]["id"]) in prog.HIRE_WORKER:
                assoc.auto_hire = True                                 # (Talented Communicator hires the worker that follows, it is not a notepad bonus)
            add(Action(seat_of[str(a["player_id"])] if in_break and a.get("player_id") is not None else seat, "choose_effect", {"card": _key(a["card"]["id"])}), e)
            marketing_open = False                                   # (one Marketing effect plays one sponsor: the next one is a play of the action again, 874274513 turn 63)
        elif t == "playSponsor" and flags.get("s4"):                   # Snap Sponsors (4), level II: a card discarded to play a sponsor for money
            played.add(_key(a["card"]["id"]))
            add(Action(seat, "sponsor_side", {"op": "discard_play", "card": flags.pop("s4"), "play": _key(a["card"]["id"])}), e)
        elif t == "playSponsor":
            played.add(_key(a["card"]["id"]))
            add(Action(seat, "play_sponsor", {"card": _key(a["card"]["id"]), "from_display": bool(a.get("fromDisplay"))}), e)
        elif (chosen in ("sponsors", "animals", "build", "cards") or free_sponsor(e) or (chosen == "association" and cleanup_type is not None)) and t == "slideMeeples" and e.log.endswith("gains a new Association worker"):      # (a reputation track bonus during a Build / Cards action too)
            if hire_choice:                                          # the choice at conservation 2 (upgrade or hire)
                hire_choice = False
                add(Action(seat, "choose_effect", {"hire": True}), e)
            # else: Talented Communicator, Full-throated: the worker is hired by the engine itself
        elif t == "slideMeeples" and "worker(s) back" in e.log:
            add(Action(seat, "choose_effect", {"worker": int(a["meeples"][0]["id"])}), e)          # Extra Shift
        elif t == "pUnstoreCard" and a.get("cards"):
            add(Action(seat_of.get(str(a.get("player_id")), seat), "unstore", {"card": _key(a["cards"][0]["id"])}), e)      # a stored sponsor goes back into the hand (a free action)
        elif t in ("pUnstoreCard", "playerConcedeGame"):
            pass                                                     # map 11: the stored animal is played from the storage by the play itself; the end of a conceded game
        elif t == "discardCardsOnDisplay" and "Wave" in e.log and "Wave bonus placement" not in e.log:
            pass                                                     # the Wave icons of a played card / the refill: the engine moves the cards itself (to the discard or a mark owner's hand)
        elif t == "discardCardsOnDisplay" and "rightmost project card" in e.log:
            pass                                                     # the project slots are refilled by the engine
        elif t == "discardCardsOnDisplay" and "Shark Attack" in e.log and not a.get("cards")                 and any(x.type == "markAssign" for x in events[events.index(e):events.index(e) + 3]):
            mk = next(x for x in events[events.index(e):events.index(e) + 3] if x.type == "markAssign")        # the marked card was hit: it goes to the mark's owner, not to the discard
            add(Action(seat, "choose_effect", {"cards": sorted(_key(c["id"]) for c in mk.args["cards"])}), e)
        elif t == "discardCardsOnDisplay" and " digs " in e.log and not a.get("cards")                 and any(x.type == "markAssign" for x in events[events.index(e):events.index(e) + 2]):
            mk = next(x for x in events[events.index(e):events.index(e) + 2] if x.type == "markAssign")             # the marked card that was dug goes to the mark's owner
            add(Action(seat, "choose_effect", {"display": _key(mk.args["cards"][0]["id"])}), e)
        elif chosen in ("animals", "cards") and t == "discardCardsOnDisplay" and not a.get("cards"):
            pass                                                     # nothing discarded: the optional effect is declined
        elif t == "discardCardsOnDisplay" and " digs " in e.log:
            add(Action(seat, "choose_effect", {"display": _key(a["cards"][0]["id"])}), e)
        elif t == "discardCardsOnDisplay" and "Wave bonus placement" in str(a.get("log_text", "")) + e.log + str(a.get("source", "")):
            add(Action(seat_of[str(a.get("player_id") or e.player)], "choose_effect", {"apply": "wave"}), e)      # map 14: a Wave placement bonus
        elif t == "discardCardsOnDisplay" and "expedition" in e.log:
            add(Action(seat_of[str(a.get("player_id") or e.player)], "choose_effect", {"send": _key(a["cards"][0]["id"])}), e)       # Marine Research Expedition: a person sponsor sent away
        elif t == "discardCardsOnDisplay" and "Shark Attack" in e.log:
            hit = [_key(c["id"]) for c in a["cards"]]
            hit += [_key(c["id"]) for x in events[events.index(e) + 1:events.index(e) + 3] if x.type == "markAssign" for c in x.args["cards"]]      # (a marked card of the attack goes to the mark's owner)
            add(Action(seat, "choose_effect", {"cards": sorted(hit)}), e)
        elif t == "increaseSize":
            old, new = a["building"], a["newBuilding"]
            add(Action(seat_of[str(a["player_id"])], "choose_effect", {"building": [old["x"], old["y"]], "x": new["x"], "y": new["y"], "rotation": new.get("rotation", 0)}), e)
        elif t == "cutDown":
            add(Action(seat_of.get(str(a.get("player_id")), seat), "choose_effect", {"building_id": int(a["buildingId"]), **({"size": int(a["size"])} if a.get("size") else {})}), e)
        elif chosen == "animals" and t == "pilferingMoney":
            add(Action(seat_of[str(a["player_id"])], "choose_effect", {"pay": True}), e)
        elif chosen == "animals" and t in ("pilfering", "pilferingCard"):
            pass
        elif t == "markCard" and e.order in CONSUMED_MARKS:
            pass                                                     # the mark of an earlier action, used by that turn
        elif t == "markCard" and not chose:
            pass                                                     # the mark of the previous turn, logged after the turn marker (the harness takes it from here)
        elif t == "markCard":
            for card_ in (list(a["cards"]) if isinstance(a.get("cards"), dict) else [m["location"] for m in a["meeples"]]):      # (one event can mark several cards: two marks pending, 772379557 turn 6)
                add(Action(seat, "choose_effect", {"card": card_[:4] if isinstance(a.get("cards"), dict) else _key(card_), "mark": True}), e)
        elif t in ("gainMarked", "markAssign"):
            pass                                                     # the engine pays / hands over the marked card itself
        elif t == "hypnosis":
            add(Action(seat, "choose_effect", {"apply": "hypnosis"}), e)
        elif t == "discardTokens" and "multiplier" in e.log:
            pass                                                     # a Multiplier token used up by the repetition (the engine removes it)
        elif chosen == "animals" and t == "addMeeples" and ("Venom effect" in e.log or "Constriction effect" in e.log):
            add(Action(seat, "choose_effect", {"apply": "venom" if "Venom" in e.log else "constrict"}), e)
        elif t == "sponsorMagnet":                                   # Sponsor Magnet / Sea Animal Magnet: the engine takes the cards itself (a Symbiosis that copies it is chosen from this note)
            add(Action(seat, "magnet_note", {"ability": "Sea Animal Magnet" if "ea animal" in str(e.log) else "Animal Magnet" if any(str(c.get("id", ""))[:1] == "A" for c in a.get("cards") or []) and not any(str(c.get("id", ""))[:1] == "S" for c in a.get("cards") or []) else "Sponsor Magnet"}), e)
        elif (chosen == "sponsors" or in_break or any(x.type == "playSponsor" and isinstance(x.args, dict) and _key(x.args["card"]["id"]) == "S273" for x in events[:events.index(e)])) and t == "donation":          # (only Publications (S273) gives a donation: played with a Marketing in any action)          # (a sponsor played in the break: Publications, 771855619 turn 55)
            add(Action(seat, "choose_effect", {"donate": True}), e)
        elif t == "advanceBreak" and chosen == "sponsors":
            add(Action(seat, "sponsor_break", {}), e)
        elif t == "buyBuilding":
            b = a["building"]
            if (chosen in ("sponsors", "association", "animals", "build", "cards") or (chosen is None and any(x.type == "playSponsor" for x in events[:events.index(e)]))) and "adds" in e.log and knows_shape(b["type"]):
                pass                                           # (a sponsor played with a token before the card is chosen: its building)
            elif "adds" in e.log or b["type"] not in SIZES:
                return f"unsupported building: {b['type']}"
            built = True
            add(Action(seat, "place_building", {"type": b["type"], "x": b["x"], "y": b["y"], "rotation": b.get("rotation", 0)}), e)
        elif t == "actionCardCleanup" and cleanup_type is not None and "action card" not in e.log:
            if parse_action_type(a["actionCard"]["type"])[0] not in boosts:          # (a Boost to slot 1 is decided by the boost action)
                from ark_nova.replay.view import render_log
                if "Boost effect" in render_log(e.log, e.args):             # a Boost of a reef dweller that the new animal triggered
                    boosts.append(parse_action_type(a["actionCard"]["type"])[0])
                else:
                    add(Action(seat_of.get(str(a.get("player_id")), seat), "choose_effect", {"type": parse_action_type(a["actionCard"]["type"])[0]}), e)          # (a Clever of the other player in the break: 814075010 turn 58)
        elif t == "actionCardCleanup":
            cleanup_type, _ = parse_action_type(a["actionCard"]["type"])
        elif t == "slideMeeples" and e.log == "" and _bonus_tile(seat, a["meeples"][0]) is not None:
            add(_bonus_tile(seat, a["meeples"][0]), e)
        elif t == "takeBonus" and ((a.get("bonus_desc") or {}).get("args") or {}).get("bonus_type") == "bonus-sponsor":
            marketing_open = True                                    # (the choose_effect of the conservation choice follows through the generic takeBonus branch below)
            bd = (a.get("bonus_desc") or {}).get("args") or {}
            if bd.get("bonus_source_type") == "bonus":
                add(Action(seat_of.get(str(a.get("player_id")), seat), "choose_effect", {"bonus_type": "bonus-sponsor", "n": bd.get("bonus_n")}), e)
        elif t == "discardTokens" and a.get("continent"):
            m9_continent = str(a["continent"]).strip("<>").capitalize()          # map 9: "removes <EUROPE> marker from their map"
        elif t == "takeBonus" and a.get("source") == "Map 9 effect":
            bd = (a.get("bonus_desc") or {}).get("args") or {}
            add(Action(seat, "choose_effect", {"continent": m9_continent, "bonus_type": bd.get("bonus_type"), "n": bd.get("bonus_n")}), e)
        elif t == "addMeeples" and any(m.get("type") == "Multiplier" for m in a.get("meeples") or []) and a.get("actionCard"):
            add(Action(seat_of[str(a.get("player_id"))], "choose_effect", {"multiplier": parse_action_type(a["actionCard"]["type"])[0]}), e)      # (dropped when the engine added the token itself)
        elif t == "discardTokens" and any(m["type"] in ("bonus-sponsor-gray", "bonus-extra-shift") for m in a.get("meeples") or []):
            marketing_open = marketing_open or any(m["type"] == "bonus-sponsor-gray" for m in a["meeples"])
            add(Action(seat, "use_token", {"token": next(m["type"] for m in a["meeples"] if m["type"] in ("bonus-sponsor-gray", "bonus-extra-shift"))}), e)
        elif t == "discardTokens" and any(str(m.get("location", "")).startswith("S253") for m in a.get("meeples") or []):
            marketing_open = True                                    # Okapi Stable: a cube pays for a Marketing effect (the engine removes the cube)
        elif t == "discardTokens" and (e.log.startswith("All tokens") or all(m["type"] in ("Venom", "Constriction") or (m["type"] == "fac-generic" and str(m.get("location", "")).startswith("association_")) for m in a.get("meeples") or [])):
            pass                                                     # the Venom / Constriction token of the used card goes (the engine does it), a tile that left the association board
        elif t == "discardTokens" and any(m["type"] == "bonus-ignore-conditions" for m in a.get("meeples") or []):
            pass                                                     # used up by the animal that ignores its conditions (the engine does it)
        elif t == "takeBonus":
            bd = (a.get("bonus_desc") or {}).get("args") or {}
            bt = bd.get("bonus_type")
            if bt == "add-worker" and a.get("source") != "reputation track bonus":
                hire_choice = True
            if bt and bd.get("bonus_source_type") == "bonus" and bt not in ("DISCARD_SCORING", "upgrade-card", "add-worker"):
                add(Action(seat_of.get(str(a.get("player_id")), seat), "choose_effect", {"bonus_type": bt, "n": bd.get("bonus_n")}), e)     # the choice at conservation 5 / 8
            # else: "gets <bonus>" of the reputation track, a map bonus space, ... (the engine grants it, a decision shows up as the events that follow)
        elif t == "upgradeCard":
            add(Action(seat, "choose_effect", {"upgrade": parse_action_type(a["actionCard"]["type"])[0]}), e)
        elif t not in _PASSIVE:
            return f"unsupported event {t}"
    if cleanup_type is None and conceded and chose:
        return TurnPlan(actions, moves, True, orders=orders)             # the game ended in the middle of the turn (the opponent conceded): the action card stays where it is
    kick = next((e for e in events if e.type == "skipTurnOfPlayer"), None)
    if kick is not None and not chose and cleanup_type is None:          # the player ran out of time and was kicked: the turn passes with nothing done
        return TurnPlan([Action(seat_of.get(str(kick.args.get("player_id")), seat), "skip_turn", {})], [move_of[kick.order]], False, orders=[kick.order])
    if cleanup_type is None and not chose and actions and all(x.kind == "harbor_sell" for x in actions):
        return TurnPlan(actions, moves, False, orders=orders)            # Commercial Harbor: a sale after the turn of the player, logged under the marker of the next one (610062035 turn 63)
    if cleanup_type is None:
        return "no cleanup"
    if chose and chosen == "association" and variant_of_chosen == 4 and not any(x.kind in ("association_task", "self_clever") for x in actions):
        actions.append(Action(seat, "self_clever", {}))                  # Self-clever Association: nothing is done, another action follows
        moves.append(moves[-1])
        orders.append(orders[-1])
    if not chose:                                       # the action was skipped: the card goes to slot 1 and gives an X token
        again_ = sum(1 for x in events if x.type == "discardTokens" and "multiplier" in x.log)      # a Multiplier on the card: the skip is repeated, 1 more X token per token (FAQ: "use a x2 token on any Action card to take 2 X-tokens")
        if xdelta not in range(0, 2 + again_):
            return "unexplained X token change"
        cleanup_event = next(e for e in events if e.type == "actionCardCleanup")
        cleanup_order = cleanup_event.order
        mine = {s: pid for pid, s in seat_of.items()}[seat]
        hypnosis = str(cleanup_event.args.get("player_id")) != mine                  # Hypnosis, declined: the card of the other player goes to its slot 1 and the hypnotiser gets the X token
        if hypnosis and xdelta != 1:
            return "unexplained X token change"
        extra = {"hypnosis": True} if hypnosis else {}
        n_skip = 1 if hypnosis else 1 + again_                          # (a Multiplier X-back is one more skip_action each, at the engine's `xback` prompt)
        sold = [i for i, x in enumerate(actions) if x.kind == "harbor_sell"]          # (map 4: a card sold before the skipped action card is still sold, 688371482 turn 51)
        later = [i for i, x in enumerate(actions) if hypnosis and x.kind == "choose_effect" and set(x.args) == {"type"} and orders[i] > cleanup_order]       # (the Clever / Boost of the first action, logged after the hypnosis that was put back: 717818868 turn 65)
        marks = [e for e in events if hypnosis and e.type == "markCard" and e.order > cleanup_order and e.order not in CONSUMED_MARKS and isinstance(e.args.get("cards"), dict) and str(e.args.get("player_id")) in seat_of]
        mark_acts = [Action(seat_of[str(e.args["player_id"])], "choose_effect", {"card": next(iter(e.args["cards"]))[:4], "mark": True}) for e in marks]      # (the hypnotised Mark Animals card that was put back: its mark is the hypnotiser's, logged right after, 673161628 turn 60)
        from ark_nova.replay.view import render_log as _render
        boost_ev = [e for e in events if hypnosis and e.type == "actionCardCleanup" and e.order > cleanup_order and "Boost effect" in _render(e.log, e.args) and str(e.args.get("player_id")) == mine]
        boost_acts = [Action(seat, "choose_effect", {"boost": parse_action_type(e.args["actionCard"]["type"])[0], **({"position": int(e.args["position"])} if e.args.get("position") else {})}) for e in boost_ev]      # (the Boost of an animal played in the turn before, decided here: 736722003 turn 62)
        return TurnPlan([actions[i] for i in sold] + [Action(seat, "skip_action", {"type": cleanup_type, **extra})] * n_skip + [actions[i] for i in later] + boost_acts + mark_acts,
                        [moves[i] for i in sold] + [move_of[cleanup_order]] * n_skip + [moves[i] for i in later] + [move_of[e.order] for e in boost_ev] + [move_of[e.order] for e in marks], False,
                        orders=[orders[i] for i in sold] + [cleanup_order] * n_skip + [orders[i] for i in later] + [e.order for e in boost_ev] + [e.order for e in marks])
    xlimits = sum(1 for i in range(len(events) - 1) if events[i].type == "slideMeeples" and not events[i].log and events[i + 1].type == "midmessage" and "cannot have more than" in (events[i + 1].log or "") and "x-tokens" in (events[i + 1].log or ""))      # the X tokens of the notepad bonus that the player could not gain (already at 5): the message comes right after the cube of the support moves
    xlimits -= sum(1 for sup in assoc.all_supports if isinstance(sup.args.get("bonus"), dict) and sup.args["bonus"].get("type") == "xtoken")          # (a support that shows its X tokens, capped, explains its message: 853928382 turn 81)
    for sup in assoc.all_supports:                                           # a notepad bonus that leaves no trace: the keyword space (3) of the map (Clever, Pouch, Determination, Marketing ...), which is only
        if sup.args.get("bonus") is None:                                   # visible when it is used
            if xlimits > 0:
                sup.args["bonus"] = {"type": "xtoken"}
                xlimits -= 1
            else:
                sup.args["bonus"] = {"slot": 3}
    cleanup_event = next(e for e in events if e.type == "actionCardCleanup")
    if flags.get("s4"):                                    # Snap Sponsors (4), level II: the card was discarded but no sponsor was played for it
        i = sum(1 for o in orders if o <= flags["s4_order"])
        actions.insert(i, Action(seat, "sponsor_side", {"op": "discard_play", "card": flags.pop("s4"), "play": None}))
        moves.insert(i, move_of[flags["s4_order"]])
        orders.insert(i, flags["s4_order"])
    if flags.get("s4snap"):                                # Sponsors (4), level I: a sponsor was discarded and no sponsor was snapped (none in the display: 729229221 turn 9)
        i = sum(1 for o in orders if o <= flags["s4snap_order"])
        actions.insert(i, Action(seat, "sponsor_side", {"op": "discard_snap", "card": flags.pop("s4snap"), "take": None}))
        moves.insert(i, move_of[flags["s4snap_order"]])
        orders.insert(i, flags["s4snap_order"])
    from ark_nova.replay.view import render_log
    boost_events = {parse_action_type(e.args["actionCard"]["type"])[0]: e for e in events
                    if e.type == "actionCardCleanup" and "Boost effect" in render_log(e.log, e.args)}
    for t in boosts:                                       # Boost: X, resolved after the action: slot 1 or 5 is read off the final order
        if t not in boost_events and extra_follows:
            continue                                       # the player acts again: the Boost is decided at the end of the extra action (the log shows it there, if at all)
        at = boost_events.get(t, cleanup_event)            # (in the order of the log: a Clever may follow it)
        i = sum(1 for o in orders if o <= at.order)
        actions.insert(i, Action(seat, "choose_effect", {"boost": t, **({"position": int(at.args["position"])} if t in boost_events and at.args.get("position") else {})}))
        moves.insert(i, move_of[at.order])
        orders.insert(i, at.order)
    if not built and chosen not in ("sponsors", "association", "animals") and xdelta != -paid_total:
        return "unexplained X token change"
    return TurnPlan(actions, moves, True, orders=orders)
