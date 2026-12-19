"""The result data of tournament matches and series (docs/casting_plan.md 4.4, package C9): what the colleague's reports read.
The true tie and the concession are in test_matches.py; here: every field, the maps and turns of each player (they can differ), a series' games."""
from types import SimpleNamespace

import pytest

from ark_nova.engine.state import Result
from ark_nova.tournaments import service as tservice
from test_matches import Tour

FIELDS = {"match_id", "series_id", "game_no", "tournament_id", "tournament_name", "game_id", "players", "winner", "outcome", "replay_url", "ended_at", "recorded_at"}


def test_every_field_and_each_players_own_map_and_turns(monkeypatch):
    w = Tour()
    tid = w.tournament()
    mid = w.match(tid, first="b")["id"]                                                     # (the admin's choice for the match: Bobby first)
    gid = w.both_ready(mid)["game_id"]
    kept = w.keeper.state(gid)
    assert w.alice.get(f"/api/games/{gid}").json()["tournament"] is True                  # (the player's page shares its cursor with the casters, cast.js)
    real = w.service._load(gid, fresh=True).state
    players = [SimpleNamespace(**{**vars(real.players[0]), "map_id": "3"}), SimpleNamespace(**{**vars(real.players[1]), "map_id": "8a"})]
    fake = SimpleNamespace(result=Result(scores=[104, 97], winner=0), players=players, turn=41, stats=None)
    monkeypatch.setattr(tservice.gamestats, "final", lambda state: [{"turns": 21}, {"turns": 20}])
    w.ms.on_game_end(gid, {**kept, "status": "finished", "ended_at": "2026-12-12T20:00:00"}, "finished", fake)
    r = w.admin.get(f"/api/matches/{mid}").json()["result"]
    assert set(r) == FIELDS | {"result_url"} and r["result_url"] == f"/end?game={gid}"   # (result_url: added by the view, the result page; not stored)
    assert r["tournament_id"] == tid and r["tournament_name"] == "Winter Cup" and r["game_id"] == gid and r["series_id"] is None
    assert r["outcome"] == "points" and r["winner"] == 0 and r["replay_url"] == f"/observation-tower?table={gid}" and r["ended_at"] == "2026-12-12T20:00:00"
    assert [p["username"] for p in r["players"]] == ["Bobby", "Alice"]                        # (playing order: Bobby went first)
    assert [(p["map"], p["turns"], p["score"]) for p in r["players"]] == [("3", 21, 104), ("8a", 20, 97)]
    assert all(set(p) == {"account_id", "username", "score", "map", "turns"} for p in r["players"])
    assert w.admin.get(f"/api/tournaments/{tid}/results").json()["matches"] == [{k: v for k, v in r.items() if k != "result_url"}]       # (the export keeps the stored shape)


def test_a_series_keeps_each_games_number_and_the_series_score():
    w = Tour()
    tid = w.tournament(first_player="player_a")
    s = w.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3"}).json()
    ids = [m["id"] for m in s["matches"]]
    w.concede(w.both_ready(ids[0])["game_id"], 1)                                              # Alice wins game 1
    w.concede(w.both_ready(ids[1])["game_id"], 0)                                              # seat 0 = Bobby concedes: Alice wins game 2
    out = w.admin.get(f"/api/tournaments/{tid}/results").json()
    games = sorted(out["matches"], key=lambda r: r["game_no"])
    assert [(r["series_id"], r["game_no"], r["outcome"]) for r in games] == [(s["id"], 1, "conceded"), (s["id"], 2, "conceded")]
    assert [r["players"][0]["username"] for r in games] == ["Alice", "Bobby"]                  # (the first player alternates)
    assert [r["players"][r["winner"]]["username"] for r in games] == ["Alice", "Alice"]
    assert out["series"] == [{"series_id": s["id"], "format": "Bo3", "players": {"a": w.id_of("Alice"), "b": w.id_of("Bobby")}, "score": {"a": 2, "b": 0}, "winner": "a", "match_ids": ids}]


def test_the_end_page_learns_the_tie_rule_of_a_tournament_match():
    w = Tour()
    mid = w.match(w.tournament(first_player="player_a"))["id"]
    gid = w.both_ready(mid)["game_id"]
    w.concede(gid, 1)
    assert w.alice.get(f"/api/games/{gid}/result").json()["tie_to_second"] is True             # (web/end.html and the play page name the second player the winner of a true tie)
