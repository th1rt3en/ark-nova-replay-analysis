"""The promo cards Capybara (A341) and Promotion Team (S282): an option of our own games (`GameConfig.promo_cards`), off by default, never in a BGA replay (owner 2026-12-23)."""
import dataclasses

import pytest

from ark_nova import data
from ark_nova.engine import sponsor_extras
from ark_nova.engine.actions import Action
from ark_nova.engine.board import board_of, neighbours
from ark_nova.engine.build_action import footprint
from ark_nova.engine.effects import is_person
from ark_nova.engine.endgame import sponsor_points
from ark_nova.engine.game import apply, deck_cards, legal_actions, new_game
from ark_nova.engine.state import Building, GameConfig
from ark_nova.live import bgalog
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService
from ark_nova.replay import fork, sandbox
from tests.test_animal_abilities import _start, _zoo
from tests.test_engine_turn import _sponsor_state

PROMO = {"A341", "S282"}


def _everywhere(s) -> set:
    return set(s.main_deck) | set(s.main_discard) | {c for c in s.display if c} | {c for p in s.players for c in p.hand}


def test_the_option_is_off_by_default_and_never_on_for_a_bga_log():
    assert not GameConfig.__dataclass_fields__["promo_cards"].default          # (replay/config.py game_from_log never names it: a BGA replay and its forks play without the cards)
    for mw in (False, True):
        assert not PROMO & set(deck_cards("main", mw))
        assert set(deck_cards("main", mw, True)) - set(deck_cards("main", mw)) == PROMO
    for on in (False, True):
        s = new_game({"marine_worlds_flag": False, "maps": ["1", "1"], "promo_cards": on}, ["1", "2"], 7)
        assert (PROMO <= _everywhere(s)) is on and bool(PROMO & _everywhere(s)) is on
        for seed in (1, 99):                                                     # a fork keeps what the game has, reordered or not
            assert bool(PROMO & _everywhere(fork.reorder_decks(s, seed))) is on
        assert type(s).from_dict(s.to_dict()).config.promo_cards is on


def test_live_game_lobby_and_sandbox_carry_the_option():
    from ark_nova.live.lobbies import MemoryLobbies
    for on in (False, True):
        svc = LiveService(FakeKeeper())
        g = svc.create(game_mode="random-mirrored", promo_cards=on)
        assert svc._load(g["game_id"]).state.config.promo_cards is on and svc.lobby(g["game_id"])["promo_cards"] is on and svc.skeleton(g["game_id"])["promo_cards"] is on
        s, _ = sandbox.new_game(False, ["1"], seed=5, promo_cards=on)
        sk = sandbox.skeleton(s)
        assert sk["promo_cards"] is on and (PROMO <= set(sk["cards"])) is on
        lob = MemoryLobbies()
        v = lob.op_create({"id": "A1", "username": "a"}, {"game_mode": "random-mirrored", **({"promo_cards": True} if on else {})})
        lob.op_join({"id": "A2", "username": "b"}, v["id"], seat=1)
        assert v["promo_cards"] is on and lob.op_begin_start({"id": "A1", "username": "a"}, v["id"])["promo_cards"] is on


def _team(hand, level=2, deck=None, opponent=()):
    s = _sponsor_state()
    s.config = dataclasses.replace(s.config, confirm_turns=True, promo_cards=True)
    p = s.players[0]
    p.hand, p.x_tokens, p.reputation = list(hand), 5, 9
    p.action_cards[4].level = level
    s.players[1].sponsors = list(opponent)
    if deck is not None:
        s.main_deck = list(deck)
    return s


def _sponsor(s, key):
    s = apply(s, Action(0, "choose_action_card", {"type": "sponsors", "spend": 0}))
    return apply(s, Action(0, "play_sponsor", {"card": key, "from_display": False}))


def test_promotion_team_finds_a_person_and_pays_for_itself():
    s = _sponsor(_team(["S282"], deck=["A401", "S201", "S210", "A402", "S236"]), "S282")
    pending = s.prompt.args["pending"]
    assert sorted(e["kind"] for e in pending) == ["gain", "search_sponsor"]
    money, appeal = s.players[0].money, s.players[0].appeal
    i = next(j for j, e in enumerate(pending) if e["kind"] == "gain")
    paid = apply(s, next(a for a in legal_actions(s) if a.kind == "choose_effect" and a.args["index"] == i))
    assert (paid.players[0].money - money, paid.players[0].appeal - appeal) == (2, 1)
    assert "gains 2 money and 1 appeal (Promotion Team)" in bgalog.texts(s, next(a for a in legal_actions(s) if a.kind == "choose_effect" and a.args["index"] == i), paid, ["A", "B"])["full"]
    act = next(a for a in legal_actions(paid) if a.kind == "choose_effect")
    found = apply(paid, act)
    assert found.players[0].hand == ["S210"] and found.main_deck == ["A401", "S201", "A402", "S236"]          # the first person, the others keep their order
    line = "A draws Expert On The Americas from the deck (Promotion Team effect)"
    t = bgalog.texts(paid, act, found, ["A", "B"])
    assert line in t["full"] and line in t["1"] and line in t["spectator"]        # (a targeted draw is public)
    assert fork._LINE_TAGS[0][1].search(line)                                    # (the line has the board of the search, so the page plays the magnifying glass)


def test_the_trigger_pays_for_persons_in_any_zoo_only():
    s = _team(["S236", "S209"], deck=["A401"])
    s.players[0].sponsors = ["S282"]
    own = _sponsor(s, "S236")
    assert [e for e in own.prompt.args["pending"] if e.get("source") == "S282"]
    assert not [e for e in (_sponsor(s, "S209").prompt.args.get("pending") or []) if e.get("source") == "S282"]          # Technology Institute is no person
    s = _team(["S236"], opponent=["S282"])
    other = _sponsor(s, "S236")
    assert (other.players[1].money - s.players[1].money, other.players[1].appeal - s.players[1].appeal) == (2, 1)       # the other player's card pays at once


def test_promotion_team_counts_as_a_person_everywhere():
    assert is_person("S282")
    from ark_nova.engine.cards import search_deck
    assert search_deck(["A401", "S201", "S282"], ("person", None)) == "S282"     # Lagoon: a hired worker, the start of the game
    s = _team(["S282"])
    from ark_nova.engine import animal_abilities
    s.players[0].hand = ["S282", "S209"]
    assert animal_abilities._marketing_options(s, 0, {"free": True, "person": True}) == ["S282"]          # the free person sponsor of the project bonus
    s.players[0].sponsors = ["S270", "S282"]
    sent = [a.args.get("send") for a in sponsor_extras.legal(s, {"kind": "expedition", "source": "S270"}, 0, 0)]
    assert "S282" in sent


@pytest.mark.parametrize("others,cons", [(3, 0), (4, 1), (6, 1)])
def test_five_persons_are_one_conservation_point_at_the_end(others, cons):
    s = _team([])
    persons = [k for k in deck_cards("main", True) if is_person(k)]
    s.players[0].sponsors = ["S282", "S209", *persons[:others]]
    assert sponsor_points(s, 0, "S282") == {"conservation": cons, "appeal": 0}


def _capybara(at_water: bool, cover: bool = False):
    s = _zoo("A341")
    s.config = dataclasses.replace(s.config, confirm_turns=True, promo_cards=True)
    p = s.players[0]
    bd = board_of(p)
    water = {c for c, t in bd.terrain.items() if t == "water"}
    p.buildings = []
    spot = None
    for x, y in sorted(bd.cells):
        for r in range(6):
            cells = footprint("petting-zoo", x, y, r)
            if all(c in bd.cells and bd.terrain.get(c) == "plain" for c in cells):
                touches = {n for c in cells for n in neighbours(c)} & water
                if bool(touches) is at_water:
                    spot = spot or (x, y, r, touches)
    x, y, r, touches = spot
    p.buildings = [Building(id=1, type="petting-zoo", x=x, y=y, rotation=r)] if "id" in Building.__dataclass_fields__ else [Building(type="petting-zoo", x=x, y=y, rotation=r)]
    if cover:
        for k, (a, b) in enumerate(sorted(touches)):
            p.buildings.append(dataclasses.replace(p.buildings[0], type="size-1", x=a, y=b, rotation=0, **({"id": 10 + k} if "id" in Building.__dataclass_fields__ else {})))
    s = _start(s)
    return apply(s, next(a for a in legal_actions(s) if a.kind == "play_animal" and a.args["card"] == "A341"))


@pytest.mark.parametrize("at_water,cover,gains", [(True, False, [2, 3]), (False, False, [3]), (True, True, [3])])
def test_capybara(at_water, cover, gains):
    s = _capybara(at_water, cover)
    assert sorted(e["n"] for e in s.prompt.args["pending"] if e["kind"] == "gain" and e["res"] == "appeal") == gains


def test_the_card_data_has_the_endgame_effect():
    assert [e["effectType"] for e in data.cards_by_key()["S282"]["effects"]] == ["immediate", "passive", "endgame"]
