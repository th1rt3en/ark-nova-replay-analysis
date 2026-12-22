"""Self-play: random legal moves through the engine, to find where a live game could stop (docs/live_game_plan.md 5.5 and section 10, "fuzz").

    python scripts/selfplay.py [--games 30] [--budget 2500] [--seed 1] [--mw] [--mode random-mirrored] [--bdw] [--workers 4] [--venom]
--bdw: the maps of the games are the Board Design Workshop maps BDW1..BDW4 only (docs/bdw_maps.md)
--venom: at the start of some turns the player gets Venom tokens and 0 - 3 money (rare in a random game). Every position with Venom due and less than 2 money that cannot be taken
    back is checked: random play from it, by the legal moves only, must reach a turn that can be confirmed. Counted: moves stopped, turns without a Confirm, unpaid Confirms

Each game is played as a live game is (`confirm_turns`: a turn waits for its confirm; undo and restart are taken now and then). It stops when the game is over, when the
move budget is used, or when the engine fails. Reported: how far the games got, the failures grouped by what failed (an unwritten rule = `NotImplementedError`, anything else =
a bug), and the broken invariants: a card in two places at once, a track out of range, a position in which nobody can move.
"""
import argparse
import collections
import random
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ark_nova.engine.actions import Action  # noqa: E402
from ark_nova.engine import turns, venom  # noqa: E402
from ark_nova.engine.game import IllegalAction, apply, legal_actions, new_game, venom_stopped, venom_unpaid  # noqa: E402
from ark_nova.engine.state import Phase  # noqa: E402

ZONES = ("main_deck", "main_discard", "endgame_deck", "endgame_discard", "display", "projects_in_play")
PLAYER_ZONES = ("hand", "endgame_hand", "animals", "sponsors", "stored", "pouched", "rescued")      # (not `released`: a released animal is also in the discard pile)
REWIND = ("undo_last", "restart_turn")


def invariants(state) -> list[str]:
    """What must hold in every position (cheap checks)."""
    bad = []
    seen: collections.Counter = collections.Counter()
    for z in ZONES:
        seen.update(c for c in getattr(state, z) if c)
    for p in state.players:
        for z in PLAYER_ZONES:
            seen.update(getattr(p, z))
        for cards in p.under.values():
            seen.update(cards)
    dup = [c for c, n in seen.items() if n > 1]
    if dup:
        bad.append(f"a card in two places: {dup[:3]}")
    for p in state.players:
        if not 0 <= p.reputation <= 15:
            bad.append(f"reputation {p.reputation}")
        if not 0 <= p.x_tokens <= 5:
            bad.append(f"x tokens {p.x_tokens}")
        if p.money < 0:
            bad.append(f"money {p.money}")
        if p.conservation < 0:
            bad.append(f"conservation {p.conservation}")
    return bad


def poison(st, rng) -> bool:
    """--venom: the start of a turn: Venom on one or two cards, little money, sometimes 5 X tokens (no card can be put back) or a Constriction."""
    if st.prompt is None or st.prompt.kind != "choose_action_card" or st.prompt.args or st.current_action is not None or st.phase not in turns.PLAYING or rng.random() > 0.35:
        return False
    p = st.players[st.active_player]
    for c in rng.sample(p.action_cards, rng.choice((1, 1, 2))):
        c.tokens = ["Venom"]
    if rng.random() < 0.2:
        free = [c for c in p.action_cards if not c.tokens]
        if free:
            rng.choice(free).tokens = ["Constriction"]
    p.money, p.x_tokens = rng.choice((0, 0, 1, 1, 2, 3)), rng.choice((p.x_tokens, 0, 5))
    st.checkpoint = turns.make_checkpoint(st)
    return True


def reaches_confirm(st, seat: int, rng, tries: int = 400) -> bool:
    """Random play by the legal moves alone gets from here to a turn that can be confirmed."""
    turn = st.turn
    for _ in range(tries):
        x = st
        for _ in range(80):
            acts = legal_actions(x)
            if any(a.kind == "confirm_turn" for a in acts):
                return True
            acts = [a for a in acts if a.kind not in REWIND]
            if not acts:
                break
            groups = collections.defaultdict(list)          # (every kind of move as often as another: hundreds of building places would hide the rest)
            for a in acts:
                groups[(a.kind, a.args.get("mode"), a.args.get("index"), a.args.get("type") if a.kind != "place_building" else None)].append(a)
            x = apply(x, rng.choice(rng.choice(list(groups.values()))))
            if x.turn != turn or x.phase not in turns.PLAYING:
                return True
    return False


def play(seed: int, budget: int, mw: bool, mode: str, bdw: bool = False, venoms: bool = False) -> dict:
    rng = random.Random(seed)
    out = {"seed": seed, "moves": 0, "phase": None, "round": None, "turn": None, "end": None, "failure": None, "venom": collections.Counter()}
    t0 = time.time()
    try:
        st = new_game({"game_mode": mode, "marine_worlds_flag": mw, "confirm_turns": True,
                       **({"map_options": {"bdw": True}, "maps_to_exclude": [m["id"] for m in __import__("ark_nova.data", fromlist=["maps"]).maps()]} if bdw else {})}, ["1", "2"], seed)
        for _ in range(budget):
            if st.phase is Phase.OVER:
                out["end"] = "over"
                break
            if venoms and poison(st, rng):
                out["venom"]["turns"] += 1
            acts = legal_actions(st)
            seat = st.active_player
            if venoms and st.phase in turns.PLAYING and st.prompt is not None and (st.current_action or {}).get("type") != "break" and venom.owes(st.players[seat]):
                stopped = venom_stopped(st)
                out["venom"]["stopped"] += bool(stopped)
                out["venom"]["no confirm"] += venom_unpaid(st)
                short = st.players[seat].money < venom.VENOM_COST
                out["venom"]["unpaid confirm"] += short and any(a.kind == "confirm_turn" for a in acts)
                if short and st.checkpoint is not None and not st.checkpoint["actions"]:
                    out["venom"]["checked"] += 1
                    if not reaches_confirm(st, seat, random.Random(out["moves"])):
                        out["failure"] = ("Venom: no way to a Confirm", f"prompt {st.prompt.kind}, action {(st.current_action or {}).get('type')}, move {out['moves']}")
                        break
            if not acts:
                out["end"] = "no_moves"
                out["failure"] = ("no legal move", f"phase {st.phase.value}, prompt {st.prompt.kind if st.prompt else None}")
                break
            plain = [a for a in acts if a.kind not in REWIND]
            rewind = [a for a in acts if a.kind in REWIND]
            pool = rewind if rewind and (rng.random() < 0.04 or not plain) else plain
            act = rng.choice(pool)
            try:
                st = apply(st, act)
            except IllegalAction as e:
                out["failure"] = ("legal action refused", f"{act.kind}: {e}")
                break
            out["moves"] += 1
            if out["moves"] % 25 == 0:
                bad = invariants(st)
                if bad:
                    out["failure"] = ("invariant", "; ".join(bad))
                    break
        else:
            out["end"] = "budget"
        out["phase"], out["round"], out["turn"] = st.phase.value, st.round, st.turn
    except NotImplementedError as e:
        tb = traceback.extract_tb(sys.exc_info()[2])[-1]
        out["failure"] = ("not implemented", f"{e} ({Path(tb.filename).name}:{tb.lineno})")
    except Exception as e:                                   # noqa: BLE001 (any other failure is a bug to look at)
        tb = traceback.extract_tb(sys.exc_info()[2])[-1]
        out["failure"] = ("exception", f"{type(e).__name__}: {e} ({Path(tb.filename).name}:{tb.lineno})")
    out["seconds"] = round(time.time() - t0, 1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=30)
    ap.add_argument("--budget", type=int, default=2500)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mw", action="store_true")
    ap.add_argument("--mode", default="random-mirrored")
    ap.add_argument("--bdw", action="store_true", help="play on the Board Design Workshop maps only")
    ap.add_argument("--venom", action="store_true", help="Venom tokens and little money at the start of some turns, see above")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    seeds = [a.seed + i for i in range(a.games)]
    with ProcessPoolExecutor(a.workers) as pool:
        results = list(pool.map(play, seeds, [a.budget] * len(seeds), [a.mw] * len(seeds), [a.mode] * len(seeds), [a.bdw] * len(seeds), [a.venom] * len(seeds)))
    ended = collections.Counter(r["end"] or "failed" for r in results)
    print(f"{len(results)} games, budget {a.budget} moves: {dict(ended)}; moves played {sum(r['moves'] for r in results)}; "
          f"the furthest game reached round {max((r['round'] or 0) for r in results)}, turn {max((r['turn'] or 0) for r in results)}")
    if a.venom:
        print("  Venom:", dict(sum((r["venom"] for r in results), collections.Counter())))
    groups: dict = collections.defaultdict(list)
    for r in results:
        if r["failure"]:
            groups[r["failure"]].append(r["seed"])
    for (kind, text), seeds_ in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        print(f"  [{kind}] x{len(seeds_)}: {text}   seeds {seeds_[:6]}")
    if not groups:
        print("  no failure")


if __name__ == "__main__":
    main()
