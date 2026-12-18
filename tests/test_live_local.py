"""Moves played in the browser (docs/live_local_moves_plan.md): the seat state never shows the page what the seat may not see (above all the decks), and a
move the page plays on it gives exactly what the server gives."""
import json
import random

from ark_nova.live import local, projection
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService


def _games(n_games=2, moves=500):
    """(state, seat, action, the server's answer, the seat state before the move) for random moves of random games."""
    for seed in range(n_games):
        svc = LiveService(FakeKeeper(), engine_version="test")
        g = svc.create(marine_worlds=seed % 2 == 0, tail_seed=500 + seed)
        gid, toks = g["game_id"], g["tokens"]
        for i, t in enumerate(toks):
            svc.join(gid, t, f"P{i}")
        rng = random.Random(seed)
        for _ in range(moves):
            views = [svc.view(gid, t) for t in toks]
            movers = [s for s in (0, 1) if views[s].get("decision")]
            if not movers:
                break
            s = rng.choice(movers)
            a = rng.choice([a for a in views[s]["decision"]["actions"] if a["kind"] != "concede"])
            a = {k: a[k] for k in ("player", "kind", "args")}
            st = svc._cache[gid].state
            sd = local.seat_state(st, s)
            pred = local.predict(json.loads(json.dumps(sd)), a, s, svc._cache[gid].names) if sd is not None else None
            yield st, s, a, svc.move(gid, toks[s], views[s]["version"], a), sd, pred


def _all_hidden(cards):
    return all(c == local.HIDDEN for c in cards)


def test_the_seat_state_shows_no_card_the_seat_cannot_see_and_nothing_of_the_decks():
    checked = 0
    for st, s, a, _, sd, _ in _games():
        if sd is None:
            continue
        seen = local._keys(projection.project(st, str(s)), set()) | local._keys(projection.decision(st, s), set())
        assert local._keys(sd, set()) <= seen                                                          # (no card key the view and the decision do not show)
        for d in [sd] + ([sd["checkpoint"]["state"]] if isinstance(sd.get("checkpoint"), dict) and sd["checkpoint"].get("state") else []):
            assert all(_all_hidden(d[k] or []) for k in ("main_deck", "endgame_deck", "main_discard", "endgame_discard", "base_projects_unused"))          # the decks and the discard piles: sizes only (owner 2026-12-18)
            assert d["rng"] == local.RNG and d["seed"] == {"tail_seed": 0, "main_order": [], "endgame_order": []}
            assert _all_hidden(d["players"][1 - s]["hand"]) and _all_hidden(d["players"][1 - s]["endgame_hand"])
        checked += 1
    assert checked > 300


def test_a_move_played_in_the_page_gives_what_the_server_gives_and_deck_moves_go_to_the_server():
    local_n = total = 0
    kinds = set()
    for st, s, a, r, sd, pred in _games():
        total += 1
        if pred is None:
            continue
        local_n += 1
        kinds.add(a["kind"])
        assert len(st.main_deck) == len(sd["main_deck"])                                               # (nothing was drawn: a draw goes to the server)
        strip = lambda v: {k: x for k, x in v.items() if k != "clock"}
        assert json.dumps(strip(pred["view"]), sort_keys=True) == json.dumps(strip(r["view"]), sort_keys=True), a
        assert json.dumps(pred["decision"], sort_keys=True) == json.dumps(r.get("decision"), sort_keys=True), a
        assert pred["label"] == (r.get("label") or ""), a
    assert local_n > 0.7 * total                                                                       # (most moves need nothing the server alone knows)
    assert {"choose_action_card", "place_building", "choose_effect", "undo_last"} <= kinds


def test_a_draw_or_a_reveal_is_never_played_in_the_page():
    for st, s, a, r, sd, pred in _games(n_games=1):
        if pred is not None:
            assert '"?' not in json.dumps(pred["view"]["players"][s]) and '"?' not in json.dumps(pred["decision"])
