"""Work package T7 (docs/tournament_revamp_plan.md): the private chat of a series (its two players and the admins, nobody else) and "my tournaments", the series a
player has to play with the next thing to do."""
import pytest

from ark_nova.accounts import rating as elo
from test_tournament_structure import Cup, _ok


@pytest.fixture(autouse=True)
def _short_rated_games(monkeypatch):
    monkeypatch.setattr(elo, "MIN_RATED_TURNS", 0)


def test_the_series_chat_is_for_its_players_and_the_admins():
    w = Cup()
    s = w.series("Alice", "Bobby", "Bo3")
    room = f"/api/chat/series/{s['id']}"
    _ok(w.alice.post(room, json={"text": "Tonight at 8?"}))
    _ok(w.bob.post(room, json={"text": "Fine by me"}))
    _ok(w.admin.post(room, json={"text": "Remember the deadline"}))
    msgs = _ok(w.bob.get(room + "?since=0"))["messages"]
    assert [m["text"] for m in msgs] == ["Tonight at 8?", "Fine by me", "Remember the deadline"]
    assert [m["kind"] for m in msgs] == ["player", "player", "admin"]
    assert w.cat.get(room + "?since=0").status_code == 403 and w.cat.post(room, json={"text": "hi"}).status_code == 403
    assert w.browser().get(room + "?since=0").status_code in (401, 403)
    assert w.alice.get("/api/chat/series/TS999?since=0").status_code == 404


def test_my_tournaments_lists_the_open_series_with_the_next_step():
    w = Cup()
    s = w.series("Alice", "Bobby", "Bo3")
    w.series("Catty", "Danny", "Bo1")
    mine = _ok(w.alice.get("/api/tournaments/mine"))
    assert [r["series"] for r in mine["series"]] == [s["id"]]
    row = mine["series"][0]
    assert row["opponent"] == "Bobby" and row["side"] == "a" and row["score"] == {"a": 0, "b": 0} and row["tournament"]["id"] == w.tid
    assert row["action"]["kind"] in ("ready", "time", "confirm", "soon") and row["action"]["match"]
    w.win(s["id"], "Alice")
    w.win(s["id"], "Alice")
    assert _ok(w.alice.get("/api/tournaments/mine"))["series"] == []
    assert w.browser().get("/api/tournaments/mine").status_code == 401


def test_the_preview_counts_the_series_of_a_chain_of_stages():
    w = Cup()
    body = {"players": 10, "stages": [
        {"type": "round_robin", "config": {"format": "Bo1", "groups": 2}},
        {"type": "playoff", "config": {"from": 0, "top": 2, "format": "Bo3", "third_place": True}},
        {"type": "tiebreak", "config": {"from": 0}}]}
    p = _ok(w.admin.post("/api/tournaments/preview", json=body))
    rr, po, tb = p["stages"]
    assert rr["players"] == 10 and rr["series"] == 20 and rr["per_player_games"] == 4 and len(rr["rounds"]) == 5
    assert po["players"] == 4 and po["series"] == 4 and po["per_player_games"] == 6 and [r["name"] for r in po["rounds"]] == ["Semifinals", "Final", "Third place"]
    assert tb["series"] == 0 and tb["note"]
    de = _ok(w.admin.post("/api/tournaments/preview", json={"players": 6, "stages": [{"type": "single_elim", "config": {"format": "Bo1"}}]}))["stages"][0]
    assert de["byes"] == 2 and de["series"] == 5
    assert w.admin.post("/api/tournaments/preview", json={"players": 8, "stages": [{"type": "playoff", "config": {"from": 0, "format": "Bo1"}}]}).status_code == 422
    assert w.alice.post("/api/tournaments/preview", json=body).status_code == 403


def test_a_change_of_a_match_or_series_is_announced_to_the_pages():
    w = Cup()
    topics = []
    w.ms.changed = topics.append
    s = w.series("Alice", "Bobby", "Bo1")
    m = s["matches"][0]
    _ok(w.alice.post(f"/api/matches/{m['id']}/ready", json={}))
    assert f"match:{m['id']}" in topics
    w.ms.changed = lambda topic: 1 / 0                                             # (a hub that fails changes nothing)
    w.win(s["id"], "Bobby")
    assert _ok(w.admin.get(f"/api/series/{s['id']}"))["winner"] == "b"
    topics.clear()
    w.ms.changed = topics.append
    _ok(w.admin.post(f"/api/series/{s['id']}/override", json={"winner": "a", "score": {"a": 1, "b": 0}, "reason": "a test"}))
    assert f"series:{s['id']}" in topics


def test_the_tournament_page_reads_each_kind_once():
    """The page of a drawn stage (here 6 players, Bo3: 15 series, 45 games) is a handful of store calls, not one per document (each is a D1 round trip in production)."""
    from test_tournament_stages import _seeded_cup
    w = _seeded_cup()
    for n in ("Eeeee", "Fffff"):
        w.browser(n)
        _ok(w.admin.post(f"/api/tournaments/{w.tid}/entrants", json={"player": n}))
    st = w.stage(type="round_robin", config={"format": "Bo3"})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    calls = []
    store = w.ms.docs._docs
    for m in ("get", "list"):
        f = getattr(store, m)
        setattr(store, m, lambda *a, _f=f, _m=m, **k: (calls.append(_m), _f(*a, **k))[1])
    page = _ok(w.browser().get(f"/api/tournaments/{w.tid}"))
    assert len(page["series"]) == 15 and len(calls) <= 12, calls
    calls.clear()
    _ok(w.browser().get(f"/api/matches/{page['series'][0]['matches'][0]['id']}"))
    assert len(calls) <= 8, calls
