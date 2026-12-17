"""Peaceful mode in games played on the site (GameConfig.peaceful; docs/tournament_revamp_plan.md T0c): the hostile abilities get their peaceful effects, from the creation of a
live game, a lobby game, a sandbox game or a tournament game, and a live turn with each of them plays to its end."""
import dataclasses

import pytest

from ark_nova.engine import game
from ark_nova.engine.game import apply, legal_actions
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService

from tests.test_animal_abilities import _play, _start, _zoo


def _play_out(s):
    """Takes the first effect / move offered until the turn waits for its confirmation."""
    for _ in range(60):
        if s.prompt is None or s.prompt.kind == "confirm_turn":
            return s
        acts = legal_actions(s)
        pick = [a for a in acts if a.kind == "choose_effect"] or [a for a in acts if a.kind not in ("skip_effect", "undo_last", "restart_turn")] or acts
        s = apply(s, pick[0])
    raise AssertionError("the turn did not end")


@pytest.mark.parametrize("card,hostile,peaceful", [
    ("A449", "venom", ("gain", "xtoken")),                 # Platypus: Venom 1 -> 1 X token
    ("A456", "pilfer", ("gain", "money")),                 # Barbary Macaque: Pilfering 1 -> 3 money or Sprint 1
    ("A485", "hypnosis", ("ability", "Determination")),    # Common European Adder: Hypnosis 3 -> Determination
    ("A482", "constrict", None),                           # Anaconda: Constriction -> Clever after the action
])
def test_each_hostile_ability_has_its_peaceful_effect_in_a_live_turn(card, hostile, peaceful):
    for on in (False, True):
        s = _zoo(card)
        s.config = dataclasses.replace(s.config, peaceful=on, confirm_turns=True)
        s = _play(_start(s), card, settle=False)
        kinds = [(e["kind"], e.get("res") or e.get("name")) for e in s.prompt.args["pending"]]
        assert any(k == hostile for k, _ in kinds) is (not on)
        if on and peaceful:
            assert peaceful in kinds
        if on:
            assert _play_out(s).prompt.kind == "confirm_turn"


def test_a_live_game_a_sandbox_and_a_tournament_setting_carry_the_option():
    svc = LiveService(FakeKeeper())
    g = svc.create(game_mode="random-mirrored", peaceful=True)
    assert svc._load(g["game_id"]).state.config.peaceful and svc.skeleton(g["game_id"])["peaceful"] and svc.lobby(g["game_id"])["peaceful"]
    plain = svc.create(game_mode="random-mirrored")
    assert not svc._load(plain["game_id"]).state.config.peaceful and svc.skeleton(plain["game_id"])["peaceful"] is False
    assert game.new_game({"game_mode": "random-mirrored", "peaceful": True}, ["1", "2"], 4).config.peaceful
    from ark_nova.replay import sandbox
    s, _ = sandbox.new_game(False, ["1", "2"], 0, seed=5, peaceful=True)
    assert s.config.peaceful and sandbox.skeleton(s)["peaceful"]
    from ark_nova.tournaments.service import check_settings
    assert check_settings({"peaceful": True}) == {"peaceful": True}


def test_a_lobby_keeps_the_option_and_hands_it_over():
    from ark_nova.live.lobbies import MemoryLobbies
    lobbies = MemoryLobbies()
    a, b = {"id": "A1", "username": "alice"}, {"id": "A2", "username": "bob"}
    v = lobbies.op_create(a, {"game_mode": "random-mirrored", "peaceful": True})
    assert v["peaceful"] is True
    lobbies.op_join(b, v["id"], seat=1)
    assert lobbies.op_begin_start(a, v["id"])["peaceful"] is True
    assert lobbies.op_create({"id": "A3", "username": "cat"}, {"game_mode": "random-mirrored"})["peaceful"] is False
