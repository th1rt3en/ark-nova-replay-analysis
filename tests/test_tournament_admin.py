"""The admin powers and the scheduling of work package T5 (docs/tournament_revamp_plan.md sections 8 and 10): game and series results set or voided by an admin, the
downstream rule (a series that has not started gets the right player, a started one is marked affected and the admin keeps or resets it), disqualification with kept /
annulled results, a reserve, a new draw, deadlines per series, the overdue list and the reminders sent once."""
import pytest

from ark_nova.accounts import rating as elo
from test_tournament_stages import _seeded_cup, _series_by_label
from test_tournament_structure import Cup, _ok


@pytest.fixture(autouse=True)
def _short_rated_games(monkeypatch):
    monkeypatch.setattr(elo, "MIN_RATED_TURNS", 0)


def _open_match(w, sid):
    return next(m for m in _ok(w.admin.get(f"/api/series/{sid}"))["matches"] if m["status"] == "open")


def _start(w, sid):
    """Both players of the series' open game are ready: the table runs (nobody has moved). -> (match id, game id)"""
    m = _open_match(w, sid)
    clients = {"Alice": w.alice, "Bobby": w.bob, "Catty": w.cat, "Danny": w.dan}
    _ok(clients[m["players"]["a"]["username"]].post(f"/api/matches/{m['id']}/ready", json={}))
    return m["id"], _ok(clients[m["players"]["b"]["username"]].post(f"/api/matches/{m['id']}/ready", json={}))["game_id"]


def _audit(w):
    return [a["action"] for a in _ok(w.admin.get(f"/api/tournaments/{w.tid}/audit"))["audit"]]


def test_an_admin_sets_a_game_and_voids_one_and_the_series_follows():
    w = Cup()
    s = w.series("Alice", "Bobby", "Bo3")
    g1 = _open_match(w, s["id"])
    assert w.admin.post(f"/api/matches/{g1['id']}/override", json={"winner": "a"}).json()["status"] == "bad_reason"
    v = _ok(w.admin.post(f"/api/matches/{g1['id']}/override", json={"winner": "a", "reason": "Bobby's client crashed", "public": True}))
    assert v["status"] == "finished" and v["result"]["outcome"] == "admin" and v["result"]["admin"]["reason"] == "Bobby's client crashed"
    assert _ok(w.admin.get(f"/api/series/{s['id']}"))["score"] == {"a": 1, "b": 0}
    w.win(s["id"], "Alice")                                                         # (game 2 opened by itself and is played)
    done = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert done["status"] == "finished" and done["winner"] == "a" and [m["status"] for m in done["matches"]] == ["finished", "finished", "not_needed"]
    _ok(w.admin.post(f"/api/matches/{g1['id']}/override", json={"winner": "void", "reason": "a replay was agreed"}))
    back = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert back["status"] == "open" and back["score"] == {"a": 1, "b": 0} and back["matches"][0]["status"] == "open" and back["matches"][2]["status"] == "waiting"
    assert back["matches"][0]["games"][-1]["status"] == "voided" and "reason" not in back["matches"][0]["games"][-1]
    hidden = _ok(w.admin.post(f"/api/matches/{back['matches'][0]['id']}/override", json={"winner": "b", "reason": "private reason"}))
    assert hidden["result"]["admin"] == {"at": hidden["result"]["admin"]["at"], "public": False}           # (not public: no reason on the page)
    assert _audit(w).count("game_overridden") == 3
    assert w.alice.post(f"/api/matches/{g1['id']}/override", json={"winner": "a", "reason": "x"}).status_code == 403


def test_a_series_result_moves_on_and_a_started_series_is_marked_affected():
    w = _seeded_cup()
    st = w.stage(type="single_elim", config={"format": "Bo1"})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    s = _series_by_label(w)
    sf1, sf2 = s["Semifinals 1"], s["Semifinals 2"]                                 # Alice - Danny, Bobby - Catty
    wo = _ok(w.admin.post(f"/api/series/{sf1['id']}/override", json={"winner": "b", "reason": "Alice did not show", "walkover": True}))
    assert wo["status"] == "finished" and wo["winner"] == "b" and wo["score"] == {"a": 0, "b": 1} and wo["override"]["walkover"] is True
    w.win(sf2["id"], "Bobby")
    final = _series_by_label(w)["Final"]
    assert [final["players"][x]["username"] for x in "ab"] == ["Danny", "Bobby"] and final["status"] == "open"
    _ok(w.admin.post(f"/api/series/{sf1['id']}/override", json={"winner": "a", "score": {"a": 1, "b": 0}, "reason": "Alice did show: the admin got it wrong"}))
    final = _series_by_label(w)["Final"]                                            # (not started: the slot simply changes)
    assert [final["players"][x]["username"] for x in "ab"] == ["Alice", "Bobby"] and final["status"] == "open" and not final.get("affected")
    mid, _ = _start(w, final["id"])
    _ok(w.admin.post(f"/api/series/{sf1['id']}/override", json={"winner": "b", "score": {"a": 0, "b": 1}, "reason": "the walkover stands after all"}))
    final = _series_by_label(w)["Final"]
    assert final["affected"]["should_be"] == w.id_of("Danny") and [final["players"][x]["username"] for x in "ab"] == ["Alice", "Bobby"]
    assert any(r["series"] == final["id"] and r["why"][0]["kind"] == "affected" for r in _ok(w.admin.get(f"/api/tournaments/{w.tid}/overdue"))["series"])
    _ok(w.admin.post(f"/api/series/{final['id']}/affected", json={"choice": "reset", "reason": "play it with the right player"}))
    final = _series_by_label(w)["Final"]
    assert [final["players"][x]["username"] for x in "ab"] == ["Danny", "Bobby"] and final["status"] == "open" and not final.get("affected")
    w.win(final["id"], "Danny")
    assert _series_by_label(w)["Final"]["winner"] == "a"
    assert {"series_overridden", "affected_reset"} <= set(_audit(w))


def test_a_disqualification_ends_the_running_game_unrated_and_gives_walkovers_or_annuls():
    w = _seeded_cup()
    st = w.stage(name="League", type="round_robin", config={"format": "Bo1", "groups": 1, "standings": {"points": "series", "tiebreakers": ["game_diff"]}})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    series = [x for x in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["series"] if x["stage_id"] == st["id"]]
    pair = lambda x: {x["players"]["a"]["username"], x["players"]["b"]["username"]}       # noqa: E731
    w.win(next(x for x in series if pair(x) == {"Alice", "Danny"})["id"], "Danny")
    w.win(next(x for x in series if pair(x) == {"Bobby", "Danny"})["id"], "Bobby")
    before = w.ratings("Catty", "Danny")
    running = next(x for x in series if pair(x) == {"Catty", "Danny"})
    _, gid = _start(w, running["id"])
    refused = w.admin.post(f"/api/tournaments/{w.tid}/remove", json={"player": "Danny", "how": "disqualified", "reason": "cheating"}).json()
    assert refused["status"] == "bad_played"                                       # (the admin must say what happens to the played series)
    r = _ok(w.admin.post(f"/api/tournaments/{w.tid}/remove", json={"player": "Danny", "how": "disqualified", "played": "annul", "reason": "cheating"}))
    assert len(r["walkovers"]) == 1 and len(r["annulled"]) == 2                    # (the two played series; the walkover is annulled too, as the admin chose)
    assert w.ratings("Catty", "Danny") == before                                    # (the running game was ended: nobody is rated)
    rows = {x["username"]: x for x in _ok(w.admin.get(f"/api/stages/{st['id']}/standings"))["tables"][0]["rows"]}
    assert rows["Danny"]["played"] == 0 and rows["Catty"]["played"] == 0 and rows["Bobby"]["played"] == 0 and rows["Alice"]["played"] == 0
    assert next(e for e in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["entrants"] if e["username"] == "Danny")["status"] == "disqualified"
    m = next(x for x in _ok(w.admin.get(f"/api/series/{running['id']}"))["matches"])
    assert m["status"] == "not_needed" and m["games"][-1] == {"game_id": gid, "status": "ended_by_admin"}


def test_a_withdrawal_in_a_bracket_gives_the_opponent_a_bye_and_kept_results_stay():
    w = _seeded_cup()
    st = w.stage(type="single_elim", config={"format": "Bo1"})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    s = _series_by_label(w)
    w.win(s["Semifinals 1"]["id"], "Alice")
    r = _ok(w.admin.post(f"/api/tournaments/{w.tid}/remove", json={"player": "Alice", "how": "withdrawn", "played": "keep", "reason": "on holiday"}))
    assert r["byes"] == [s["Final"]["id"]] and r["annulled"] == []
    w.win(s["Semifinals 2"]["id"], "Catty")
    final = _series_by_label(w)["Final"]
    assert final["status"] == "finished" and final["bye"] is True and final["winner"] == "b"
    assert _series_by_label(w)["Semifinals 1"]["winner"] == "a"


def test_a_reserve_takes_a_place_before_the_first_game_and_a_stage_is_drawn_again():
    w = _seeded_cup(3)
    st = w.stage(name="League", type="round_robin", config={"format": "Bo1", "groups": 1})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    first_seed = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["stages"][0]["draw"]["seed"]
    r = _ok(w.admin.post(f"/api/stages/{st['id']}/replace", json={"out": "Catty", "in": "Danny", "reason": "Catty cannot play"}))
    assert len(r["series"]) == 2
    names = {x["players"][k]["username"] for x in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["series"] if x["stage_id"] == st["id"] and x["status"] != "cancelled" for k in "ab"}
    assert names == {"Alice", "Bobby", "Danny"}
    statuses = {e["username"]: e["status"] for e in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["entrants"]}
    assert statuses["Catty"] == "withdrawn" and statuses["Danny"] == "confirmed"
    again = _ok(w.admin.post(f"/api/stages/{st['id']}/redraw", json={"reason": "a wrong seed", "players": ["Alice", "Bobby", "Danny"]}))
    assert again["series_count"] == 3 and again["old_draws"][0]["seed"] == first_seed and "coin" not in again["draw"]
    d = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))
    assert len(d["stages"][0]["series_ids"]) == 3
    one = next(x for x in d["series"] if x["id"] in d["stages"][0]["series_ids"])
    w.win(one["id"], one["players"]["a"]["username"])
    assert w.admin.post(f"/api/stages/{st['id']}/redraw", json={"reason": "again"}).json()["status"] == "started"
    assert w.admin.post(f"/api/stages/{st['id']}/replace", json={"out": one["players"]["a"]["username"], "in": "Catty", "reason": "x"}).json()["status"] == "played"


def test_deadlines_the_overdue_list_and_reminders_sent_once():
    w = Cup()
    s = w.series("Alice", "Bobby", "Bo3")
    hour = 3600
    from datetime import datetime, timedelta
    deadline = (datetime.fromisoformat(w.ms._now_iso()) + timedelta(hours=40)).isoformat()
    _ok(w.admin.post(f"/api/series/{s['id']}/deadline", json={"deadline": deadline, "reason": "the round is long"}))
    assert w.ms.tick()["sent"] == 1 and w.ms.tick()["sent"] == 0                    # (48 h: once)
    w.now[0] += 20 * hour
    assert w.ms.tick()["sent"] == 1 and w.ms.tick()["sent"] == 0                    # (24 h: once)
    assert w.inbox("Alice").count("reminder") == 2
    w.now[0] += 30 * hour
    rows = _ok(w.admin.get(f"/api/tournaments/{w.tid}/overdue"))["series"]
    assert [x["kind"] for x in rows[0]["why"]] == ["deadline_passed"] and rows[0]["players"] == ["Alice", "Bobby"]
    w.now[0] += 30 * hour                                                            # (more than 3 days open, no time agreed)
    assert w.ms.tick()["sent"] == 1 and w.ms.tick()["sent"] == 0
    assert {x["kind"] for x in _ok(w.admin.get(f"/api/tournaments/{w.tid}/overdue"))["series"][0]["why"]} == {"deadline_passed", "no_time"}
    _ok(w.alice.post(f"/api/series/{s['id']}/time", json={"time": "2027-01-09T19:00:00+00:00"}))
    assert all(m["time"]["at"] == "2027-01-09T19:00+00:00" for m in _ok(w.admin.get(f"/api/series/{s['id']}"))["matches"])
    assert w.alice.post("/internal/tournaments/tick").status_code == 401


def test_a_player_writes_when_they_can_play_and_the_opponent_sees_it():
    w = _seeded_cup(2)
    s = w.series("Alice", "Bobby", "Bo1")
    _ok(w.alice.post(f"/api/tournaments/{w.tid}/availability", json={"text": "  evenings   CET "}))
    seen = _ok(w.bob.get(f"/api/matches/{_open_match(w, s['id'])['id']}"))
    assert seen["players"]["a"]["availability"] == "evenings CET" and "availability" not in seen["players"]["b"]
    assert w.cat.post(f"/api/tournaments/{w.tid}/availability", json={"text": "x"}).json()["status"] == "not_entrant"
