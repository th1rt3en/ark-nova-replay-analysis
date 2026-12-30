"""The games on the statistics page (live/sitestats.py, `/api/admin/games`)."""
import json

from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.live import registry as reg
from ark_nova.live.sitestats import CACHE_SECONDS, SiteGames
from ark_nova.tournaments.store import MemoryDocs
from test_presence import Idx, Logs

NOW = 1_798_632_000.0                                            # 2026-12-30 12:00 UTC


def _row(n, status, hours_ago, mode="ark960", names=("Ann", "Bob"), result=None, **cfg):
    at = reg._ts((NOW - hours_ago * 3600) * 1000) if hours_ago is not None else None
    return {"table_id": f"p{n}", "table_number": n, "event_seq": 1, "status": status, "started_at": at, "player_names": list(names), "marine_worlds": True,
            "config": json.dumps({"options": {"game_mode": mode}, **cfg}), "result": json.dumps(result) if result else None}


def _world():
    r = reg.FakeRegistry()
    tour = {"tournament_id": "TR1", "tournament_name": "Old name"}
    for row in (_row(1, "finished", 1, result={"turns": 60}), _row(2, "conceded", 2, mode="ark360", rated=True), _row(3, "conceded", 3, mode="original", scavenge={"public": {}}, result={"reason": "overtime", "turns": 9}),
                _row(4, "playing", 13, names=("Ann", "Cid"), tournament=tour, rated=True), _row(5, "cancelled", 1), _row(6, "waiting", None), _row(7, "finished", 24 * 40, mode="random-mirrored")):
        r.append(row)
    docs = MemoryDocs()
    docs.put("tournament", "TR1", {"id": "TR1", "name": "Emu Cup"}, 0, "x")
    docs.put("tournament", "TR2", {"id": "TR2", "name": "Archive", "archived": True}, 0, "x")
    for i, (tid, status) in enumerate((("TR1", "finished"), ("TR2", "finished"), ("TR1", "open"))):
        docs.put("match", f"TM{i}", {"id": f"TM{i}", "tournament_id": tid, "status": status, "result": {"venue": "bga", "ended_at": "2026-12-29T10:00:00+00:00"}}, 0, "x")
    return r, docs


def test_games_are_counted_per_day_type_and_place():
    r, docs = _world()
    s = SiteGames(r, docs, clock=lambda: NOW).stats(30, 0)
    p, t = s["range"]["playground"], s["range"]["tournament"]
    assert (p["played"], p["finished"], p["conceded"], p["overtime"], p["stopped"], p["rated"]) == (3, 1, 1, 1, 1, 1)
    assert (t["played"], t["running"]) == (1, 1) and s["range"]["bga"] == 1 and s["range"]["players"] == 3
    assert s["all_time"]["playground"]["played"] == 4
    today = int(NOW // 86400)
    assert s["per_day"] == [{"day": today - 1, "playground": {}, "tournament": 1, "bga": 1, "players": 2}, {"day": today, "playground": {"ark960": 2, "scavenging": 1}, "tournament": 0, "bga": 0, "players": 2}]
    assert [(m["id"], m["label"], m["playground"], m["tournament"], m["avg_turns"]) for m in s["modes"]] == [("ark960", "Ark960", 2, 1, 30.0), ("scavenging", "Scavenging", 1, 0, None)]
    assert s["tournaments"] == [{"id": "TR1", "name": "Emu Cup", "here": 1, "bga": 1}]
    assert s["top_players"][0] == {"name": "Ann", "games": 4, "tournament": 1}


def test_the_days_are_the_viewers():
    r, docs = _world()
    s = SiteGames(r, docs, clock=lambda: NOW).stats(1, 120)       # (two hours east: the game of 23:00 UTC was played today)
    assert s["range"]["tournament"]["played"] == 1 and s["range"]["bga"] == 0


def test_the_rows_are_kept_for_a_while():
    r, docs = _world()
    now = [NOW]
    g = SiteGames(r, docs, clock=lambda: now[0])
    g.stats()
    r.down = True
    assert g.stats(7)["range"]["playground"]["played"] == 3       # (another range: no new query)
    r.down = False
    r.append(_row(8, "finished", 1))
    now[0] += CACHE_SECONDS + 1
    assert g.stats()["range"]["playground"]["played"] == 4


def test_the_route_needs_the_secret_and_a_failure_is_a_502():
    app = create_app(Settings(cache_dir="off", internal_secret="s3cret"), Idx(), Logs())
    c, h = TestClient(app), {"X-Admin-Secret": "s3cret"}
    assert c.get("/api/admin/games").status_code == 403 and c.get("/api/admin/games", headers={"X-Admin-Secret": "no"}).status_code == 403
    assert c.get("/api/admin/games", headers=h).json()["range"]["playground"]["played"] == 0           # (no live games on this server)
    r = reg.FakeRegistry()
    r.down = True
    app.state.site_games = SiteGames(r)
    got = c.get("/api/admin/games?days=7&tz=60", headers=h)
    assert got.status_code == 502 and got.json()["status"] == "games_unavailable"
