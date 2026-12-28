"""Live play: the choice of the starting hand can be taken back until the other player has chosen too (`undo_initial`, engine/game.py)."""
import json
import random

import pytest

from ark_nova.engine.actions import Action
from ark_nova.engine.game import apply, legal_actions, new_game
from ark_nova.engine.state import GameState, Phase
from ark_nova.live import projection
from test_live_service import _app, _join_both, _play, _start, Player


def _service_game(**kw):
    client, keeper, service = _app()
    made = client.post("/api/games", json={"marine_worlds": False, "game_mode": "random-mirrored", **kw}).json()
    gid = made["game_id"]
    players = [Player(client, gid, t, random.Random(1)) for t in made["tokens"]]
    _join_both(client, gid, players)
    return client, keeper, service, gid, players


def _discard(p, first=0):
    v = p.state()
    hand = v["view"]["players"][v["seat"]]["hand"] if "seat" in v else v["view"]["players"][p.seat]["hand"]
    cards = sorted(hand[first:first + 4])
    act = next(a for a in v["decision"]["actions"] if a["kind"] == "initial_discard" and sorted(a["args"]["cards"]) == cards)
    r = p.move(v["version"], act)
    assert r.status_code == 200, r.text
    return hand, act["args"]["cards"]


def _kinds(v):
    return {a["kind"] for a in (v.get("decision") or {}).get("actions", [])}


def _undo(p):
    v = p.state()
    return p.move(v["version"], {"player": p.seat, "kind": "undo_initial", "args": {}})


@pytest.fixture
def game():
    client, keeper, service, gid, players = _service_game(time_control={"start": 300, "increment": 10})
    for i, p in enumerate(players):
        p.seat = i
    return client, keeper, service, gid, players


@pytest.mark.parametrize("seat", [0, 1])
def test_the_clock_stops_at_the_choice_and_runs_again_after_the_undo(game, monkeypatch, seat):
    client, keeper, service, gid, players = game
    me, other = players[seat], players[1 - seat]
    clock = lambda: keeper.state(gid)["config"]["clock"]                    # noqa: E731
    think = lambda: keeper.state(gid)["config"]["think"]                    # noqa: E731
    now = [__import__("time").time() + 5]
    monkeypatch.setattr("ark_nova.live.service.time.time", lambda: now[0])
    assert clock()["running"] == [True, True]
    _discard(me)
    mine = [s == seat for s in (0, 1)]
    assert clock()["running"] == [not m for m in mine] and think()["running"] == [not m for m in mine]          # (only the player who still chooses)
    left = list(clock()["remaining"])
    for p in players:
        assert p.state()["view"]["to_act"] == [1 - seat]
        assert p.state()["view"]["clock"]["running"] == [not m for m in mine]
    now[0] += 40
    assert _undo(me).status_code == 200
    c = clock()
    assert c["running"] == [True, True] and think()["running"] == [True, True]
    assert c["remaining"][seat] == left[seat] and abs(left[1 - seat] - c["remaining"][1 - seat] - 40_000) <= 1          # (the 40 s cost the other player only, and no increment is won by it)
    now[0] += 7
    _discard(me, 2)
    c = clock()
    assert abs(left[seat] - c["remaining"][seat] - 7_000) <= 1 and c["running"] == [not m for m in mine]
    _discard(other)
    assert _undo(me).status_code != 200                                     # (both have chosen: final)
    assert "undo_initial" not in _kinds(me.state()) | _kinds(other.state())


def test_the_cards_stay_in_the_hand_until_both_have_chosen_and_nobody_else_sees_which(game):
    client, keeper, service, gid, players = game
    me, other = players
    hand, out = _discard(me)
    v = me.state()
    p = v["view"]["players"][0]
    assert p["hand"] == hand and sorted(p["initial_out"]) == sorted(out) and _kinds(v) == {"undo_initial"}
    for seen in (other.state(), client.get(f"/api/games/{gid}/state").json()):
        q = seen["view"]["players"][0]
        assert len(q["hand"]) == 8 and "initial_out" not in q
        text = json.dumps(seen["view"])
        assert "initial_undo" not in text and not any(f'"{c}"' in text for c in hand)
    assert "initial_undo" not in json.dumps(v["view"])
    _discard(other)
    for x in (me, other):
        p = x.state()["view"]["players"][x.seat]
        assert len(p["hand"]) == 4 and "initial_out" not in p
    assert me.state()["view"]["players"][0]["hand"] == [c for c in hand if c not in out]


def test_a_game_with_undone_choices_replays_from_its_record():
    from ark_nova.replay import from_record
    from ark_nova.live import archive as arch
    from test_record_replay import _world
    client, keeper, registry, archive, service = _world()
    gid, players = _start(client)
    _join_both(client, gid, players)
    for i, p in enumerate(players):
        p.seat = i
    while _kinds(players[0].state()) != {"initial_discard"}:                # (the map pick)
        assert _play(players, 1, random.Random(1)) == 1
    a, b = players
    _discard(a)
    assert _undo(a).status_code == 200
    _discard(b, 1)
    assert _undo(b).status_code == 200
    _, out_b = _discard(b, 3)
    hand_a, out_a = _discard(a, 4)
    kept = a.state()["view"]["players"][0]["hand"]
    assert kept == [c for c in hand_a if c not in out_a]
    assert _play(players, 12, random.Random(4)) == 12
    assert client.post(f"/api/games/{gid}/concede", headers=a.h, json={}).status_code == 200
    record = arch.decode(archive.read(registry.latest(gid)["gcs_path"]))
    kinds = [st["action"]["kind"] for st in (x["step"] for x in from_record.effective_steps(record["steps"]))] if "action" in record["steps"][1]["step"] else None
    if kinds is not None:
        assert kinds.count("initial_discard") == 2 and "undo_initial" not in kinds
    body = from_record.replay_from_record(record)
    assert "initial_undo" not in json.dumps([st["label"] for st in body["steps"]])
    after = next(st for st in body["steps"] if len(st["state"]["players"][0]["hand"]) == 4 and len(st["state"]["players"][1]["hand"]) == 4)
    assert after["state"]["players"][0]["hand"] == kept
    assert sorted(after["state"]["main_discard"]) == sorted(out_a + out_b)


def test_only_live_games_of_two_players_have_the_undo_and_it_restores_the_position():
    for confirm in (False, True):
        s = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": False, "confirm_turns": confirm}, ["1", "2"], 5)
        act = next(a for a in legal_actions(s) if a.player == 1 and a.kind == "initial_discard")
        t = apply(s, act)
        undo = [a for a in legal_actions(t) if a.kind == "undo_initial"]
        assert undo == ([Action(1, "undo_initial", {})] if confirm else [])
        if confirm:
            assert apply(GameState.from_dict(t.to_dict()), undo[0]).to_dict() == s.to_dict()


def test_horse_whisperer_shows_its_player_the_whole_discard_pile_and_nobody_else():
    from ark_nova.engine import effects
    from ark_nova.engine.state import Prompt
    s = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": False, "confirm_turns": True}, ["1", "2"], 5)
    for _ in range(2):
        s = apply(s, next(a for a in legal_actions(s) if a.kind == "initial_discard"))
    s.main_discard = [c for c in s.main_deck if effects._is_pet(c)][:2] + [c for c in s.main_deck if not effects._is_pet(c)][:4]
    s.main_deck = [c for c in s.main_deck if c not in s.main_discard]
    s.phase = Phase.TURN
    s.active_player = 0
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [{"kind": "search_discard", "source": "S000", "optional": False}], "resume": {"kind": "end", "seat": 0}})
    effect = lambda st: projection.decision(st, 0)["options"]["effects"][0]           # noqa: E731
    assert "pile" not in effect(s)                                          # (before the reveal, which cannot be taken back)
    t = apply(s, next(a for a in legal_actions(s) if a.args.get("reveal")))
    assert effect(t)["pile"] == s.main_discard
    v = projection.views(t)
    assert not any(c in json.dumps([v["1"], v["spectator"]]) for c in s.main_discard)
    assert projection.caster_view(v)["reveal"]["pile"] == s.main_discard
