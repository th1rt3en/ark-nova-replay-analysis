"""Work package T8 (docs/tournament_revamp_plan.md, custom_rulesets_plan items 1 and 3): the ruleset of a game and its first flags, `upgrade_order` (the upgrades that
must come first, in order) and `no_upgrade` (cards that cannot be upgraded). Every source of an upgrade is the pending effect `upgrade` / `threshold2` and asks
`bonuses.upgradable`, so the tests drive that effect directly for every card, then play seeded random games with the rules on."""
import random

import pytest

from ark_nova.engine import bonuses, effects as fx, ruleset
from ark_nova.engine.actions import Action
from ark_nova.engine.game import apply, legal_actions, new_game
from ark_nova.engine.state import Phase

HIDDEN = ("undo_last", "restart_turn")


def test_the_linter():
    assert ruleset.normalize(None) == {} and ruleset.normalize({}) == {} and ruleset.normalize({"upgrade_order": [], "no_upgrade": None}) == {}
    assert ruleset.normalize({"upgrade_order": ["Build"], "no_upgrade": ["sponsors"]}) == {"upgrade_order": ["build"], "no_upgrade": ["sponsors"]}
    for bad in ({"upgrade_order": ["build", "build"]}, {"upgrade_order": ["zoo"]}, {"forced": ["build"]}, {"upgrade_order": "build"},
                {"upgrade_order": ["build"], "no_upgrade": ["build"]}, ["build"]):
        with pytest.raises(ruleset.RulesetError):
            ruleset.normalize(bad)
    assert ruleset.ruleset_id({}) == "" and ruleset.ruleset_id({"upgrade_order": ["build"]}).startswith("R")
    assert ruleset.ruleset_id({"upgrade_order": ["build"]}) != ruleset.ruleset_id({"upgrade_order": ["animals"]})
    assert ruleset.describe({"upgrade_order": ["build", "animals"], "no_upgrade": ["cards"]}) == ["Upgrades: Build, then Animals, before any other.", "Cannot be upgraded: Cards."]


def _state(rules=None):
    return new_game({"game_mode": "random-mirrored", "marine_worlds_flag": True, **({"rules": rules} if rules is not None else {})}, ["1", "2"], 7)


def _choices(st, kind="upgrade"):
    """What the player of seat 0 may pick for a pending upgrade effect of this kind (every source of an upgrade is one)."""
    e = {"kind": kind, "player": 0, "optional": False}
    return sorted(a.args["upgrade"] for a in bonuses.legal(st, e, 0, 0) if "upgrade" in a.args)


def _upgrade(st, t):
    next(c for c in st.players[0].action_cards if c.type == t).level = 2


def test_no_rules_change_nothing():
    st = _state()
    assert st.config.rules == {} and _choices(st) == sorted(ruleset.ACTION_CARDS) and _choices(st, "threshold2") == sorted(ruleset.ACTION_CARDS)


@pytest.mark.parametrize("card", ruleset.ACTION_CARDS)
def test_any_card_can_be_the_forced_first_upgrade(card):
    st = _state({"upgrade_order": [card]})
    assert _choices(st) == [card] and _choices(st, "threshold2") == [card]
    _upgrade(st, card)
    assert _choices(st) == sorted(set(ruleset.ACTION_CARDS) - {card})              # (the order is done: every other card is free again)


def test_a_list_of_two_and_the_forbidden_cards():
    st = _state({"upgrade_order": ["build", "animals"], "no_upgrade": ["sponsors"]})
    assert _choices(st) == ["build"]
    _upgrade(st, "build")
    assert _choices(st) == ["animals"]
    _upgrade(st, "animals")
    assert _choices(st) == ["association", "cards"]
    _upgrade(st, "cards"), _upgrade(st, "association")
    assert _choices(st) == [] and bonuses.upgradable(st.players[0], st.config.rules) == []
    skip = bonuses.legal(st, {"kind": "upgrade", "player": 0, "optional": False}, 0, 0)
    assert [a.kind for a in skip] == ["skip_effect"]                              # (nothing the rules allow: the effect is skipped, as with every card upgraded)


def test_a_card_the_order_does_not_allow_is_refused():
    st = _state({"upgrade_order": ["build"]})
    e = {"kind": "upgrade", "player": 0, "optional": False}
    with pytest.raises(fx.IllegalEffect):
        bonuses.resolve(st, Action(0, "choose_effect", {"index": 0, "upgrade": "animals"}), e, 0)
    assert next(c for c in st.players[0].action_cards if c.type == "animals").level == 1


def _play(seed, rules):
    """A seeded random game with the rules: -> the order in which each seat upgraded its cards."""
    st = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": True, "rules": rules}, ["1", "2"], seed)
    rnd = [random.Random(seed), random.Random(seed + 1)]
    order = [[], []]
    for _ in range(4000):
        if st.phase is Phase.OVER:
            break
        acts = [a for a in legal_actions(st) if a.kind not in HIDDEN]
        seat = min(a.player for a in acts)
        mine = [a for a in acts if a.player == seat]
        before = [{c.type: c.level for c in p.action_cards} for p in st.players]
        st = apply(st, mine[0] if len(mine) == 1 else mine[rnd[seat].randrange(len(mine))])
        for s in (0, 1):
            order[s] += [c.type for c in st.players[s].action_cards if c.level == 2 and before[s][c.type] < 2]
    assert st.phase is Phase.OVER, "the game did not end"
    return order


@pytest.mark.parametrize("seed", [3, 17, 41])
def test_random_games_keep_the_order(seed):
    rules = {"upgrade_order": ["build", "animals"], "no_upgrade": ["sponsors"]}
    order = _play(seed, rules)
    for o in order:
        assert o[:2] == ["build", "animals"][:len(o[:2])] and "sponsors" not in o, o
    assert any(order), "no upgrade in the game: choose another seed"


def test_a_tournament_game_plays_by_the_tournament_rules():
    from test_tournament_structure import Cup, _ok
    w = Cup()
    tid = w.tournament(rules={"upgrade_order": ["build"]})
    assert w.admin.post("/api/tournaments", json={"name": "Bad", "settings": {"rules": {"upgrade_order": ["build"], "no_upgrade": ["build"]}}}).json()["status"] == "bad_settings"
    m = _ok(w.admin.post(f"/api/tournaments/{tid}/matches", json={"a": "Alice", "b": "Bobby"}))
    _ok(w.alice.post(f"/api/matches/{m['id']}/ready", json={}))
    gid = _ok(w.bob.post(f"/api/matches/{m['id']}/ready", json={}))["game_id"]
    cfg = w.keeper.state(gid)["config"]
    assert cfg["options"]["rules"] == {"upgrade_order": ["build"]}
    st = w.service._state(gid) if hasattr(w.service, "_state") else None
    if st is not None:
        assert st.config.rules == {"upgrade_order": ["build"]}
    info = w.alice.get(f"/api/games/{gid}").json()
    assert info.get("rules") == ["Upgrades: Build first."]
