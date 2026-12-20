"""The end of a live game feeds the results table of the replays (web/js/results.js): the engine's numbers, the measured thinking time and the Elo of the accounts (owner 2026-12-19)."""
import random
import time

from ark_nova.live import clock as tc
from test_live_service import _app, _join_both, _play, _start


def test_the_thinking_time_counts_only_the_seats_that_must_decide():
    t = tc.think_advance(None, 1000, [0], False)
    t = tc.think_advance(t, 4000, [1], False)            # seat 0 thought 3 s
    t = tc.think_advance(t, 6000, [0, 1], False)         # seat 1 thought 2 s
    t = tc.think_advance(t, 7000, [], True)              # both 1 s, then the game is over
    assert t["ms"] == [4000, 3000] and t["running"] == [False, False]
    assert tc.think_seconds(t) == [4, 3] and tc.think_seconds(None) == [None, None]


def test_the_last_view_carries_the_results_table_and_the_thinking_time():
    client, keeper, service = _app()
    game_id, players = _start(client)
    _join_both(client, game_id, players)
    assert _play(players, 4, random.Random(2)) == 4
    time.sleep(0.05)
    assert players[1].c.post(f"/api/games/{game_id}/concede", headers=players[1].h, json={}).json()["status"] == "conceded"
    end = players[0].state()["view"]["end"]
    assert set(end["post_stats"]) >= {"players", "first", "ender", "available"} and len(end["post_stats"]["players"]) == 2
    assert len(end["map_stats"]) == 2
    assert len(end["think"]) == 2 and all(isinstance(t, int) and t >= 0 for t in end["think"])
    assert keeper.tables[game_id].config["think"]["running"] == [False, False]
    elo = client.get(f"/api/games/{game_id}/elo").json()
    assert elo == {"seats": [None, None], "rated": False, "pending": False}          # (no accounts: no Elo)


def test_a_concession_scores_nothing_at_the_end():
    """The game ends at once on the scores of the position: no sponsor effect, no endgame card (the final scoring show and the results table follow that, endshow.js)."""
    client, keeper, service = _app()
    game_id, players = _start(client)
    _join_both(client, game_id, players)
    assert _play(players, 4, random.Random(3)) == 4
    before = players[0].state()["view"]
    assert players[1].c.post(f"/api/games/{game_id}/concede", headers=players[1].h, json={}).json()["status"] == "conceded"
    view = players[0].state()["view"]
    res = view["result"]
    assert res["conceded"] == 1 and res["winner"] == 0
    assert res["scores"] == [p["score"] for p in before["players"]]          # (the score of the position, nothing added)
    assert [p["score"] for p in view["players"]] == res["scores"]
    for p in view["players"]:
        assert p["endgame_unscored"] == len(p["endgame_hand"])                          # (the endgame cards were never scored)
    assert view["end"]["conceded"] == 1
