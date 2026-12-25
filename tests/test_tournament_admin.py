"""The admin powers and the scheduling of work package T5 (docs/tournament_revamp_plan.md sections 8 and 10): game and series results set or voided by an admin, the
downstream rule (a series that has not started gets the right player, a started one is marked affected and the admin keeps or resets it), disqualification with kept /
annulled results, a reserve, a new draw, deadlines per series, the overdue list and the reminders sent once."""
import pytest

from test_tournament_stages import _seeded_cup, _series_by_label
from test_tournament_structure import Cup, _ok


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


def test_a_tournament_is_renamed_cancelled_or_deleted_and_a_cancelled_one_takes_no_changes():
    w = _seeded_cup(4)
    url = f"/api/tournaments/{w.tid}"
    assert _ok(w.admin.post(url, json={"name": "Winter Cup"}))["name"] == "Winter Cup"
    a, b = w.series("Alice", "Bobby", "Bo1"), w.series("Catty", "Danny", "Bo1")
    w.win(a["id"], "Alice")
    assert w.admin.post(url + "/delete", json={"reason": "a test"}).json()["status"] == "played"
    assert w.alice.post(url + "/cancel", json={"reason": "x"}).status_code == 403 and w.admin.post(url + "/cancel", json={}).json()["status"] == "bad_reason"
    _ok(w.admin.post(url + "/cancel", json={"reason": "too few players"}))
    d = _ok(w.cat.get(url))
    assert d["phase"] == "cancelled" and d["cancelled"]["reason"] == "too few players" and "by" not in d["cancelled"]
    assert {s["id"]: s["status"] for s in d["series"]} == {a["id"]: "finished", b["id"]: "cancelled"}
    assert "tournament_cancelled" in w.inbox("Catty") and not _ok(w.cat.get("/api/tournaments/mine"))["series"]
    for path, body in (("/stages", {"stage": {"name": "X", "type": "manual"}}), ("/entrants", {"player": "Danny"}), ("", {"registration": {}}), ("/cancel", {"reason": "again"})):
        assert w.admin.post(url + path, json=body).json()["status"] == "tournament_cancelled", path
    other = w.tournament()
    _ok(w.admin.post(f"/api/tournaments/{other}/delete", json={"reason": "made by mistake"}))
    assert w.admin.get(f"/api/tournaments/{other}").status_code == 404
    assert [t["id"] for t in _ok(w.admin.get("/api/tournaments"))["tournaments"]] == [w.tid]


def test_a_stage_is_removed_while_nothing_of_it_has_started_and_nothing_is_made_from_it():
    w = _seeded_cup(4)
    st = w.stage(type="round_robin", config={"format": "Bo1"})
    top = w.stage(type="playoff", config={"from": st["id"], "top": 2, "format": "Bo1"})
    assert w.admin.post(f"/api/stages/{st['id']}/remove", json={"reason": "wrong"}).json()["status"] == "used"
    _ok(w.admin.post(f"/api/stages/{top['id']}/remove", json={"reason": "wrong"}))
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    assert _ok(w.admin.post(f"/api/stages/{st['id']}/remove", json={"reason": "wrong"}))["series"] == 6
    d = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))
    assert [x for x in d["stages"] if not x.get("virtual")] == [] and {s["status"] for s in d["series"]} == {"cancelled"}
    assert w.admin.post(f"/api/stages/{st['id']}/draw", json={}).status_code in (404, 409)
    again = w.stage(type="round_robin", config={"format": "Bo1"})
    drawn = _ok(w.admin.post(f"/api/stages/{again['id']}/draw", json={}))
    first = _ok(w.admin.get(f"/api/series/{next(iter(drawn['draw']['series'].values()))}"))
    w.win(first["id"], first["players"]["a"]["username"])
    assert w.admin.post(f"/api/stages/{again['id']}/remove", json={"reason": "wrong"}).json()["status"] == "started"


def test_the_public_view_keeps_play_times_private_and_a_request_tells_the_tournament_page_once():
    w = _seeded_cup(4)
    _ok(w.alice.post(f"/api/tournaments/{w.tid}/timeslots", json={"pattern": {"tz": "Europe/Berlin", "slots": [[600, 720]]}}))
    d = _ok(w.bob.get(f"/api/tournaments/{w.tid}"))
    assert len(d["entrants"]) == 4 and not any("slots" in e or "availability" in e for e in d["entrants"])
    assert _ok(w.alice.get(f"/api/tournaments/{w.tid}"))["registration"]["you"]["slots_published"] is True
    st = w.stage(type="round_robin", config={"format": "Bo1"})
    heard = []
    w.ms.changed = heard.append
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    assert heard.count(f"tournament:{w.tid}") == 1


def test_a_player_without_an_id_is_drawn_and_plays_once_the_id_is_added():
    w = Cup()
    add = lambda **b: w.admin.post(f"/api/tournaments/{w.tid}/entrants", json=b)
    alice = _ok(add(player="Alice", seed=1))
    assert alice["player_id"] == w.id_of("Alice")                                              # (the username of an account finds it)
    ghost = _ok(add(player="Mister X", seed=2))
    assert ghost["player_id"] is None and ghost["username"] == "Mister X"
    assert add(player="mister x").json()["status"] == "already_in"
    assert add(player_id=w.id_of("Catty")).status_code == 422                                  # (an ID needs a name)
    assert add(player="Somebody", player_id="999999").json()["status"] == "no_account"
    assert add(player="P2").json()["status"] == "bad_name"
    st = w.stage(type="single_elim", config={"format": "Bo1"})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    page = _ok(w.alice.get(f"/api/tournaments/{w.tid}"))
    assert {e["username"]: e["player_id"] for e in page["entrants"]} == {"Alice": w.id_of("Alice"), "Mister X": None}
    s = page["series"][0]
    m = s["matches"][0]
    assert {p["username"] for p in s["players"].values()} == {"Alice", "Mister X"} and m["missing_id"] == ["Mister X"]
    r = w.alice.post(f"/api/matches/{m['id']}/ready", json={})
    assert r.status_code == 409 and r.json()["status"] == "no_player_id"
    assert w.alice.post(f"/api/matches/{m['id']}/time", json={"time": "2027-01-10T20:00:00Z"}).status_code == 409
    row, = _ok(w.alice.get("/api/tournaments/mine"))["series"]
    assert row["missing_id"] is True and row["action"]["kind"] == "wait" and row["opponent"] == "Mister X"

    link = lambda who, pid: who.post(f"/api/entrants/{ghost['id']}/player_id", json={"player_id": pid})
    assert link(w.alice, w.id_of("Bobby")).status_code == 403
    assert link(w.admin, "P99999").status_code == 404
    assert link(w.admin, w.id_of("Alice")).json()["status"] == "already_in"
    got = _ok(link(w.admin, w.id_of("Bobby")))
    assert (got["username"], got["player_id"], got["seed"]) == ("Bobby", w.id_of("Bobby"), 2)
    assert link(w.admin, w.id_of("Catty")).json()["status"] == "has_id"
    page = _ok(w.bob.get(f"/api/tournaments/{w.tid}"))
    assert "~TE" not in w.bob.get(f"/api/tournaments/{w.tid}").text and page["series"][0]["matches"][0]["missing_id"] == []
    assert [x["series"] for x in _ok(w.bob.get("/api/tournaments/mine"))["series"]] == [s["id"]]
    w.win(s["id"], "Bobby")                                                                    # (the game is made and played by both accounts)
    s = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert s["status"] == "finished" and s["players"][s["winner"]]["username"] == "Bobby"


def test_players_without_an_id_in_a_league_results_and_removal():
    w = Cup()
    names = ["Alice", "Ann", "Ben", "Cid"]
    ids = {n: _ok(w.admin.post(f"/api/tournaments/{w.tid}/entrants", json={"player": n, "seed": i + 1})) for i, n in enumerate(names)}
    st = w.stage(type="round_robin", config={"format": "Bo1"})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={"players": names}))
    d = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))
    sides = lambda s: {p["username"] for p in s["players"].values()}
    ben = [s for s in d["series"] if "Ben" in sides(s) and "Ann" not in sides(s)]                # (Ann is removed below, with all her three series still to play)
    side = "a" if ben[0]["players"]["a"]["username"] == "Ben" else "b"
    _ok(w.admin.post(f"/api/matches/{ben[0]['matches'][0]['id']}/override", json={"winner": side, "reason": "agreed"}))
    _ok(w.admin.post(f"/api/entrants/{ids['Ben']['id']}/player_id", json={"player_id": w.id_of("Catty")}))
    d = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))
    rows = {r["username"]: r for r in d["stages"][0]["standings"][0]["rows"]}
    assert set(rows) == {"Alice", "Ann", "Catty", "Cid"} and rows["Catty"]["points"] == 1     # (the result stays with the player)
    assert "Ben" not in [p["username"] for s in d["series"] for m in s["matches"] for p in ((m["result"] or {}).get("players") or [])]
    gone = _ok(w.admin.post(f"/api/tournaments/{w.tid}/remove", json={"player": ids["Ann"]["account_a"], "how": "withdrawn", "played": "keep", "reason": "ill"}))
    assert gone["player"] == "Ann" and len(gone["walkovers"]) == 3
    assert w.admin.post(f"/api/entrants/{ids['Ann']['id']}/player_id", json={"player_id": w.id_of("Danny")}).status_code == 409
    # a player who signed up and left again gets one entry, not two
    t2 = _ok(w.admin.post("/api/tournaments", json={"name": "Spring Cup", "registration": {"opens_at": None, "closes_at": None}}))["id"]
    _ok(w.dan.post(f"/api/tournaments/{t2}/register", json={}))
    _ok(w.dan.post(f"/api/tournaments/{t2}/unregister", json={}))
    e = _ok(w.admin.post(f"/api/tournaments/{t2}/entrants", json={"player": "Dee"}))
    _ok(w.admin.post(f"/api/tournaments/{t2}/entrants", json={"player": "Dee", "player_id": w.id_of("Danny")}))
    got = _ok(w.dan.get(f"/api/tournaments/{t2}"))
    assert [(x["id"], x["username"], x["status"]) for x in got["entrants"]] == [(e["id"], "Danny", "confirmed")] and got["registration"]["you"]["entrant"] == e["id"]
