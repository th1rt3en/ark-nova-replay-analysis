"""The Explorer's payment (S262): a game played in the page takes it with a click (one effect: appeal and money), a replay of a BGA log pays it at once."""
from collections import Counter

from ark_nova.engine import effects, game
from ark_nova.engine.actions import Action
from ark_nova.engine.game import apply, legal_actions
from ark_nova.engine.state import Phase, Prompt
from ark_nova.replay.options import step_options

ICONS = Counter({"Bird": 1, "Africa": 1})            # two icons that have just come into a zoo that had neither


def _state(confirm, monkeypatch):
    s = game.new_game({"confirm_turns": confirm}, ["a", "b"], 3)
    s.phase = Phase.TURN
    s.players[0].sponsors = ["S262"]
    s.players[0].appeal, s.players[0].money = 10, 20
    monkeypatch.setattr(effects, "icon_counts", lambda state, seat: Counter(ICONS))
    return s


def test_a_played_game_offers_the_payment_as_one_effect(monkeypatch):
    s = _state(True, monkeypatch)
    pending = effects.fire_icon_counter(s, 0, Counter(ICONS), "A001")
    (e,) = [x for x in pending if x.get("source") == "S262"]
    assert e["kind"] == "gain" and e["res"] == "appeal" and e["n"] == 2 and e["also"] == {"money": 4} and not e["optional"] and e["player"] == 0
    assert (s.players[0].appeal, s.players[0].money) == (10, 20)                       # nothing is paid before the click
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [e], "resume": {"kind": "end", "seat": 0}})
    act = Action(0, "choose_effect", {"index": 0, "apply": "gain", "res": "appeal"})
    assert act in legal_actions(s)
    s = apply(s, act)
    assert (s.players[0].appeal, s.players[0].money) == (12, 24)


def test_a_replay_pays_it_at_once(monkeypatch):
    s = _state(False, monkeypatch)
    pending = effects.fire_icon_counter(s, 0, Counter(ICONS), "A001")
    assert not [x for x in pending if x.get("source") == "S262"]
    assert (s.players[0].appeal, s.players[0].money) == (12, 24)


def test_the_page_gets_the_money_of_the_payment(monkeypatch):
    s = _state(True, monkeypatch)
    pending = effects.fire_icon_counter(s, 0, Counter(ICONS), "A001")
    (e,) = [x for x in pending if x.get("source") == "S262"]
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [e], "resume": {"kind": "end", "seat": 0}})
    (entry,) = [x for x in step_options(s, 0)["effects"] if x.get("source") == "S262"]
    assert entry["res"] == "appeal" and entry["n"] == 2 and entry["also"] == {"money": 4}          # (the button shows appeal | money: action-bar.js effectButton)
