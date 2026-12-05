"""Live play: the lines of a move one by one with their boards, for every viewer (src/ark_nova/live/substeps.py)."""
import json
import random
import re

from ark_nova.live import jsonpatch
from ark_nova.live.projection import OWNER_COUNT
from test_live_service import _app, _join_both, _play, _start

CARD = re.compile(r'"([ASPF]\d{3}(?:_MW)?)"')


def _game(moves=260, seed=7, mw=False):
    client, keeper, service = _app()
    game_id, players = _start(client, mw=mw)
    _join_both(client, game_id, players)
    _play(players, moves, random.Random(seed))
    return keeper, game_id


def _pushes(keeper, game_id):
    """{role: [payload, ...]} in the order they were pushed."""
    out = {}
    for table, role, payload in keeper.pushed:
        if table == game_id:
            out.setdefault(role, []).append(payload)
    return out


def test_every_viewer_gets_a_board_for_each_line_but_the_last():
    keeper, game_id = _game()
    with_subs = 0
    for role, seq in _pushes(keeper, game_id).items():
        for p in seq:
            if "subs" not in p:
                continue
            with_subs += 1
            lines = [x for x in p["label"].split("\n") if x.strip()]
            mine = [s["label"] for s in p["subs"]] + [x for x in p["sub_label"].split("\n") if x.strip()]
            assert mine == lines                                         # (the lines before the last, then the move's own text: the whole log text of this viewer)
            for s in p["subs"]:
                board = jsonpatch.apply(p["view"], s["patch"])
                assert set(board) == set(p["view"])                       # (a whole view of the same shape, with to_act and the clocks of the move)
    assert with_subs > 30


import pytest


@pytest.mark.parametrize("mw", [False, True])
def test_an_in_between_board_shows_no_card_the_viewer_could_not_see_before_or_after(mw):
    keeper, game_id = _game(mw=mw)
    checked = 0
    for role, seq in _pushes(keeper, game_id).items():
        for before, p in zip(seq, seq[1:]):
            if "subs" not in p:
                continue
            seen = set(CARD.findall(json.dumps(before["view"]))) | set(CARD.findall(json.dumps(p["view"])))
            for s in p["subs"]:
                board = jsonpatch.apply(p["view"], s["patch"])
                assert set(CARD.findall(json.dumps(board))) <= seen, (role, s["label"])
                assert board["main_deck"] == [] and board["endgame_deck"] == []
                for q in board["players"]:
                    if role == "spectator" or q["seat"] != int(role):
                        for k in OWNER_COUNT:
                            assert all(c == "?" for c in q.get(k) or []), (role, k)
                checked += 1
    assert checked > 30


def test_the_record_keeps_the_full_lines():
    keeper, game_id = _game(120)
    rec = keeper.record(game_id)
    steps = [row["step"] for row in rec["steps"] if row["step"].get("subs")]
    assert steps
    for st in steps:
        lines = [x for x in st["label"].split("\n") if x.strip()]
        assert [s["label"] for s in st["subs"]] == lines[:len(st["subs"])] and len(st["subs"]) == len(lines) - 1


def test_lines_past_the_size_limit_are_left_out_for_every_viewer_and_the_move_still_goes_in(monkeypatch):
    from ark_nova.live import substeps
    monkeypatch.setattr(substeps, "MAX_BYTES", 10)
    keeper, game_id = _game(80)
    assert keeper.state(game_id)["version"] >= 80
    assert not any("subs" in p for p in sum(_pushes(keeper, game_id).values(), []))


def test_the_lines_are_small():
    keeper, game_id = _game()
    sizes = [len(json.dumps(p["subs"])) for p in sum(_pushes(keeper, game_id).values(), []) if "subs" in p]
    assert sizes and max(sizes) < 20_000                                  # (a few KB at most; Cloudflare allows about 1 MB per message)


def test_the_log_of_a_reopened_page_splits_each_move_as_it_was_shown_live():
    client, keeper, service = _app()
    game_id, players = _start(client)
    _join_both(client, game_id, players)
    _play(players, 150, random.Random(9))
    for i, p in enumerate(players):
        log = client.get(f"/api/games/{game_id}/log", headers=p.h).json()["log"]
        shown = {x["version"]: len(x.get("subs", [])) for _, role, x in keeper.pushed if _ == game_id and role == str(i)}
        assert any(e.get("subs") for e in log)
        for e in log:
            assert e.get("subs", 0) == shown.get(e["version"], 0), e


def test_a_patch_tells_1_true_and_1_point_0_apart():
    for a, b in [({"d": 1}, {"d": True}), ([0], [False]), ({"x": {"y": 1}}, {"x": {"y": 1.0}}), ({"x": [True, 2]}, {"x": [1, 2]})]:
        assert json.dumps(jsonpatch.apply(a, jsonpatch.diff(a, b)), sort_keys=True) == json.dumps(b, sort_keys=True)
    assert jsonpatch.diff({"a": 1, "b": [True]}, {"b": [True], "a": 1}) is None        # (the same JSON in another key order: nothing to send)
