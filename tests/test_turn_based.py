"""Turn-based tables (a clock of days, like correspondence chess): the limits of the clock (live/clock.py) and the rules of their lobbies (live/lobbies.py): a player can have several of them open, they
stay open without anybody there, and either player starts the game. The same rules are tested on the Worker in `cloudflare/test/lobbies.test.ts`."""
import pytest

from ark_nova.live import clock as tc
from ark_nova.live import lobbies as L

DAY = 86400
TURN = {"start": 3 * DAY, "increment": 6 * 3600}
ANN, BEN, CLEO = ({"id": f"P{i}", "username": n} for i, n in enumerate(("Ann", "Ben", "Cleo"), 1))


class Store(L.MemoryLobbies):
    def __init__(self):
        self.now = 1_000_000.0
        super().__init__(clock=lambda: self.now)

    def table(self, account, time_control=TURN):
        return self.call("create", account=account, settings={"time_control": time_control})


def test_the_limits_of_a_turn_based_clock():
    c = tc.create(TURN)
    assert (c["start"], c["increment"]) == (3 * DAY * 1000, 6 * 3600 * 1000) and tc.turn_based(TURN)
    assert not tc.turn_based({"speed": "slow"}) and not tc.turn_based(None) and not tc.turn_based({"start": 3600, "increment": 90})
    for bad in ({"start": 2 * 3600, "increment": 30}, {"start": 15 * DAY, "increment": 0}, {"start": DAY, "increment": 25 * 3600}, {"start": 3600, "increment": 3600}):
        with pytest.raises(tc.ClockError):
            tc.create(bad)
    assert tc.options()["turn"] == {"start_range": [6 * 3600, 7 * DAY], "increment_range": [0, 6 * 3600]} and tc.options()["increment_range"] == [0, 90]


def test_a_new_table_of_the_playground_has_narrower_limits():
    s = Store()
    for good in ({"start": 7 * DAY, "increment": 45 * 60}, {"start": 6 * 3600, "increment": 0}, {"start": 3600, "increment": 90}):
        assert s.table(BEN if good["start"] < DAY else ANN, good)["time_control"] == good
        s.call("leave", account=BEN)
    for bad in ({"start": 8 * DAY, "increment": 0}, {"start": DAY, "increment": 7 * 3600}, {"start": 600, "increment": 91}, {"start": 240, "increment": 0}):
        tc.create(bad)                                                                          # (a tournament, a table by link or a game that exists can have it)
        with pytest.raises(L.LobbyError) as e:
            s.table(CLEO, bad)
        assert e.value.code == "bad_time_control"


def test_a_player_has_several_turn_based_tables_next_to_one_real_time_lobby():
    s = Store()
    tables = [s.table(ANN)["id"] for _ in range(3)]
    live = s.table(ANN, {"speed": "normal"})["id"]
    with pytest.raises(L.LobbyError) as e:
        s.table(ANN, {"speed": "fast"})
    assert e.value.code == "in_lobby"
    out = s.call("list", account=ANN)
    assert out["mine"] == live and {r["id"] for r in out["lobbies"] if r["mine"]} == {*tables, live}
    s.call("leave", account=ANN, lobby_id=tables[1])
    assert s.call("leave", account=ANN) == {"left": True} and s.call("leave", account=ANN) == {"left": False}          # (without an id: the real-time lobby)
    assert {r["id"] for r in s.call("list")["lobbies"]} == {tables[0], tables[2]}
    for _ in range(L.TURN_TABLES - 2):
        s.table(ANN)
    with pytest.raises(L.LobbyError) as e:
        s.table(ANN)
    assert e.value.code == "too_many"


def test_a_turn_based_table_waits_for_days_and_either_player_starts_it():
    s = Store()
    lid, other = s.table(ANN)["id"], s.table(ANN, {"speed": "normal"})["id"]
    s.now += 3 * DAY
    assert [r["id"] for r in s.call("list")["lobbies"]] == [lid]                                # (the real-time lobby is closed, its host left)
    assert s.call("join", account=BEN, lobby_id=lid, seat=1)["can_start"] is True
    s.now += 2 * DAY
    assert s.call("get", lobby_id=lid)["players"] == 2                                          # (nobody is taken out)
    with pytest.raises(L.LobbyError):
        s.call("begin_start", account=CLEO, lobby_id=lid)
    s.call("begin_start", account=BEN, lobby_id=lid)
    s.call("finish_start", lobby_id=lid, game_id="p1", tokens={})
    assert [n["type"] for n in s.call("inbox", account=ANN)["notices"]] == ["joined", "started"] and s.call("inbox", account=BEN)["notices"] == []
    assert s.call("list", account=ANN)["games"][0]["time_control"] == TURN and other != lid
    assert s.call("leave", account=ANN, lobby_id=lid) == {"left": False}


def test_a_turn_based_table_nobody_starts_is_closed_in_the_end():
    s = Store()
    lid = s.table(ANN)["id"]
    s.now += L.TURN_OPEN_SECONDS - 10
    assert len(s.call("list")["lobbies"]) == 1
    s.now += 20
    assert s.call("list")["lobbies"] == [] and lid


@pytest.mark.parametrize("spec", [TURN, {"speed": "normal"}])
def test_a_running_game_stays_in_the_list_until_it_is_over(spec):
    s = Store()
    lid = s.table(ANN, spec)["id"]
    s.call("join", account=BEN, lobby_id=lid, seat=1)
    s.call("begin_start", account=ANN, lobby_id=lid)
    s.call("finish_start", lobby_id=lid, game_id="p1", tokens={})
    s.now += 60 * DAY
    assert [g["game_id"] for g in s.call("list")["games"]] == ["p1"]
    s.call("over", game_id="p1")
    assert s.call("list")["games"] == [] and s.call("get", lobby_id=lid)["status"] == "started"          # (its link still leads to the game for a while)
    s.now += L.STARTED_KEEP_SECONDS + 1
    s.call("list")
    with pytest.raises(L.LobbyError):
        s.call("get", lobby_id=lid)


def test_a_game_counts_as_running_until_its_clock_ran_out_long_ago():
    from ark_nova.live import service as sv
    from ark_nova.live.fake import FakeKeeper
    for spec, limit in ((TURN, sv.LAPSED_TURN_MS), ({"speed": "normal"}, sv.LAPSED_MS)):
        keeper = FakeKeeper()
        svc = sv.LiveService(keeper)
        gid = svc.create(tail_seed=7, time_control=spec)["game_id"]
        clock = keeper.state(gid)["config"]["clock"]
        for left, running in ((-limit + 60_000, True), (-limit - 60_000, False)):
            keeper.update_config(gid, {"clock": {**clock, "remaining": [left, 1000]}})
            assert svc.is_running(gid) is running
