"""What the engine says the active player can do at a replay step: the decision (prompt) and a summary of `legal_actions`.

The viewer builds the bar at the top of the page from this (instead of guessing from the log-built state). Only a summary is sent: the kinds
of action with their counts, and for the choice of an action card the cards and the X tokens that can be spent on each.
"""
import re
from ark_nova.names import nice_name
from ark_nova import data
from ark_nova.engine import animal_abilities, venom
from ark_nova.engine.game import apply, free_buttons, legal_actions, venom_unpaid
from ark_nova.engine.state import GameState, Phase, played

FREE = {"use_token", "harbor_sell", "pay_venom", "t1_discard"}            # free actions of the notepad / zoo map: possible at any time, not the decision of the prompt


# the keyword of the card ability that each kind of pending effect comes from (the button is named like the ability: "Perception 2", "Digging 3", ...)
ABILITY_PREFIX = {"digging": "Digging", "scavenge": "Scavenging", "glide": "Glide", "glide_gain": "Glide", "shark": "Shark Attack", "symbiosis": "Symbiosis",
                  "cut_down": "Cut Down", "trade": "Trade", "extra_shift": "Extra Shift", "assertion": "Assertion", "dominance": "Dominance", "pilfer": "Pilfering", "venom": "Venom",
                  "constrict": "Constriction", "jumping": "Jumping", "hypnosis": "Hypnosis", "pouch": "Pouch", "mark": "Mark", "boost": "Boost", "marketing": "Marketing", "sell": "Sunbathing"}
REVEAL_NAME = {"animal": "Hunter", "any": "Perception", "sponsor": "Scuba Dive"}          # what a reveal-and-keep effect is called, by what it may keep


# the placement bonuses (the bonus of a space or a building that a building covers): how the bar names them
PLACEMENT_BONUS = {
    "money": "money", "xtoken": "X token", "reputation": "reputation", "appeal": "appeal", "conservation": "conservation",
    "Worker": "worker", "Multiplier": "multiplier", "Scavenging": "scavenging", "Digging": "digging", "Pouch": "pouch", "Mark": "mark",
    "kiosk": "kiosk", "Clever": "clever", "upgrade-card": "upgrade", "bonus-sponsor": "marketing token", "bonus-extra-shift": "extra shift",
    "bonus-ignore-conditions": "ignore conditions", "bonus-increased-hand": "hand size", "Snapping": "snap", "Partner-Zoo": "partner zoo",
    "Fac": "university", "animal-magnet": "Animal Magnet", "sponsor-person-card": "person sponsor", "Cut Down": "cut down",
    "play-animal-discount": "play an animal for 6 money less", "play-animal-appeal": "play an animal for half its appeal more", "play-animal-ignore": "play an animal and ignore 1 condition",          # (map T2)
}
VALUED = {"money", "xtoken", "reputation", "appeal", "conservation", "Snapping", "Scavenging", "Worker", "Multiplier"}


def placement_bonus_name(bonus: dict) -> str:
    """"Placement bonus: 5 money", "Placement bonus: kiosk" (the bonus of a space or building that the player chooses to take)."""
    t = str((bonus or {}).get("type", ""))
    label = PLACEMENT_BONUS.get(t) or (f"{t} enclosure" if t.startswith("size-") else t.replace("bonus-", "").replace("-", " ").lower()) or "bonus"
    v = (bonus or {}).get("value")
    value = f"{v} " if isinstance(v, int) and v > 0 and (t in VALUED or t == "money") else ""
    return f"Placement bonus: {value}{label}"


def _income_entry(state: GameState, e: dict, who: int) -> dict:
    """The break income buttons say what they pay: {income: {name, res, n}}."""
    k = e.get("kind", "")
    if not k.startswith("income_"):
        return {}
    from ark_nova.engine import breaks, tracks
    try:
        p = state.players[e.get("player", who)]
        if k == "income_appeal":
            return {"income": {"name": "Appeal", "res": "money", "n": tracks.income_from_appeal(p.appeal)}}
        if k == "income_kiosk":
            return {"income": {"name": "Kiosk", "res": "money", "n": breaks.kiosk_income(p)}}
        if k == "income_map":
            return {"income": {"name": "Map", "res": "money", "n": breaks.map_ability_income(state, p)}}
        if k == "income_sponsor":
            inc = breaks.sponsor_income(state, p, only=[e["source"]])
            res = next((r for r in ("money", "xtoken", "appeal", "conservation") if inc.get(r)), "money")
            return {"income": {"name": _card_name(e["source"]), "res": res, "n": inc.get(res, 0)}}
    except Exception:                                                  # (an income the engine cannot count here: the button keeps its plain name)
        return {}
    return {}


def _card_name(key: str) -> str:
    """A card's name as the page writes it ("Federal Grants"), not the data's capitals."""
    c = data.cards_by_key().get(key)
    return nice_name(c["name"]) if c and c.get("name") else str(key)


def _bonus_entry(e: dict) -> dict:
    """The bonus of a placement bonus / a project bonus effect as {type, value}, for the buttons of the bar (a project bonus is stored as {type: value})."""
    b = e.get("bonus")
    if e.get("kind") == "pbonus" and isinstance(b, dict):
        return {"bonus": {"type": b.get("type"), "value": b.get("value")}}
    if e.get("kind") == "project_bonus" and isinstance(b, dict) and len(b) == 1:
        (t, v), = b.items()
        return {"bonus": {"type": t, "value": v}}
    return {}


def effect_name(e: dict) -> str | None:
    """The name of the ability behind a pending effect, as the card writes it ("Perception 2"), None when it is not an ability."""
    kind, src = e.get("kind"), e.get("source")
    if kind == "build" and (e.get("rules") or {}).get("reposition"):
        return "Crane: reposition the enclosure"                                  # BDW2
    if kind == "pbonus":
        return placement_bonus_name(e.get("bonus"))
    if kind == "bonus_animal":                                                    # map T2
        return placement_bonus_name({"type": e.get("type")})
    if kind == "project_bonus" and isinstance(e.get("bonus"), dict) and len(e["bonus"]) == 1:
        (t, v), = e["bonus"].items()
        return placement_bonus_name({"type": t, "value": v}).replace("Placement bonus", "Project bonus", 1)
    if kind == "reveal":
        prefix = REVEAL_NAME.get(e.get("filter", "any"))
        return f"{prefix} {e['x']}" if prefix and e.get("x") is not None else None
    if kind == "magnet":
        return str(e.get("name") or "Magnet")          # (the button of the effect: Sponsor Magnet / Sea Animal Magnet / Animal Magnet)
    if kind == "hypnosis":
        return "Hypnosis"                                                        # (the button of the effect says just that: the cards follow)
    if kind == "ability" and e.get("name"):                                       # a deferred draw (Sprint, Monkey Gang...) is named like its ability
        value = e.get("value")
        return str(e["name"]) if not value or str(value) in str(e["name"]) else f"{e['name']} {value}"
    prefix = "Snapping" if kind == "take" and e.get("snap") else ABILITY_PREFIX.get(kind)          # (an animal's snap: "Snapping 1", its button in the effects bar)
    if prefix is None:
        return None
    card = data.cards_by_key().get(src) if isinstance(src, str) else None
    for ab in (card or {}).get("abilities") or []:
        name = ab["keyword"]["name"]
        if name.startswith(prefix) or name.startswith(prefix.replace(" ", "")):
            value = ab.get("value")
            return name if not value or str(value) in name else f"{name} {value}"
    n = e.get("n") or e.get("x") or (e.get("max") if kind == "sell" else None)          # (Sunbathing of a sponsor: "Sunbathing 2")
    return f"{prefix} {n}" if isinstance(n, int) and n > 1 else prefix


def _shown_name(state: GameState, e: dict) -> str | None:
    """The effect's button name. A game played in the page (fork, sandbox, live): Digging counts down the digs that are left (Digging 4, 3, 2, 1:
    the engine lowers `n` after each dig), owner 2026-12-21. Replays and the log keep the card's name."""
    nm = effect_name(e)
    if nm and e.get("kind") == "digging" and isinstance(e.get("n"), int) and played(state.config) and re.fullmatch(r"Digging \d+", nm):
        return f"Digging {e['n']}"
    return nm


def _unusable_cards(state: GameState, acts: list) -> list:
    """The action cards that offer nothing to do when chosen (Association with no worker left, or nothing the workers could do): the bar greys them out."""
    out = []
    hyp = bool(state.prompt is not None and state.prompt.args.get("hypnosis"))          # (Hypnosis: the same rule for the other player's cards)
    mine = [a for a in acts if a.kind == "choose_action_card" and a.args["type"] == "association" and bool(a.args.get("hypnosis")) == hyp]
    if not mine:
        return out
    for a in mine:                                                       # (any spend of X tokens: more strength may allow a task)
        try:
            new = apply(state, a)
            kinds = {x.kind for x in legal_actions(new)}
        except Exception:                                                # (not known to the engine: leave it usable)
            return out
        ends = new.prompt is None or new.prompt.kind != "association_tasks"
        if not ends and kinds & {"association_task", "donate", "self_clever"}:          # (Self-clever Association I at strength 5 needs no worker: owner 2026-12-21)
            return out
        if ends and new.prompt is not None and new.prompt.kind != "choose_action_card":
            return out                                                   # (effects or another prompt follow: something to do)
    return ["association"]


def _expedition_buttons(state: GameState, pending: list, entry: dict) -> list:
    """Marine Research Expedition is two buttons: Scuba Dive 3 and the expedition (send a person sponsor away, greyed out without one)."""
    e = pending[entry["index"]] if isinstance(entry.get("index"), int) and entry["index"] < len(pending) else {}
    if entry.get("kind") != "expedition" or e.get("kind") != "expedition":
        return [entry]
    owner = e.get("player", 0)
    persons = [s for s in state.players[owner].sponsors if data.cards_by_key().get(s, {}).get("type") == "HUMAN"]
    return [{**entry, "name": "Scuba Dive 3", "option": "scuba", "enabled": True},          # (Scuba Dive first, the expedition second; owner 2026-12-11)
            {**entry, "name": "Expedition", "option": "send", "enabled": bool(persons)}]


def _place_entry(state: GameState, e: dict, who: int) -> dict:
    """What the page needs to show the choices that are made on the zoo map: the bonus of each hex an Archaeologist may take, the enclosures a Cut Down may remove with what they pay,
    the enclosure a Move in goes to."""
    k, p = e.get("kind"), state.players[who]
    try:
        if k == "archaeologist":
            from ark_nova.engine import bonuses
            bd = bonuses._board(p)
            return {"cells": [{"cell": list(c), "bonus": [{"type": b.get("type"), "value": b.get("value")} for b in bd.bonuses[c]]} for c in bonuses.archaeologist_cells(state, p)]}
        if k == "cut_down":
            from ark_nova.engine import build_action
            return {"cuts": [{"building": [b.x, b.y], "type": b.type, "money": build_action.cost(b.type)} for b in p.buildings if b.type.startswith("size-") and not b.occupied]}
        if k == "move_in" and e.get("building"):
            return {"dest": list(e["building"])}
        if k == "extra_shift":                                           # the zones of the association board that hold a worker the player may take back
            zones = {"association_2": "reputation", "association_3": "partner zoo", "association_4": "university", "association_5": "project"}
            return {"workers": [{"worker": t.id, "zone": zones.get(t.location, t.location)} for t in p.tokens if t.type == "worker" and t.location.startswith("association_")]}
        if k == "threshold_bonus":                                       # the bonuses of the conservation space that are left, and the 5 money that is always there (the order of the moves)
            opts = list(state.conservation_options.get(str(e["t"])) or [])
            return {"opts": [[{"type": t_, "value": v_} for t_, v_ in o.items()] for o in opts] + [[{"type": "money", "value": 5}]]}
        if k == "continent":
            from ark_nova.engine import map_rules
            return {"left": map_rules.continents_left(p)}
    except Exception:                                                    # (a map the engine cannot read here: the buttons keep their plain names)
        return {}
    return {}


def _revealed_cards(state: GameState, e: dict) -> dict:
    """The cards of a reveal-and-keep effect, for the lightbox of the page: the topmost cards of the deck (Perception / Hunter / Scuba Dive) or the cards drawn from the discard pile (Scavenging)."""
    if e.get("kind") == "reveal" and isinstance(e.get("x"), int):
        if (state.config.confirm_turns or state.config.reveal_first) and not e.get("revealed"):
            return {}                                                    # (live play, forks, the sandbox: the cards are shown after the effect is activated)
        return {"cards": list(state.main_deck[:e["x"]])}
    if e.get("kind") in ("scavenge", "adapt", "search_discard", "assertion") and played(state.config) and not e.get("revealed"):
        return {}                                                        # (a game played in the page: nothing of the cards before the effect's reveal move, engine/effects.py `SHOWN_FIRST`)
    if e.get("kind") == "search_discard":                                # Horse Whisperer: the player looks through the whole discard pile (a live view never carries it, live/projection.py, so the lightbox reads it here)
        return {"pile": list(state.main_discard)} if played(state.config) else {}
    if e.get("kind") == "scavenge" and e.get("cards"):
        return {"cards": list(e["cards"])}
    if e.get("kind") == "adapt":                                         # Adapt: what each endgame card of the pool (hand + the cards to draw) would score now, for the lightbox's strips
        from ark_nova.engine import endgame
        seat, pool = e.get("player"), list(state.players[e["player"]].endgame_hand) + list(state.endgame_deck[:e.get("draw", e["n"])])
        pts = {}
        for k in pool:
            try:
                pts[k] = {"conservation": endgame.card_points(state, seat, k), "appeal": 0}
            except Exception:
                pass
        return {"pts": pts}
    if e.get("kind") == "endgame_discard":                               # the endgame card to discard (10 conservation / the end): what each card of the hand scores now, on its strip like Adapt's (owner 2026-12-17)
        from ark_nova.engine import endgame
        seat = e.get("player", state.prompt.player if state.prompt else 0)
        pts = {}
        for k in state.players[seat].endgame_hand:
            try:
                pts[k] = {"conservation": endgame.card_points(state, seat, k), "appeal": 0}
            except Exception:
                pass
        return {"pts": pts}
    return {}


def step_options(state: GameState, seat: int | None = None) -> dict | None:
    """What the bar is drawn from. `seat`: a live game gives each player their own (both discard at once in a break: each one sees their own discard); None = the player of the prompt."""
    pr = state.prompt
    if pr is None or state.phase in (Phase.SETUP, Phase.SCORING, Phase.OVER):
        return None
    try:
        acts = [a for a in legal_actions(state) if a.kind not in FREE and (seat is None or a.player == seat)]
    except NotImplementedError:
        return None
    kinds: dict[str, int] = {}
    for a in acts:
        kinds[a.kind] = kinds.get(a.kind, 0) + 1
    victim = animal_abilities.pilfer_victim(state)                       # (a started Pilfering: its victim is the only one who decides, the animal's player has no button until the answer; owner 2026-12-24)
    who = seat if seat is not None else pr.player if victim is None else victim
    if victim is not None and who != victim:
        return None
    out: dict = {"prompt": pr.kind, "seat": who, "kinds": kinds}
    free = free_buttons(state, who)
    if free:
        out["free"] = free                                              # the right dock's buttons of the free actions, paled out when not usable now (engine/game.py `free_buttons`)
    pieces = []
    for a in acts:                                                      # the building pieces that can be placed (the additional kiosk / pavilion of a Build variant first)
        if a.kind != "place_building":
            continue
        piece = {"type": a.args["type"], **({"extra": True} if a.args.get("extra") else {})}
        if piece not in pieces:
            pieces.append(piece)
    if pieces:
        out["pieces"] = sorted(pieces, key=lambda q: not q.get("extra"))
        if pr.kind == "build_place":
            out["build"] = {"variant": pr.args.get("variant", 0), "level": pr.args.get("level", 1), "remaining": pr.args.get("remaining")}
    if any(a.kind == "donate" or (a.kind == "choose_effect" and a.args.get("donate")) for a in acts):          # the price of the donation that can be made now (Publications and X Association discounts, never below 0): the step text shows it
        from ark_nova.engine import association
        out["donation_cost"] = association.donation_cost(state, state.players[who], pr.kind == "association_tasks" and pr.args.get("variant") == 3)
    if pr.kind == "sponsors_play":                                      # the Sponsors action: the sponsors that can be played (the other cards of the hand are greyed out)
        sa = pr.args
        out["sponsors"] = {"hand": [a.args["card"] for a in acts if a.kind == "play_sponsor" and not a.args.get("from_display")],
                           "display": [a.args["card"] for a in acts if a.kind == "play_sponsor" and a.args.get("from_display")],
                           "strength": sa.get("strength"), "left": sa.get("left"), "gain": sa.get("strength", 0) * (2 if sa.get("level", 1) >= 2 else 1),
                           "level": sa.get("level", 1), "variant": sa.get("variant", 0), "side_used": bool(sa.get("side_used")), "bonus": sa.get("bonus", 0), "played": bool(sa.get("played")), "can_break": any(a.kind == "sponsor_break" for a in acts)}
    if pr.kind == "confirm_turn":                                       # Venom was paid this turn (taken back when a token is removed later in it): the note beside Confirm
        fl = state.players[pr.player].flags
        if fl.get("venom_paid") and not fl.get("venom_owed"):
            out["venom_paid"] = venom.VENOM_COST
        if venom_unpaid(state):                                    # no Confirm: the bar says what is missing
            out["venom_short"] = venom.VENOM_COST
    if pr.kind == "animals_play":                                       # the Animals action: the level (from hand / from hand or display) and which animal of how many ("(1/2)", BGA's count)
        from ark_nova.engine import animals_action
        aa, pl = pr.args, state.players[pr.player]
        lvl = animals_action.live_level(pl, aa)
        most = 1 if aa.get("single") else animals_action.max_animals(lvl, aa.get("strength", 0))
        out["animals"] = {"level": lvl, "n": len(aa.get("played", [])) + 1, "max": most}
    if pr.kind == "association_tasks":                                  # the tasks of the Association action that can be done (one entry per kind of task)
        tasks: dict[str, int] = {}
        for a in acts:
            if a.kind == "association_task":
                tasks[a.args["task"]] = tasks.get(a.args["task"], 0) + 1
        from ark_nova.engine import bonuses as _bonuses
        out["association"] = {"tasks": tasks, "strength": pr.args.get("strength"), "left": pr.args.get("left"), "done": len(pr.args.get("done") or []),
                              "level": pr.args.get("level"), "variant": pr.args.get("variant", 0), "free": len(_bonuses.worker_tokens(state.players[pr.player], "reserve"))}          # (the page: Hire Association II's worker counter, the Hire button of level I)          # (done: the tasks already performed in this action; the bar says "must" before the first, "may" after it)
        proj = pr.args.get("project")
        if proj and proj.get("step") == "slot":
            out["association"]["project"] = proj["key"]                 # the project whose slot is chosen ("Which slot of <project>?", its strip on the board can be clicked)
            from ark_nova.engine import association as _assoc, project_effects
            card = _assoc.map_quirks.project_for_table(_assoc.project(proj["key"], state.config.marine_worlds), state.config.table_id)
            out["association"]["slots"] = {str(a.args["slot"]): project_effects.slot_gain_icons(state, who, card, a.args["slot"]) for a in acts if a.kind == "choose_slot"}          # (what each slot gives: the icons of its button, web/js/fork.js)
    if pr.kind == "cards_discard":                                      # discarding: the bar only says how many (the player picks the cards in the hand)
        out["discard"] = {"count": pr.args.get("count", 1), "what": "card"}
    elif pr.kind == "effects":
        mine = [e for e in pr.args.get("pending", []) if e.get("player", pr.player) == who]
        d = next((e for e in mine if e.get("kind") in ("break_discard", "endgame_discard")), None)
        if d is not None:
            out["discard"] = {"count": d.get("n", 1), "what": "card" if d["kind"] == "break_discard" else "endgame card"}
    takes = [a for a in acts if a.kind == "take_cards"]
    if pr.kind == "effects" and (pr.args.get("resume") or {}).get("kind") == "break":
        out["in_break"] = True                                          # (the effects are those of a break: the replay may still be inside the action that ended in it)
    if takes:                                                           # taking cards: the deck and/or the display cards the player may take (the others are greyed out)
        take: dict = {"deck": max([a.args.get("count", 1) for a in takes if a.args["mode"] == "deck"], default=0),
                      "range": [a.args["card"] for a in takes if a.args["mode"] == "range"],
                      "snap": [a.args["card"] for a in takes if a.args["mode"] == "snap"]}
        if pr.kind == "cards_take":
            take.update(remaining=pr.args.get("remaining"), snapping=bool(pr.args.get("snap")), taken=pr.args.get("taken", 0), discard=pr.args.get("discard", 0),
                        snaps_left=pr.args.get("snaps_left", 1), all_at_once=pr.args.get("level") == 1)
        elif pr.kind == "effects":
            e = next((e for e in pr.args.get("pending", []) if e.get("kind") == "take" and e.get("player", pr.player) == who
                      and bool(e.get("snap")) == bool(take["snap"])), None)
            if e is not None:
                take.update(source=e.get("source"), origin=e.get("origin"), is_snap=bool(e.get("snap")), small=bool(e.get("small")), range_only=bool(e.get("range_only")), reef=bool(e.get("reef")))
                if e.get("of"):
                    take.update(of=e["of"], nth=e.get("nth", 1))              # (a bonus of several cards, the conservation tile "3 cards": shown as the Cards action's draw, web/js/action-bar.js `takeBar`)
        out["take"] = take
    if pr.kind == "choose_action_card":
        cards: dict[str, list[int]] = {}
        for a in acts:
            if a.kind == "choose_action_card":
                cards.setdefault(a.args["type"], []).append(a.args.get("spend", 0))
        out["cards"] = {t: sorted(set(v)) for t, v in cards.items()}
        unusable = _unusable_cards(state, acts)
        if unusable:
            out["unusable"] = unusable                                  # (greyed out in the bar: the card can be chosen but nothing could be done with it)
        out["skip"] = sorted({a.args["type"] for a in acts if a.kind == "skip_action" and not a.args.get("hypnosis")})
        out["skip_hypnosis"] = sorted({a.args["type"] for a in acts if a.kind == "skip_action" and a.args.get("hypnosis")})      # (the opponent's card: not the same as the own put-back)
        if pr.args.get("only"):
            out["only"] = list(pr.args["only"])
        if pr.args.get("xback"):
            out["xback"] = True                                         # (a Multiplier after an X-back: only another X-back of this card, or Pass)
        if pr.args.get("hypnosis"):
            out["hypnosis"] = True
    elif pr.kind == "effects":
        pending = pr.args.get("pending", [])
        out["pending"] = [e.get("kind") for e in pending]
        out["effects"] = [{**{k: e[k] for k in ("kind", "res", "n", "source", "optional", "type", "category", "tile", "filter", "label", "cost", "continent", "reef", "t", "snap", "x", "area", "focus", "revealed", "keep_hand", "tag", "small") if k in e and isinstance(e[k], (str, int, bool))},
                           **({"also": {k: v for k, v in e["also"].items() if isinstance(v, int)}} if isinstance(e.get("also"), dict) else {}),          # (a second gain of the same effect: the Explorer's money, shown in its button as appeal | money; owner 2026-12-13)
                           **({"n": sum(b.type == "pavilion" for b in state.players[who].buildings)} if e.get("per_pavilion") else {}),          # (Landscape Gardener: what the button pays if it is clicked now)
                           **_revealed_cards(state, e),
                           **({"name": _shown_name(state, e)} if _shown_name(state, e) else {}),
                           **_bonus_entry(e), **_income_entry(state, e, who), **_place_entry(state, e, who),
                           **({"enabled": False} if e.get("cond") == "no_animals" and any(c.startswith("A") for c in state.players[who].hand) else {}),      # (Hunter Animals: not while the hand holds an animal)
                           "index": i}
                          for i, e in enumerate(pending) if (animal_abilities.pilfer_owner(state, e) if e.get("kind") == "pilfer" else e.get("player", pr.player)) == who]          # (a Pilfering that waits for its start belongs to the player of the animal: without it their bar only had the gains, taken first by force; owner 2026-12-24)
                          # what the player can resolve, in any order (`index`: the one of choose_effect)
        out["effects"] = [b for entry in out["effects"] for b in _expedition_buttons(state, pending, entry)]
    return out
