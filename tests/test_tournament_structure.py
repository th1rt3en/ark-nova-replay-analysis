"""The revamped tournaments, work packages T0 / T1 (docs/tournament_revamp_plan.md): entrants, stages and rounds, series formats with a head start, settings per game with a hidden
coin flip, slots that wait for another series, byes, deadlines and the audit log; over the routes, with the table keeper in memory."""
import pytest
from fastapi.testclient import TestClient

from ark_nova.accounts import rating as elo
from ark_nova.tournaments import model
from test_matches import Tour


@pytest.fixture(autouse=True)
def _short_rated_games(monkeypatch):
    monkeypatch.setattr(elo, "MIN_RATED_TURNS", 0)


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


class Cup(Tour):
    def __init__(self):
        super().__init__()
        self.cat, self.dan = self.browser("Catty"), self.browser("Danny")
        self.tid = self.tournament()

    def stage(self, **raw):
        return _ok(self.admin.post(f"/api/tournaments/{self.tid}/stages", json={"stage": {"name": "Final Four", **raw}}))

    def series(self, a, b, fmt, **kw):
        return _ok(self.admin.post(f"/api/tournaments/{self.tid}/series", json={"a": a, "b": b, "format": fmt, **kw}))

    def win(self, series_id, winner_name):
        """Plays the open game of the series: the other player concedes."""
        s = _ok(self.admin.get(f"/api/series/{series_id}"))
        m = next(x for x in s["matches"] if x["status"] == "open")
        clients = {"Alice": self.alice, "Bobby": self.bob, "Catty": self.cat, "Danny": self.dan}
        pa, pb = m["players"]["a"]["username"], m["players"]["b"]["username"]
        _ok(clients[pa].post(f"/api/matches/{m['id']}/ready", json={}))
        gid = _ok(clients[pb].post(f"/api/matches/{m['id']}/ready", json={}))["game_id"]
        cfg = self.keeper.state(gid)["config"]
        loser_id = self.id_of(pb if winner_name == pa else pa)
        self.concede_as(gid, 0 if cfg["account_0"] == loser_id else 1)
        return gid

    def concede_as(self, gid, seat):
        import random
        from test_live_service import Player, _play
        cfg = self.keeper.state(gid)["config"]
        by_id = {self.id_of(n): c for n, c in (("Alice", self.alice), ("Bobby", self.bob), ("Catty", self.cat), ("Danny", self.dan))}
        players = [Player(by_id[cfg[f"account_{s}"]], gid, self.service.seat_token(gid, s, cfg[f"account_{s}"]), random.Random(3)) for s in (0, 1)]
        _play(players, 4, random.Random(5))
        _ok(players[seat].c.post(f"/api/games/{gid}/concede", headers=players[seat].h, json={}))
        self.service.wrap_up(gid)


def test_formats_old_names_and_specs():
    assert model.series_spec("Bo3") == {"games": 3, "win_at": 2, "scoring": "series", "head_start": None}
    assert model.series_spec("Bo2") == {"games": 2, "win_at": None, "scoring": "per_game", "head_start": None}
    gf = model.series_spec({"games": 7, "head_start": {"slot": "a", "wins": 1}})
    assert gf["win_at"] == 4 and model.games_to_play(gf) == 6 and model.start_score(gf) == {"a": 1, "b": 0} and model.format_label(gf) == "Bo7, 1-0 head start for A"
    for bad in ({"games": 0}, {"games": 3, "win_at": 1}, {"games": 2, "win_at": None, "scoring": "series"}, {"games": 3, "head_start": {"slot": "a", "wins": 2}},
                {"games": 2, "win_at": None, "head_start": {"slot": "a", "wins": 1}}, "Bo4"):
        with pytest.raises(model.ModelError):
            model.series_spec(bad)


def test_an_old_tournament_is_read_as_one_manual_stage_and_a_new_one_has_stages_and_entrants():
    w = Cup()
    old = _ok(TestClient(w.app).get(f"/api/tournaments/{w.tid}"))
    assert [s["virtual"] for s in old["stages"]] == [True] and old["entrants"] == []
    st = w.stage(rounds=[{"name": "Semifinals", "deadline": "2026-12-20T23:59:00+01:00"}, {"name": "Final"}])
    assert st["id"].startswith("TG") and st["type"] == "manual" and st["rounds"][0] == {"no": 1, "name": "Semifinals", "opens_at": None, "deadline": "2026-12-20T22:59+00:00", "settings": {}}
    assert w.admin.post(f"/api/tournaments/{w.tid}/stages", json={"stage": {"name": "Top 4", "type": "playoff"}}).json()["status"] == "bad_config"
    assert w.alice.post(f"/api/tournaments/{w.tid}/stages", json={"stage": {"name": "Mine"}}).status_code == 403
    e = _ok(w.admin.post(f"/api/tournaments/{w.tid}/entrants", json={"player": "Alice", "seed": 1}))
    assert e["id"].startswith("TE") and e["username"] == "Alice" and e["status"] == "confirmed"
    assert w.admin.post(f"/api/tournaments/{w.tid}/entrants", json={"player": "alice"}).json()["status"] == "already_in"
    assert w.admin.post(f"/api/entrants/{e['id']}", json={"status": "disqualified"}).json()["status"] == "bad_reason"
    assert _ok(w.admin.post(f"/api/entrants/{e['id']}", json={"seed": 2}))["seed"] == 2
    view = _ok(TestClient(w.app).get(f"/api/tournaments/{w.tid}"))
    assert [s["id"] for s in view["stages"]] == [st["id"]] and [x["username"] for x in view["entrants"]] == ["Alice"]
    actions = [a["action"] for a in _ok(w.admin.get(f"/api/tournaments/{w.tid}/audit"))["audit"]]
    assert actions[:4] == ["entrant_changed", "entrant_added", "stage_created", "tournament_created"]
    assert w.alice.get(f"/api/tournaments/{w.tid}/audit").status_code == 403


def test_settings_resolve_tournament_stage_round_series_game_and_the_coin_is_hidden_until_the_game_before_ends():
    w = Cup()
    st = w.stage(settings={"time_control": {"speed": "fast"}}, rounds=[{"name": "Final", "settings": {"peaceful": True}}])
    s = w.series("Alice", "Bobby", "Bo3", stage_id=st["id"], round=1, settings={"marine_worlds": True},
                 games={"1": {"marine_worlds": False}, "3": {"marine_worlds": "coin"}})
    assert s["stage_id"] == st["id"] and s["round"] == 1 and s["status"] == "open" and s["coins"] == {}
    g1, g2, g3 = s["matches"]
    assert g1["settings"] == {"time_control": {"speed": "fast"}, "peaceful": True, "marine_worlds": False}
    assert g2["settings"]["marine_worlds"] is True and g3["settings"]["marine_worlds"] == "coin"            # (game 3 waits: its coin is not shown)
    stored = w.ms.docs.get("series", s["id"])[0]["coins"]["3"]["marine_worlds"]
    w.win(s["id"], "Alice")
    assert _ok(w.admin.get(f"/api/series/{s['id']}"))["coins"] == {}                                     # (after game 1: still hidden)
    w.win(s["id"], "Bobby")
    after = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert after["coins"] == {"3": {"marine_worlds": stored}} and after["matches"][2]["settings"]["marine_worlds"] is stored
    assert w.admin.post(f"/api/tournaments/{w.tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3", "games": {"4": {}}}).json()["status"] == "bad_games"
    assert w.admin.post(f"/api/tournaments/{w.tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo3", "settings": {"marine_worlds": "coin"}}).json()["status"] == "bad_settings"


def test_a_coin_that_is_not_needed_is_never_shown():
    w = Cup()
    s = w.series("Alice", "Bobby", "Bo3", games={"3": {"marine_worlds": "coin"}})
    w.win(s["id"], "Alice")
    w.win(s["id"], "Alice")
    done = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert done["status"] == "finished" and done["coins"] == {} and done["matches"][2]["status"] == "not_needed" and done["matches"][2]["settings"]["marine_worlds"] == "coin"


def test_a_grand_final_with_a_head_start_and_the_head_start_is_refused_outside_finals():
    w = Cup()
    s = w.series("Alice", "Bobby", {"games": 3, "head_start": {"slot": "a", "wins": 1}})
    assert s["score"] == {"a": 1, "b": 0} and len(s["matches"]) == 2 and s["format"] == "Bo3, 1-0 head start for A"
    w.win(s["id"], "Alice")
    done = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert done["status"] == "finished" and done["winner"] == "a" and done["score"] == {"a": 2, "b": 0} and done["matches"][1]["status"] == "not_needed"
    w.ms.docs.put("stage", "TG99", {"id": "TG99", "tournament_id": w.tid, "type": "round_robin", "name": "Groups", "config": {}, "settings": {}, "rounds": [], "status": "open"}, 0, "x")
    r = w.admin.post(f"/api/tournaments/{w.tid}/series", json={"a": "Alice", "b": "Bobby", "format": {"games": 3, "head_start": {"slot": "a", "wins": 1}}, "stage_id": "TG99"})
    assert r.json()["status"] == "head_start"


def test_slots_wait_for_the_winner_and_the_loser_and_a_bye_advances_at_once():
    w = Cup()
    sf1, sf2 = w.series("Alice", "Bobby", "Bo1"), w.series("Catty", "Danny", "Bo1")
    final = w.series({"from": sf1["id"]}, {"from": sf2["id"]}, "Bo3")
    third = w.series({"from": sf1["id"], "take": "loser"}, {"from": sf2["id"], "take": "loser"}, "Bo1")
    assert final["status"] == "pending" and final["matches"] == [] and final["players"] == {"a": None, "b": None}
    w.win(sf1["id"], "Bobby")
    assert _ok(w.admin.get(f"/api/series/{final['id']}"))["status"] == "pending"
    w.win(sf2["id"], "Catty")
    f = _ok(w.admin.get(f"/api/series/{final['id']}"))
    t = _ok(w.admin.get(f"/api/series/{third['id']}"))
    assert f["status"] == "open" and [f["players"][x]["username"] for x in "ab"] == ["Bobby", "Catty"] and len(f["matches"]) == 3
    assert [t["players"][x]["username"] for x in "ab"] == ["Alice", "Danny"]
    bye = w.series("Alice", {"bye": True}, "Bo3")
    assert bye["status"] == "finished" and bye["winner"] == "a" and bye["bye"] is True and bye["matches"] == []
    nxt = w.series({"from": bye["id"]}, "Danny", "Bo1")
    assert nxt["status"] == "open" and nxt["players"]["a"]["username"] == "Alice"
    assert w.admin.post(f"/api/tournaments/{w.tid}/series", json={"a": {"bye": True}, "b": {"bye": True}, "format": "Bo1"}).json()["status"] == "bad_slot"
    assert w.admin.post(f"/api/tournaments/{w.tid}/series", json={"a": {"from": "TM1"}, "b": "Alice", "format": "Bo1"}).json()["status"] == "bad_slot"
    cancelled = _ok(w.admin.post(f"/api/series/{third['id']}/cancel", json={}))
    assert cancelled["status"] == "cancelled"


def test_an_admin_extends_a_deadline_with_a_reason_and_the_players_are_told():
    w = Cup()
    st = w.stage(rounds=[{"name": "Final", "opens_at": "2026-12-18T00:00:00Z", "deadline": "2026-12-21T00:00:00Z"}])
    w.series("Alice", "Bobby", "Bo3", stage_id=st["id"], round=1)
    assert w.admin.post(f"/api/stages/{st['id']}/deadline", json={"round": 1, "deadline": "2026-12-28T00:00:00Z"}).json()["status"] == "bad_reason"
    assert w.admin.post(f"/api/stages/{st['id']}/deadline", json={"round": 1, "deadline": "2026-12-17T00:00:00Z", "reason": "x"}).json()["status"] == "bad_deadline"
    assert w.admin.post(f"/api/stages/{st['id']}/deadline", json={"round": 2, "deadline": "2026-12-28T00:00:00Z", "reason": "x"}).json()["status"] == "no_round"
    out = _ok(w.admin.post(f"/api/stages/{st['id']}/deadline", json={"round": 1, "deadline": "2026-12-28T00:00:00+01:00", "reason": "Christmas"}))
    assert out["rounds"][0]["deadline"] == "2026-12-27T23:00+00:00"
    assert "deadline" in w.inbox("Alice") and "deadline" in w.inbox("Bobby")
    entry = _ok(w.admin.get(f"/api/tournaments/{w.tid}/audit"))["audit"][0]
    assert entry["action"] == "deadline_extended" and entry["reason"] == "Christmas" and entry["detail"] == {"before": "2026-12-21T00:00+00:00", "after": "2026-12-27T23:00+00:00"} and entry["actor"] == "Carol"
    assert w.alice.post(f"/api/stages/{st['id']}/deadline", json={"round": 1, "deadline": "2026-12-29T00:00:00Z", "reason": "me"}).status_code == 403


# ---- the players sign up themselves (plan section 11) ----------------------------------------------------------------------------------

def _iso(w, minutes):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(w.now[0] + minutes * 60, timezone.utc).isoformat()


def test_players_sign_up_themselves_a_full_tournament_has_a_waiting_list_and_a_place_that_comes_free_moves_it_up():
    w = Cup()
    assert w.alice.post(f"/api/tournaments/{w.tid}/register", json={}).json()["status"] == "no_registration"
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": {"opens_at": _iso(w, 10), "closes_at": _iso(w, 600), "cap": 2}, "reason": "sign-up"}))
    assert w.alice.post(f"/api/tournaments/{w.tid}/register", json={}).json()["status"] == "registration_not_open"
    w.now[0] += 11 * 60
    assert TestClient(w.app).post(f"/api/tournaments/{w.tid}/register", json={}).status_code == 401
    assert _ok(w.alice.post(f"/api/tournaments/{w.tid}/register", json={}))["you"]["status"] == "confirmed"
    assert _ok(w.alice.post(f"/api/tournaments/{w.tid}/register", json={}))["count"] == 1            # (twice: nothing changes)
    assert _ok(w.bob.post(f"/api/tournaments/{w.tid}/register", json={}))["you"]["status"] == "confirmed"
    full = _ok(w.cat.post(f"/api/tournaments/{w.tid}/register", json={}))
    assert full["you"]["status"] == "waitlisted" and full["count"] == 2 and full["waitlist"] == 1
    assert "registered" in w.inbox("Catty")
    left = _ok(w.alice.post(f"/api/tournaments/{w.tid}/unregister", json={}))
    assert left["you"]["status"] == "withdrawn" and left["count"] == 2 and left["waitlist"] == 0
    view = _ok(w.cat.get(f"/api/tournaments/{w.tid}"))
    assert view["registration"]["you"]["status"] == "confirmed" and "entries" not in view["tournament"]
    assert {e["username"]: e["status"] for e in view["entrants"]} == {"Alice": "withdrawn", "Bobby": "confirmed", "Catty": "confirmed"}
    w.now[0] += 600 * 60
    assert w.dan.post(f"/api/tournaments/{w.tid}/register", json={}).json()["status"] == "registration_closed"
    assert w.bob.post(f"/api/tournaments/{w.tid}/unregister", json={}).json()["status"] == "registration_closed"
    listed = _ok(w.bob.get("/api/tournaments"))["tournaments"][0]
    assert listed["registration"]["state"] == "closed" and listed["registration"]["you"]["status"] == "confirmed"


def test_a_check_in_turns_a_signed_up_player_into_an_entrant_and_an_admin_can_still_add_or_remove_one():
    w = Cup()
    reg = {"closes_at": _iso(w, 60), "check_in": {"opens_at": _iso(w, 60), "closes_at": _iso(w, 120)}}
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": reg}))
    assert _ok(w.alice.post(f"/api/tournaments/{w.tid}/register", json={}))["you"]["status"] == "registered"
    assert w.alice.post(f"/api/tournaments/{w.tid}/check_in", json={}).json()["status"] == "check_in_not_open"
    w.now[0] += 61 * 60
    assert w.bob.post(f"/api/tournaments/{w.tid}/check_in", json={}).json()["status"] == "not_signed_up"
    assert _ok(w.alice.post(f"/api/tournaments/{w.tid}/check_in", json={}))["you"]["status"] == "confirmed"
    added = _ok(w.admin.post(f"/api/tournaments/{w.tid}/entrants", json={"player": "Danny"}))          # (an exception: the sign-up is closed)
    assert added["status"] == "confirmed" and "registered" in w.inbox("Danny")
    _ok(w.admin.post(f"/api/entrants/{added['id']}", json={"status": "withdrawn", "reason": "asked to leave"}))
    assert _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["registration"]["count"] == 1
    bad = w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": {"opens_at": _iso(w, 10), "closes_at": _iso(w, 5)}})
    assert bad.json()["status"] == "bad_registration"
    assert w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": {"cap": 1}}).json()["status"] == "bad_registration"
    assert _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": False}))["registration"] is None


def test_the_list_gives_each_tournament_its_phase_and_stage_formats_and_a_waiting_player_their_place_in_the_queue():
    w = Cup()
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"registration": {"closes_at": _iso(w, 600), "cap": 2}, "reason": "sign-up"}))
    w.stage(type="manual")
    for c in (w.alice, w.bob, w.cat, w.dan):
        _ok(c.post(f"/api/tournaments/{w.tid}/register", json={}))
    row = _ok(w.dan.get("/api/tournaments"))["tournaments"][0]
    assert row["phase"] == "upcoming" and row["stages"] == [{"name": "Final Four", "type": "manual", "format": None}]
    assert row["registration"]["you"] == {**row["registration"]["you"], "status": "waitlisted", "position": 2}
    assert _ok(w.cat.get(f"/api/tournaments/{w.tid}"))["registration"]["you"]["position"] == 1
    assert "position" not in _ok(w.alice.get("/api/tournaments"))["tournaments"][0]["registration"]["you"]
    s = w.series("Alice", "Bobby", "Bo1")
    page = _ok(w.alice.get(f"/api/tournaments/{w.tid}"))
    assert page["phase"] == "underway" and page["brief"][0]["name"] == "Final Four"
    w.win(s["id"], "Alice")
    assert _ok(w.alice.get("/api/tournaments"))["tournaments"][0]["phase"] == "finished"
