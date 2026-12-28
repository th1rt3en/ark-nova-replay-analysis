"""Tournament matches and series (docs/casting_plan.md, section 4): two scripted players and an admin over the routes, the table keeper in memory."""
import random
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.engine.state import Result
from ark_nova.live.service import LiveService
from ark_nova.tournaments.store import MemoryDocs, SqliteDocs
from test_live_service import Idx, Logs, Player, _play
from test_rated_games import PASSWORD, World


class Tour(World):
    def __init__(self):
        super().__init__()
        self.app = create_app(Settings(cache_dir="off"), Idx(), Logs(), live=self.service, accounts=self.accounts)
        self.ms = self.app.state.matches
        self.now = [1_000_000.0]
        self.ms.clock = lambda: self.now[0]
        self.admin = self.browser("Carol")
        self.store.grant_role(self.store.by_username("carol").id, "admin", "script", "2026-12-12T10:00:00")
        self.alice, self.bob = self.browser("Alice"), self.browser("Bobby")

    def id_of(self, name):
        return self.store.by_username(name.lower()).id

    def inbox(self, name):
        return [n["type"] for n in self.app.state.lobbies.store.call("inbox", account={"id": self.id_of(name), "username": name})["notices"]]

    def tournament(self, **settings):
        r = self.admin.post("/api/tournaments", json={"name": "Winter Cup", "settings": settings})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def match(self, tid, **kw):
        r = self.admin.post(f"/api/tournaments/{tid}/matches", json={"a": "Alice", "b": "Bobby", **kw})
        assert r.status_code == 200, r.text
        return r.json()

    def both_ready(self, mid):
        a = self.alice.post(f"/api/matches/{mid}/ready", json={})
        assert a.status_code == 200 and a.json()["status"] == "open", a.text
        b = self.bob.post(f"/api/matches/{mid}/ready", json={})
        assert b.status_code == 200, b.text
        return b.json()

    def players_of(self, gid):
        """The two Player objects by seat: each account gets its seat key from the service (account-bound seats)."""
        cfg = self.keeper.state(gid)["config"]
        by_id = {self.id_of("Alice"): self.alice, self.id_of("Bobby"): self.bob}
        rng = random.Random(3)
        return [Player(by_id[cfg[f"account_{s}"]], gid, self.service.seat_token(gid, s, cfg[f"account_{s}"]), rng) for s in (0, 1)]

    def concede(self, gid, seat, moves=4):
        players = self.players_of(gid)
        _play(players, moves, random.Random(5))
        r = players[seat].c.post(f"/api/games/{gid}/concede", headers=players[seat].h, json={})
        assert r.status_code == 200, r.text
        self.service.wrap_up(gid)


def test_only_an_admin_creates_and_an_admin_cannot_put_themselves_in():
    w = Tour()
    assert w.alice.post("/api/tournaments", json={"name": "Mine"}).status_code == 403
    assert TestClient(w.app).post("/api/tournaments", json={"name": "Anon"}).status_code == 401
    tid = w.tournament()
    assert w.alice.post(f"/api/tournaments/{tid}/matches", json={"a": "Alice", "b": "Bobby"}).status_code == 403
    r = w.admin.post(f"/api/tournaments/{tid}/matches", json={"a": "Carol", "b": "Bobby"})
    assert r.status_code == 403 and r.json()["status"] == "own_match"
    assert w.admin.post(f"/api/tournaments/{tid}/matches", json={"a": "Alice", "b": "alice"}).json()["status"] == "same_player"
    assert w.admin.post(f"/api/tournaments/{tid}/matches", json={"a": "Alice", "b": "Nobody"}).status_code == 404
    m = w.match(tid, label="Round 1")
    assert m["id"].startswith("TM") and m["status"] == "open" and m["players"]["a"]["username"] == "Alice" and m["tournament"]["name"] == "Winter Cup"
    assert "match_created" in w.inbox("Alice") and "match_created" in w.inbox("Bobby")
    assert TestClient(w.app).get(f"/api/matches/{m['id']}").status_code == 200                # (reading is public)
    assert [t["name"] for t in TestClient(w.app).get("/api/tournaments").json()["tournaments"]] == ["Winter Cup"]


def test_an_admin_who_plays_a_match_has_no_admin_rights_over_it():
    w = Tour()
    tid = w.tournament()
    w.store.grant_role(w.id_of("Alice"), "admin", "script", "2026-12-12T10:00:00")          # (Alice is an admin and a player)
    mid = w.match(tid)["id"]
    for path, body in ((f"/api/matches/{mid}/edit", {"label": "x"}), (f"/api/matches/{mid}/cancel", {})):
        r = w.alice.post(path, json=body)
        assert r.status_code == 403 and r.json()["status"] == "own_match"
    assert w.admin.post(f"/api/matches/{mid}/edit", json={"label": "Final"}).json()["label"] == "Final"


def test_either_player_sets_the_time_and_a_missed_time_changes_nothing():
    w = Tour()
    mid = w.match(w.tournament())["id"]
    t = w.alice.post(f"/api/matches/{mid}/time", json={"time": "2026-12-19T20:00:00+01:00"}).json()["time"]
    assert t["at"] == "2026-12-19T19:00+00:00" and t["set_by"] == w.id_of("Alice") and t["agreed"] is True      # (stored in UTC; it counts at once, the other player confirms nothing)
    t = w.bob.post(f"/api/matches/{mid}/time", json={"time": "2026-12-19T21:00:00+01:00"}).json()["time"]
    assert t["at"] == "2026-12-19T20:00+00:00" and t["set_by"] == w.id_of("Bobby")                              # (the other player changes it)
    t = w.admin.post(f"/api/matches/{mid}/time", json={"time": "2026-12-20T18:00:00Z"}).json()["time"]
    assert t["agreed"] is True
    assert w.admin.post(f"/api/matches/{mid}/time", json={"time": "2026-12-20T18:00:00"}).json()["status"] == "bad_time"     # (no zone)
    assert TestClient(w.app).post(f"/api/matches/{mid}/time", json={"time": None}).status_code == 401
    assert w.inbox("Bobby").count("match_time") >= 2
    w.now[0] += 30 * 86400                                                                     # long after the time: the match is still open
    assert w.both_ready(mid)["status"] == "started"


def test_both_ready_starts_a_rated_account_bound_game_and_a_lapsed_ready_does_not():
    w = Tour()
    mid = w.match(w.tournament(first_player="player_a"))["id"]
    assert w.alice.post(f"/api/matches/{mid}/ready", json={}).json()["ready"] == {"a": True, "b": False}
    assert "match_ready" in w.inbox("Bobby")
    w.now[0] += 121                                                                            # Alice's page stopped renewing it
    assert w.bob.post(f"/api/matches/{mid}/ready", json={}).json()["status"] == "open"
    assert w.alice.post(f"/api/matches/{mid}/ready", json={}).json()["status"] == "started"     # (Bob's is fresh now)
    m = w.alice.get(f"/api/matches/{mid}").json()
    gid = m["game_id"]
    cfg = w.keeper.state(gid)["config"]
    assert cfg["rated"] is True and cfg["account_0"] == w.id_of("Alice") and cfg["tournament"]["match_id"] == mid and cfg["tournament"]["tie_to_second"] is True
    assert m["seat0"] == "a" and w.keeper.state(gid)["status"] == "playing" and "match_started" in w.inbox("Alice")
    assert w.bob.post(f"/api/matches/{mid}/ready", json={}).json()["game_id"] == gid            # (a late Ready changes nothing)
    assert w.admin.post(f"/api/matches/{mid}/ready", json={}).status_code == 403               # (only the players)


def test_the_finished_game_keeps_the_result_and_moves_the_ratings():
    w = Tour()
    mid = w.match(w.tournament(first_player="player_a"))["id"]
    gid = w.both_ready(mid)["game_id"]
    w.concede(gid, 1)                                                                          # Bobby (seat 1, went second) concedes
    m = w.alice.get(f"/api/matches/{mid}").json()
    r = m["result"]
    assert m["status"] == "finished" and r["outcome"] == "conceded" and r["winner"] == 0 and r["match_id"] == mid and r["tournament_name"] == "Winter Cup"
    assert [p["username"] for p in r["players"]] == ["Alice", "Bobby"] and all(p["map"] for p in r["players"]) and all(isinstance(p["turns"], int) for p in r["players"])
    a, b = w.ratings("Alice", "Bobby")
    assert a > b
    w.service.wrap_up(gid)                                                                     # (again: nothing changes twice)
    assert w.admin.get(f"/api/tournaments/{m['tournament']['id']}/results").json()["matches"][0]["game_id"] == gid
    assert w.alice.get(f"/api/tournaments/{m['tournament']['id']}/results").status_code == 403


def test_an_abandoned_game_opens_the_match_again():
    w = Tour()
    mid = w.match(w.tournament())["id"]
    gid = w.both_ready(mid)["game_id"]
    p = w.players_of(gid)
    assert p[0].c.post(f"/api/games/{gid}/abandon", headers=p[0].h, json={}).status_code == 200
    assert p[1].c.post(f"/api/games/{gid}/abandon/answer", headers=p[1].h, json={"agree": True}).json()["status"] == "abandoned"
    m = w.alice.get(f"/api/matches/{mid}").json()
    assert m["status"] == "open" and m["game_id"] is None and m["games"] == [{"game_id": gid, "status": "abandoned"}]
    assert w.both_ready(mid)["game_id"] not in (None, gid)


def test_a_best_of_3_alternates_the_first_player_and_stops_at_two_wins():
    w = Tour()
    tid = w.tournament(first_player="player_a")
    s = w.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3"}).json()
    ids = [m["id"] for m in s["matches"]]
    assert [m["status"] for m in s["matches"]] == ["open", "waiting", "waiting"]
    assert w.alice.post(f"/api/matches/{ids[1]}/ready", json={}).json()["status"] == "not_open"
    g1 = w.both_ready(ids[0])["game_id"]
    w.concede(g1, 1)                                                                           # Alice (seat 0) wins game 1
    s = w.admin.get(f"/api/series/{s['id']}").json()
    assert s["score"] == {"a": 1, "b": 0} and s["matches"][1]["status"] == "open"
    g2 = w.both_ready(ids[1])["game_id"]
    assert w.keeper.state(g2)["config"]["account_0"] == w.id_of("Bobby")                      # (Bobby went second in game 1: he goes first now)
    w.concede(g2, 1)                                                                           # seat 1 = Alice concedes: Bobby wins game 2
    g3 = w.both_ready(ids[2])["game_id"]
    assert w.keeper.state(g3)["config"]["account_0"] == w.id_of("Alice")
    w.concede(g3, 1)                                                                           # Bobby concedes: Alice 2-1
    s = w.admin.get(f"/api/series/{s['id']}").json()
    assert s["status"] == "finished" and s["score"] == {"a": 2, "b": 1} and s["winner"] == "a"
    assert w.admin.get(f"/api/tournaments/{tid}/results").json()["series"][0]["winner"] == "a"


def test_a_best_of_3_won_2_0_skips_the_third_game_and_a_bo2_can_be_a_draw():
    w = Tour()
    tid = w.tournament(first_player="player_a")
    s = w.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3"}).json()
    ids = [m["id"] for m in s["matches"]]
    w.concede(w.both_ready(ids[0])["game_id"], 1)                                              # Alice wins
    w.concede(w.both_ready(ids[1])["game_id"], 0)                                              # seat 0 = Bobby concedes: Alice wins
    s = w.admin.get(f"/api/series/{s['id']}").json()
    assert s["status"] == "finished" and s["score"] == {"a": 2, "b": 0} and s["matches"][2]["status"] == "not_needed"
    d = w.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo2"}).json()
    ids = [m["id"] for m in d["matches"]]
    w.concede(w.both_ready(ids[0])["game_id"], 1)                                              # Alice wins game 1
    w.concede(w.both_ready(ids[1])["game_id"], 1)                                              # seat 1 = Alice concedes game 2
    d = w.admin.get(f"/api/series/{d['id']}").json()
    assert d["status"] == "finished" and d["score"] == {"a": 1, "b": 1} and d["winner"] == "draw"


def test_cancelling_and_the_bad_settings():
    w = Tour()
    tid = w.tournament()
    assert w.admin.post(f"/api/tournaments/{tid}", json={"settings": {"game_mode": "custom-map"}}).json()["status"] == "bad_settings"
    assert w.admin.post(f"/api/tournaments/{tid}", json={"settings": {"colour": "red"}}).json()["status"] == "bad_settings"
    assert w.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo4"}).json()["status"] == "bad_format"
    mid = w.match(tid)["id"]
    assert w.admin.post(f"/api/matches/{mid}/cancel", json={}).json()["status"] == "cancelled"
    assert w.alice.post(f"/api/matches/{mid}/ready", json={}).json()["status"] == "not_open"
    assert "match_cancelled" in w.inbox("Bobby")


def test_a_true_tie_goes_to_the_second_player_in_the_result_and_the_rating():
    cfg = {"tournament": {"match_id": "TM1", "tie_to_second": True}}
    tie = Result(scores=[60, 60], winner=None)
    assert LiveService.winner_seat(cfg, tie) == 1 and LiveService.winner_seat({}, tie) is None
    assert LiveService.winner_seat(cfg, Result(scores=[60, 50], winner=0, conceded=1)) == 0
    w = Tour()
    mid = w.match(w.tournament(first_player="player_a"))["id"]
    gid = w.both_ready(mid)["game_id"]
    kept = w.keeper.state(gid)
    real = w.service._load(gid, fresh=True).state
    fake = SimpleNamespace(result=tie, players=real.players, turn=30, stats=None)
    w.service._load = lambda g, fresh=False: SimpleNamespace(state=fake)
    w.ms.on_game_end(gid, {**kept, "status": "finished"}, "finished", fake)
    r = w.alice.get(f"/api/matches/{mid}").json()["result"]
    assert r["outcome"] == "true_tie" and r["winner"] == 1 and r["players"][1]["username"] == "Bobby"
    w.service._rate(gid, {**kept, "status": "finished"})
    a, b = w.ratings("Alice", "Bobby")
    assert b > a                                                                               # (rated as Bobby's win, not as a draw)


@pytest.mark.parametrize("docs", [MemoryDocs, SqliteDocs])
def test_the_document_store_refuses_a_stale_write(docs):
    d = docs()
    assert [d.next_id("match"), d.next_id("match"), d.next_id("series")] == ["TM1", "TM2", "TS1"]
    assert d.put("match", "TM1", {"account_a": "P1", "account_b": "P2", "tournament_id": "TR1", "status": "open"}, 0, "t") == 1
    assert d.put("match", "TM1", {"status": "x"}, 0, "t") is None                             # (it exists already)
    assert d.put("match", "TM1", {"account_a": "P1", "account_b": "P2", "tournament_id": "TR1", "status": "started"}, 1, "t") == 2
    assert d.put("match", "TM1", {"status": "late"}, 1, "t") is None                          # (somebody wrote version 2 meanwhile)
    assert d.get("match", "TM1") == ({"account_a": "P1", "account_b": "P2", "tournament_id": "TR1", "status": "started"}, 2)
    assert [x["status"] for x, _ in d.list("match", account="P2")] == ["started"] and d.list("match", tournament_id="TR9") == []


def test_an_untimed_tournament_game_has_no_clock_and_is_still_rated():
    w = Tour()
    before = w.ratings("Alice", "Bobby")
    mid = w.match(w.tournament(first_player="player_a", time_control="none"))["id"]
    assert w.alice.get(f"/api/matches/{mid}").json()["settings"] == {"first_player": "player_a", "time_control": "none"}
    gid = w.both_ready(mid)["game_id"]
    cfg = w.keeper.state(gid)["config"]
    assert cfg["clock"] is None and cfg["rated"] is True
    w.concede(gid, 1)
    assert w.alice.get(f"/api/matches/{mid}").json()["result"]["winner"] == 0
    a, b = w.ratings("Alice", "Bobby")
    assert a > before[0] and b <= before[1]                                                   # (the loser may be at the rating floor)
    assert w.admin.post("/api/tournaments", json={"name": "X", "settings": {"rated": False}}).json()["status"] == "bad_settings"      # (every tournament game is rated)


def test_an_ark960_tournament_keeps_its_own_time_control():
    w = Tour()
    mid = w.match(w.tournament(game_mode="ark960", marine_worlds=True, time_control={"speed": "slow"}))["id"]
    gid = w.both_ready(mid)["game_id"]
    assert w.keeper.state(gid)["config"]["clock"]["speed"] == "slow"


def test_a_running_tournament_game_is_in_the_list_of_games_to_spectate():
    w = Tour()
    tid = w.tournament(marine_worlds=True, game_mode="original", time_control={"start": 600, "increment": 30})
    m = w.match(tid)
    games = lambda c: c.get("/api/lobbies").json()["games"]               # noqa: E731
    anon = TestClient(w.app)
    assert games(anon) == []
    gid = w.both_ready(m["id"])["game_id"]
    row = games(anon)[0]
    cfg = w.keeper.state(gid)["config"]
    assert row["game_id"] == gid and [w.id_of(n) for n in row["players"]] == [cfg["account_0"], cfg["account_1"]]
    assert row["mode_label"] == "Normal" and row["marine_worlds"] and row["rated"] and row["time_control"] == {"start": 600, "increment": 30} and not row["mine"] and "player_ids" not in row
    assert len(row["elos"]) == 2 and games(w.alice)[0]["mine"] and not games(w.admin)[0]["mine"]
    w.concede(gid, 0)
    assert games(anon) == []


def test_the_list_of_games_survives_a_tournament_store_that_does_not_answer():
    w = Tour()

    def broken():
        raise RuntimeError("down")
    w.app.state.lobbies.more_games = broken
    assert TestClient(w.app).get("/api/lobbies").json()["games"] == []
