"""The memo of a live move (`replay.view.view_memo`: the boards and the legal moves of a position worked out once per move) changes nothing that is stored or sent."""
import contextlib
import json
import random
from unittest import mock

from ark_nova.engine import game as engine_game
from ark_nova.live import service as svcmod
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService
from ark_nova.replay import view as replay_view


def _play(seed: int, memo: bool, moves: int) -> str:
    tick = [1_700_000_000.0]

    def fake_time():
        tick[0] += 0.5
        return tick[0]

    with contextlib.ExitStack() as ctx:
        ctx.enter_context(mock.patch("time.time", fake_time))
        if not memo:
            ctx.enter_context(mock.patch.object(svcmod, "view_memo", contextlib.nullcontext))
        keeper = FakeKeeper()
        svc = LiveService(keeper, engine_version="memo-test")
        g = svc.create(tail_seed=seed, time_control={"speed": "normal"})
        gid, toks = g["game_id"], g["tokens"]
        for i, t in enumerate(toks):
            svc.join(gid, t, f"P{i}")
        rng, outs = random.Random(seed), []
        for _ in range(moves):
            views = [svc.view(gid, t) for t in toks]
            movers = [(t, v) for t, v in zip(toks, views) if v.get("decision")]
            if not movers:
                break
            t, v = rng.choice(movers)
            a = rng.choice([x for x in v["decision"]["actions"] if x["kind"] != "concede"])
            outs.append(svc.preview(gid, t, v["version"], a))
            outs.append(svc.move(gid, t, v["version"], a))
            outs.append(views)
            if svc._cache[gid].status != "playing":
                break
        tb = keeper.tables[gid]
        return json.dumps([outs, [x[:2] for x in tb.actions], tb.steps, tb.views, tb.snapshots, tb.config.get("clock")], sort_keys=True, default=str)


def test_memo_changes_nothing():
    assert _play(7, True, 250) == _play(7, False, 250)


def test_memo_is_off_outside_a_move():
    assert replay_view._VIEW_MEMO.get() is None and engine_game._LEGAL_MEMO.get() is None
    with replay_view.view_memo():
        assert replay_view._VIEW_MEMO.get() == {} and engine_game._LEGAL_MEMO.get() == {}
    assert replay_view._VIEW_MEMO.get() is None and engine_game._LEGAL_MEMO.get() is None
