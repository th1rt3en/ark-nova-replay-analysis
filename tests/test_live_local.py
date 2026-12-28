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


def test_moves_chained_in_the_page_go_to_the_server_as_one_batch_and_give_its_position():
    """The page plays several moves in a row on its own seat states (each prediction's state is the next one's start) and sends them together (`move_batch`):
    the server's answer is the view and the decision of the last one; a refused move stops the batch with the position after the moves before it."""
    svc = LiveService(FakeKeeper(), engine_version="test")
    g = svc.create(marine_worlds=True, tail_seed=777)
    gid, toks = g["game_id"], g["tokens"]
    for i, t in enumerate(toks):
        svc.join(gid, t, f"P{i}")
    rng = random.Random(3)
    batches = chained = 0
    strip = lambda v: {k: x for k, x in v.items() if k != "clock"}
    for _ in range(250):
        views = [svc.view(gid, t) for t in toks]
        movers = [s for s in (0, 1) if views[s].get("decision")]
        if not movers:
            break
        s = rng.choice(movers)
        sd, dec, version, moves, last = views[s].get("seat_state"), views[s]["decision"], views[s]["version"], [], None
        while sd is not None and len(moves) < 6:                                                   # (as the page does: predict on the state the last prediction gave)
            acts = [a for a in dec["actions"] if a["kind"] not in ("concede",)]
            a = {k: x for k, x in rng.choice(acts).items() if k in ("player", "kind", "args")}
            pred = local.predict(json.loads(json.dumps(sd)), a, s, svc._cache[gid].names)
            if pred is None:
                break
            moves.append({"action": a, "request_id": f"r{version}-{len(moves)}"})
            sd, dec, last = pred["state"], pred["decision"], pred
        if moves:
            r = svc.move_batch(gid, toks[s], version, moves)
            assert r["done"] == len(moves) and r["version"] == version + len(moves)
            assert json.dumps(strip(r["view"]), sort_keys=True) == json.dumps(strip(last["view"]), sort_keys=True)
            assert json.dumps(r.get("decision"), sort_keys=True) == json.dumps(last["decision"], sort_keys=True)
            assert svc.move_batch(gid, toks[s], version, moves)["version"] == version + len(moves)          # (sent again after a lost answer: the moves are in already)
            batches += 1
            chained += len(moves) > 1
            continue
        a = {k: x for k, x in rng.choice([a for a in dec["actions"] if a["kind"] != "concede"]).items() if k in ("player", "kind", "args")}
        svc.move(gid, toks[s], version, a)
    assert batches > 20 and chained > 5
    views = [svc.view(gid, t) for t in toks]
    s = next(s for s in (0, 1) if views[s].get("decision"))
    a = {k: x for k, x in views[s]["decision"]["actions"][0].items() if k in ("player", "kind", "args")}
    r = svc.move_batch(gid, toks[s], views[s]["version"], [{"action": a, "request_id": "ok1"}, {"action": {"player": s, "kind": "no_such_move", "args": {}}, "request_id": "bad"}])
    assert r["partial"] and r["done"] == 1 and r["version"] == views[s]["version"] + 1


def test_the_engine_bundle_holds_what_a_prediction_needs(tmp_path):
    """The zip the page's worker unpacks (live/bundle.py): a fresh interpreter with only the zip predicts a move, and the hash follows the content."""
    import io
    import subprocess
    import sys
    import zipfile

    from ark_nova.live import bundle
    h, data = bundle.build()
    assert bundle.file_name() == f"engine-{h}.zip" and len(data) < 1_500_000
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert "ark_nova/live/local.py" in names and "ark_nova/data/animals.json" in names and not any(n.startswith(("ark_nova/api/", "ark_nova/accounts/")) or n == "ark_nova/live/service.py" for n in names)
    zipfile.ZipFile(io.BytesIO(data)).extractall(tmp_path / "eng")
    svc = LiveService(FakeKeeper(), engine_version="test")
    g = svc.create(marine_worlds=False, tail_seed=9)
    for i, t in enumerate(g["tokens"]):
        svc.join(g["game_id"], t, f"P{i}")
    rng = random.Random(1)
    while True:                                                                                    # (the setup: no seat state yet, the moves go to the server)
        views = [svc.view(g["game_id"], t) for t in g["tokens"]]
        s = next((s for s in (0, 1) if views[s].get("seat_state") and views[s].get("decision")), None)
        if s is not None and any(act["kind"] == "choose_action_card" for act in views[s]["decision"]["actions"]):
            break
        m = next(m for m in (0, 1) if views[m].get("decision") and views[m]["decision"]["actions"][0]["kind"] != "undo_initial")
        act = rng.choice([x for x in views[m]["decision"]["actions"] if x["kind"] != "concede"])
        svc.move(g["game_id"], g["tokens"][m], views[m]["version"], {k: x for k, x in act.items() if k in ("player", "kind", "args")})
    a = next({k: x for k, x in act.items() if k in ("player", "kind", "args")} for act in views[s]["decision"]["actions"] if act["kind"] == "choose_action_card")
    (tmp_path / "in.json").write_text(json.dumps([views[s]["seat_state"], a, s, ["P0", "P1"]]))
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); from ark_nova.live import local; "
            "sd, a, s, n = json.load(open(sys.argv[2])); r = local.predict(sd, a, s, n); print(json.dumps(sorted(r['decision']) if r else None))")
    out = subprocess.run([sys.executable, "-I", "-c", code, str(tmp_path / "eng"), str(tmp_path / "in.json")], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) is not None


def test_the_other_players_endgame_sponsor_lines_are_worked_out_in_the_page_too():
    """p2612200003: the other player's endgame cards are hidden in the seat state, which made `endgame_lines` give no sponsor lines either: every local move after
    the other player's S258 (Native Seabirds) differed from the server's view and the page showed 'The server did not accept a move as shown'."""
    from ark_nova.engine.state import GameState
    from ark_nova.replay.view import endgame_lines
    svc = LiveService(FakeKeeper(), engine_version="test")
    g = svc.create(tail_seed=77)
    gid, toks = g["game_id"], g["tokens"]
    for i, t in enumerate(toks):
        svc.join(gid, t, f"P{i}")
    rng = random.Random(3)
    for _ in range(400):                                                   # (until the seat state exists: the game is in its turns)
        st = svc._cache[gid].state
        if local.seat_state(st, 1) is not None and any(st.players[0].endgame_hand):
            break
        views = [svc.view(gid, t) for t in toks]
        s = rng.choice([s for s in (0, 1) if views[s].get("decision")])
        a = rng.choice([a for a in views[s]["decision"]["actions"] if a["kind"] != "concede"])
        svc.move(gid, toks[s], views[s]["version"], {k: a[k] for k in ("player", "kind", "args")})
    d = svc._cache[gid].state.to_dict()
    d["players"][0]["sponsors"] = list(d["players"][0]["sponsors"]) + ["S258"]
    server = GameState.from_dict(d)
    page = GameState.from_dict(json.loads(json.dumps(local.seat_state(server, 1))))
    want = endgame_lines(server, server.players[0])[0]
    assert want and want[0][0] == "S258"                                   # (the water of the map, not connected yet, scores)
    assert endgame_lines(page, page.players[0])[0] == want
