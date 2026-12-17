"""The tournament policies (docs/tournament_revamp_plan.md section 9): a true tie (the second player's win or a draw), a time-out (claim the win, or ask for a replay),
the balanced White rule of a league, and the casters of a match / series shown to everybody (owner 2026-12-17)."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ark_nova.accounts import rating as elo
from ark_nova.engine.state import Result
from ark_nova.live import service as lservice
from ark_nova.tournaments import mapproc, templates
from test_matches import Tour


@pytest.fixture(autouse=True)
def _short_rated_games(monkeypatch):
    monkeypatch.setattr(elo, "MIN_RATED_TURNS", 0)


def test_bad_policies_are_refused_and_the_defaults_are_not_stored():
    w = Tour()
    for bad in ({"true_tie": "coin"}, {"time_out": "replay"}, {"other": "x"}, "draw"):
        r = w.admin.post("/api/tournaments", json={"name": "Cup", "settings": {"policies": bad}})
        assert r.status_code == 422 and r.json()["status"] == "bad_settings", r.text
    tid = w.tournament(policies={"true_tie": "second", "time_out": "claim_or_replay"})
    assert w.admin.get(f"/api/tournaments/{tid}").json()["tournament"]["settings"]["policies"] == {"time_out": "claim_or_replay"}


def test_a_true_tie_is_a_draw_with_the_draw_policy():
    w = Tour()
    mid = w.match(w.tournament(first_player="player_a", policies={"true_tie": "draw"}))["id"]
    gid = w.both_ready(mid)["game_id"]
    kept = w.keeper.state(gid)
    assert kept["config"]["tournament"]["tie_to_second"] is False
    assert w.alice.get(f"/api/games/{gid}").json()["tie_to_second"] is False                  # (the play page's end screen)
    real = w.service._load(gid, fresh=True).state
    fake = SimpleNamespace(result=Result(scores=[60, 60], winner=None), players=real.players, turn=30, stats=None)
    w.ms.on_game_end(gid, {**kept, "status": "finished"}, "finished", fake)
    r = w.alice.get(f"/api/matches/{mid}").json()["result"]
    assert r["outcome"] == "true_tie" and r["winner"] is None


def test_the_default_true_tie_still_goes_to_the_second_player():
    w = Tour()
    gid = w.both_ready(w.match(w.tournament(first_player="player_a"))["id"])["game_id"]
    assert w.keeper.state(gid)["config"]["tournament"]["tie_to_second"] is True
    assert w.alice.get(f"/api/games/{gid}").json()["tie_to_second"] is True


def test_a_replay_on_time_out_needs_the_policy_and_the_opponent_out_of_time(monkeypatch):
    w = Tour()
    gid = w.both_ready(w.match(w.tournament(first_player="player_a"))["id"])["game_id"]
    p = w.players_of(gid)
    r = p[0].c.post(f"/api/games/{gid}/timeout_replay", headers=p[0].h, json={})
    assert r.status_code == 422 and "no replay" in r.text                                   # (the policy is off: claim only)
    assert "replay_on_timeout" not in w.alice.get(f"/api/games/{gid}/setup", headers=p[0].h).json()

    w2 = Tour()
    mid = w2.match(w2.tournament(first_player="player_a", policies={"time_out": "claim_or_replay"}))["id"]
    gid = w2.both_ready(mid)["game_id"]
    p = w2.players_of(gid)
    before = w2.ratings("Alice", "Bobby")
    assert p[0].c.get(f"/api/games/{gid}/setup", headers=p[0].h).json()["replay_on_timeout"] is True
    r = p[0].c.post(f"/api/games/{gid}/timeout_replay", headers=p[0].h, json={})
    assert r.status_code == 422 and "still has time" in r.text
    monkeypatch.setattr(lservice.tc, "overtime", lambda clock, now, seat: seat == 1)          # (seat 1's clock has run out)
    r = p[0].c.post(f"/api/games/{gid}/timeout_replay", headers=p[0].h, json={})
    assert r.status_code == 200 and r.json() == {"status": "abandoned", "replay": True}, r.text
    assert gid not in w2.keeper.tables                                                          # (wrapped up: the keeper let the table go)
    m = w2.alice.get(f"/api/matches/{mid}").json()
    assert m["status"] == "open" and m["game_id"] is None and m["result"] is None             # (the same game is played again)
    assert m["games"][-1] == {"game_id": gid, "status": "abandoned"}
    assert w2.ratings("Alice", "Bobby") == before                                             # (nothing rated)


def test_balanced_white_is_slot_a_and_the_league_templates_use_it():
    assert "balanced" in mapproc.WHITE_RULES
    for key in ("ostrich_jul_26", "ostrich_aug_26"):
        st = templates.get(key)["stages"]
        assert st[0]["type"] == "league" and st[0]["config"]["maps"]["white"] == "balanced"
        assert st[1]["config"]["maps"].get("white", "random") == "random"                   # (the final four keeps its own rule)
    w = Tour()
    assert w.ms._white({"procedure": {"white": "balanced"}, "tournament_id": "TR1"}) == "a"


def test_the_casters_are_public(monkeypatch):
    w = Tour()
    tid = w.tournament(first_player="player_a")
    s = w.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3"}).json()
    mid = s["matches"][0]["id"]
    cid = w.id_of("Carol")
    w.ms._update("series", s["id"], lambda x: {**x, "casters": [{"account": cid, "scope": "series"}]})     # (an approved caster of the whole series)
    anon = TestClient(w.app)                                                                   # (nobody logged in)
    m = w.alice.get(f"/api/matches/{mid}").json()
    assert m["cast_by"] == ["Carol"]
    sv = w.alice.get(f"/api/tournaments/{tid}").json()["series"][0]
    assert sv["cast_by"] == ["Carol"] and "casters" not in sv                                 # (names only: no account ids, no scopes)
    assert anon.get(f"/api/matches/{mid}").json()["cast_by"] == ["Carol"]


WIZARD = {"name": "Spring Cup", "players": 12, "settings": {"marine_worlds": True, "map_options": {"pack1": True}, "policies": {"true_tie": "draw"}},
          "stages": [{"name": "League", "type": "league", "config": {"formats": {"default": "Bo2"}, "opponents": 4, "maps": {"type": "darwin", "white": "balanced"}, "standings": {"points": "auto"}}},
                     {"name": "Final Four", "type": "playoff", "config": {"from": 0, "top": 4, "formats": {"default": "Bo3", "final": "Bo5"}}}],
          "registration": {"opens_at": None, "closes_at": None, "cap": 16, "check_in": None}}


def test_the_wizard_checks_everything_and_builds_the_tournament_with_its_stages():
    w = Tour()
    r = w.admin.post("/api/tournaments/build", json={**WIZARD, "settings": {**WIZARD["settings"], "policies": {"true_tie": "coin"}}})
    assert r.status_code == 422 and r.json()["status"] == "bad_settings"
    bad_maps = {**WIZARD, "stages": [{**WIZARD["stages"][0], "config": {**WIZARD["stages"][0]["config"], "maps": {"type": "darwin", "white": "sideways"}}}, WIZARD["stages"][1]]}
    r = w.admin.post("/api/tournaments/build", json=bad_maps)
    assert r.status_code == 422 and r.json()["message"].startswith("Stage 1:"), r.text
    r = w.admin.post("/api/tournaments/build", json={**WIZARD, "registration": {"cap": 1}})
    assert r.status_code == 422 and r.json()["status"] == "bad_registration"
    assert w.admin.get("/api/tournaments").json()["tournaments"] == []                         # (nothing was made by the refused ones)
    assert w.alice.post("/api/tournaments/build", json=WIZARD).status_code == 403
    r = w.admin.post("/api/tournaments/build", json=WIZARD)
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    d = w.admin.get(f"/api/tournaments/{tid}").json()
    assert d["tournament"]["settings"]["policies"] == {"true_tie": "draw"} and d["registration"]["cap"] == 16
    league, top = [st for st in d["stages"] if not st.get("virtual")]
    assert league["config"]["maps"]["white"] == "balanced" and top["config"]["from"] == league["id"] and top["config"]["formats"]["final"] == "Bo5"


def test_a_settings_change_is_checked_and_in_the_audit_log():
    w = Tour()
    tid = w.tournament(first_player="player_a")
    assert w.admin.post(f"/api/tournaments/{tid}", json={"settings": {"policies": {"time_out": "never"}}, "reason": "x"}).status_code == 422
    r = w.admin.post(f"/api/tournaments/{tid}", json={"settings": {"first_player": "player_a", "rules": {"no_upgrade": ["sponsors"]}}, "reason": "house rule"})
    assert r.status_code == 200, r.text
    rows = [x for x in w.admin.get(f"/api/tournaments/{tid}/audit").json()["audit"] if x["action"] == "settings_changed"]
    assert len(rows) == 1 and rows[0]["detail"]["after"]["rules"] == {"no_upgrade": ["sponsors"]} and rows[0]["reason"] == "house rule"
