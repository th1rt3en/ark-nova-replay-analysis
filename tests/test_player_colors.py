"""Preferred player colours (owner 2026-12-20): live/colors.py and the live service."""
import random

import pytest
from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.live import colors
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService
from test_live_service import Idx, Logs, Player, _entered

G, B, W, K = "#30a638", "#1863a5", "#ffffff", "#000000"


def test_own_primary_is_always_yours_and_a_clash_shows_the_secondary():
    cfg = {"colors_0": [G, K], "colors_1": [G, W]}
    assert colors.colors_for(cfg, 0) == [G, W]
    assert colors.colors_for(cfg, 1) == [K, G]
    assert colors.colors_for(cfg, None) == [G, W]                                # spectators: the first player's primary, the second player's secondary
    assert colors.colors_for({"colors_0": [G, K], "colors_1": [B, W]}, None) == [G, B]       # different primaries: both primaries
    assert colors.colors_for({}, 0) == colors.DEFAULTS


def test_a_series_keeps_the_first_player_of_game_one_in_front():
    cfg = {"colors_0": [B, W], "colors_1": [G, K], "account_0": "a", "account_1": "b", "tournament": {"series_first": "b"}}
    assert colors.colors_for(cfg, None) == [B, G]
    same = {"colors_0": [G, W], "colors_1": [G, K], "account_0": "a", "account_1": "b", "tournament": {"series_first": "b"}}
    assert colors.colors_for(same, None) == [W, G]                               # b went first in game 1: b has the primary, a shows the secondary, in every game
    assert colors.clean("#30A638", "#000000") == (G, K)
    with pytest.raises(ValueError):
        colors.clean(G, G)
    with pytest.raises(ValueError):
        colors.clean("#123456", G)


def test_the_service_freezes_the_colours_and_shows_each_viewer_their_own():
    prefs = {"1": (G, K), "2": (G, W)}
    service = LiveService(FakeKeeper(), engine_version="test")
    service.color_prefs = lambda acc: prefs.get(acc)
    client = _entered(TestClient(create_app(Settings(cache_dir="off"), Idx(), Logs(), live=service)))
    made = service.create(seat_accounts=["1", "2"])
    gid, toks = made["game_id"], made["tokens"]
    prefs["1"] = (B, K)                                                          # a later change does not recolour the game
    seen = [[p["color"] for p in service.skeleton(gid, t)["players"]] for t in toks]
    assert seen[0] == [G, W] and seen[1] == [K, G]
    assert [p["color"] for p in service.skeleton(gid, None)["players"]] == [G, W]
