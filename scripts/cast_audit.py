"""Caster view leak audit (docs/casting_plan.md package C7): a random tournament game through `LiveService` + `FakeKeeper`; after every move, the stored views are checked.

    python scripts/cast_audit.py SEED MODE MW MAXMOVES      e.g. python scripts/cast_audit.py 3 random-mirrored 1 1500
    (MODE: random-mirrored / original / free-select / ark960; MW: 1 = Marine Worlds; prints one JSON line: moves and the problems with examples)

Checks after every move:
- the casters' view (role `caster`) holds exactly the two seat views as their players got them, without their decisions and seat states;
- no seat view or log line holds a card that seat may not see, no spectator view or log line a card a spectator may not see (decks, discards, the unused base projects,
  the other seat's hidden cards, the cards inside the open prompt), and the caster view no card of a deck, a discard pile or the unused base projects;
- what the keeper pushed for the seats and the spectators never carries the casters' `seats`.
A card public in the position before the move stays public (a display card that went to the discard pile in the move: its line names it), and a seat's own cards of
the position before are its own (a card it discarded); the casters may see both seats' own cards. Known false alarm: a card drawn and discarded within one move.
`tests/test_cast_audit.py` runs it on a short seed set.
"""
import json
import random
import re
import sys

from ark_nova.engine.state import Phase
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService

KEY = re.compile(r"\b([ASPF]\d{3})(?:_MW)?\b")


def keys_of(obj) -> set:
    return set(KEY.findall(json.dumps(obj)))


def public(st) -> set:
    pub = set(st.display) | set(st.base_projects) | set(st.projects_in_play if isinstance(st.projects_in_play, list) else keys_of(st.projects_in_play))
    for p in st.players:
        for f in ("animals", "sponsors", "released", "rescued", "uni_cards"):
            pub |= keys_of(getattr(p, f, []) or [])
    return pub


def piles(st) -> set:
    """The cards nobody may see: the decks, the discard piles, the base projects not in play."""
    return set(st.main_deck) | set(st.endgame_deck) | set(st.main_discard) | set(st.endgame_discard) | set(st.base_projects_unused)


def own(st, seat) -> set:
    """The hidden cards a seat holds (its own: it may see them, and so may the casters)."""
    p = st.players[seat]
    return set(p.hand) | set(p.endgame_hand) | set(p.stored) | set(p.pouched) | set(p.initial_offer) | keys_of(p.under)


def secret_for(st, seat) -> set:
    """What this viewer (None = a spectator) must not see."""
    s = piles(st)
    for p in st.players:
        if p.seat != seat:
            s |= set(p.hand) | set(p.endgame_hand) | set(p.stored) | set(p.pouched) | set(p.initial_offer) | keys_of(p.under)
    if st.prompt is not None:
        s |= keys_of(st.prompt.args)
    s |= keys_of(st.pending)
    return s - public(st)


def audit(seed: int, mode: str = "random-mirrored", mw: bool = True, maxmoves: int = 1500, undo_p: float = 0.1) -> dict:
    rng = random.Random(seed)
    keeper = FakeKeeper()
    svc = LiveService(keeper, engine_version="audit")
    g = svc.create(marine_worlds=mw, game_mode=mode, tail_seed=seed, tournament={"match_id": "TM0", "tie_to_second": True})
    gid, tokens = g["game_id"], g["tokens"]
    for i, t in enumerate(tokens):
        svc.join(gid, t, f"P{i}")
    problems: dict = {}

    def flag(kind, detail):
        problems.setdefault(kind, {"count": 0, "examples": []})
        problems[kind]["count"] += 1
        if len(problems[kind]["examples"]) < 3:
            problems[kind]["examples"].append(detail)

    moves = 0
    for step in range(maxmoves):
        st = svc._cache[gid].state
        if st.phase is Phase.OVER:
            break
        views = [svc.view(gid, t) for t in tokens]
        movers = [s for s in (0, 1) if views[s].get("decision")]
        if not movers:
            break
        s = rng.choice(movers)
        acts = views[s]["decision"]["actions"]
        rew = [a for a in acts if a["kind"] in ("undo_last", "restart_turn")]
        a = rng.choice(rew) if rew and rng.random() < undo_p else rng.choice([a for a in acts if a["kind"] not in ("undo_last", "restart_turn", "concede")] or acts)
        pushed_from = len(keeper.pushed)
        try:
            svc.move(gid, tokens[s], views[s]["version"], a)
        except Exception as e:                                              # noqa: BLE001
            flag("move refused / crashed", [step, a["kind"], type(e).__name__, str(e)[:120]])
            break
        moves += 1
        new = svc._cache[gid].state
        was_public = public(st)
        stored = {r: keeper.view(gid, r) for r in ("0", "1", "spectator")}
        cast = svc.cast_view(gid)                                            # (made from the two seat views, as the Table object makes it)
        for r in ("0", "1"):
            want = {k: v for k, v in stored[r].items() if k not in ("decision", "seat_state")}
            if cast.get("seats", {}).get(r) != want:
                flag("caster seat differs from the seat's view", [step, r])
        if "decision" in json.dumps(cast) and any("decision" in x for x in cast.get("seats", {}).values()):
            flag("caster view carries a decision", [step])
        if any("seat_state" in x for x in cast.get("seats", {}).values()) or "seat_state" in stored["spectator"]:
            flag("caster or spectator view carries a seat state", [step])
        for r, seat in (("0", 0), ("1", 1), ("spectator", None)):
            leak = keys_of({k: v for k, v in stored[r].items() if k not in ("decision", "seat_state")}) & secret_for(new, seat) - was_public - (own(st, seat) if seat is not None else set())
            if leak:
                flag(f"{r} view shows a hidden card", [step, a["kind"], sorted(leak)[:5]])
        from ark_nova.live.projection import caster_reveal
        shown = keys_of(caster_reveal(stored) or {})                                     # (the cards a seat chooses from: the casters see them like the player, projection.caster_reveal)
        leak = keys_of(cast) & (piles(new) - public(new) - was_public - own(st, 0) - own(st, 1) - shown)
        if leak:
            flag("caster view shows a card of a pile", [step, a["kind"], sorted(leak)[:5]])
        for t, role, payload in keeper.pushed[pushed_from:]:
            if t == gid and (role == "caster" or "seats" in payload):
                flag("a caster view is stored or pushed by the service", [step, role])
    return {"seed": seed, "mode": mode, "mw": mw, "moves": moves, "over": svc._cache[gid].state.phase is Phase.OVER, "problems": problems}


if __name__ == "__main__":
    out = audit(int(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "random-mirrored", (sys.argv[3] if len(sys.argv) > 3 else "1") == "1",
                int(sys.argv[4]) if len(sys.argv) > 4 else 1500)
    print(json.dumps(out))
