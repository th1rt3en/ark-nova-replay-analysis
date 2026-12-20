"""Settings `live_modes` (LIVE_MODES): only these game modes can be started by the players, at a table by link and in a lobby (production: Ark960 only, owner 2026-12-20)."""

from fastapi.testclient import TestClient

import test_rated_games
from test_rated_games import Idx, Logs
from ark_nova.api.main import create_app
from ark_nova.config import Settings


class World(test_rated_games.World):
    def __init__(self, modes):
        super().__init__()
        self.app = create_app(Settings(cache_dir="off", live_modes=frozenset(modes)), Idx(), Logs(), live=self.service, accounts=self.accounts)


def test_only_the_open_modes_are_offered_and_accepted():
    w = World({"ark960"})
    alice = w.browser("Alice")
    opts = alice.get("/api/live/options").json()
    assert [m["id"] for m in opts["game_modes"]] == ["ark960"] and opts["default"] == "ark960"
    for mode in ("original", "random-mirrored", None):                                  # (None: the default mode, random-mirrored, is closed too)
        r = alice.post("/api/games", json={"game_mode": mode} if mode else {})
        assert r.status_code == 422 and r.json()["status"] == "bad_mode", (mode, r.text)
    assert alice.post("/api/games", json={"game_mode": "ark960"}).status_code == 200
    r = alice.post("/api/lobbies", json={"game_mode": "free-select"})
    assert r.status_code == 422 and r.json()["status"] == "bad_mode"
    assert alice.post("/api/lobbies", json={"game_mode": "ark960"}).status_code == 200


def test_without_the_setting_every_mode_is_open():
    w = World(())
    alice = w.browser("Alice")
    assert {"original", "random-mirrored", "free-select", "ark960"} <= {m["id"] for m in alice.get("/api/live/options").json()["game_modes"]}
    assert alice.post("/api/games", json={"game_mode": "original"}).status_code == 200
