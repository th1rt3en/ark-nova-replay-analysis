"""The recorder (engine/recorder.py): boards saved while one action is applied, for the fork / sandbox log lines. It must never change what the engine does."""
import json
from pathlib import Path

import pytest

from ark_nova.engine import recorder
from ark_nova.engine.game import apply, legal_actions
from ark_nova.engine.state import GameState
from ark_nova.parser import parse_log
from ark_nova.replay.builder import build_replay
from ark_nova.replay.config import game_from_log
from ark_nova.replay.engine_replay import build_engine_replay

LOG = Path(__file__).resolve().parents[1] / "log_examples" / "714192218.json"


@pytest.fixture(scope="module")
def states():
    if not LOG.exists():
        pytest.skip("log not available")
    parsed = parse_log(str(LOG))
    setup, cfg, seed = game_from_log(parsed)
    replay = build_replay(parsed, setup, cfg, seed)
    eng = build_engine_replay(parsed, replay, {pid: i for i, pid in enumerate(setup.seats)})
    out = []
    for res in eng.report.results.values():
        out += [st for _, _, st, _, _ in res.trace if isinstance(st, GameState)]
    out = [s for s in out if s.prompt is not None]
    if not out:
        pytest.skip("no engine states for this log")
    return out[::max(1, len(out) // 120)]


def test_off_by_default():
    assert recorder._current.get() is None
    recorder.mark(object(), "x")                                     # (no recording: nothing happens)


def test_recording_changes_nothing(states):
    n = 0
    for s in states:
        for a in legal_actions(s)[:6]:
            try:
                plain = apply(s, a)
            except Exception:                                        # noqa: BLE001 (an action the engine refuses: refused the same way below)
                with pytest.raises(Exception):
                    with recorder.recording():
                        apply(s, a)
                continue
            with recorder.recording() as rec:
                new = apply(s, a)
            assert json.dumps(new.to_dict(), sort_keys=True, default=str) == json.dumps(plain.to_dict(), sort_keys=True, default=str)
            for _, snap in rec.marks:
                assert isinstance(snap, GameState) and snap is not new
            n += 1
    assert n > 50


def test_sponsor_break_marks_each_change(states):
    found = 0
    for s in states:
        for a in legal_actions(s):
            if a.kind != "sponsor_break":
                continue
            with recorder.recording() as rec:
                new = apply(s, a)
            tags = [t for t, _ in rec.marks]
            assert tags[0] == "break" and "gain" in tags, tags          # (the token first, then the money: BGA's order)
            b = rec.marks[0][1]
            p = a.player
            assert b.break_position > s.break_position and b.players[p].money == s.players[p].money
            paid = [k for k, (t, snap) in enumerate(rec.marks) if t == "gain" and snap.players[p].money > s.players[p].money]
            assert paid, tags                                        # (an X token for reaching the end of the track may come first: a gain of its own)
            if "card_back" in tags:                                  # (the turn ends: a variant with side actions keeps it open)
                c = rec.marks[tags.index("card_back")][1]
                assert c.players[p].action_cards[0].type == "sponsors"
            found += 1
    if not found:
        pytest.skip("no Sponsors break in the first positions of this log")


def test_a_building_and_x_tokens_for_strength_have_marks_of_their_own(states):
    built = spent = 0
    for s in states:
        for a in legal_actions(s):
            if a.kind == "place_building" and built < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "build"]
                assert marks and len(marks[0].players[a.player].buildings) == len(s.players[a.player].buildings) + 1          # (the building is on the map in that board)
                built += 1
            elif a.kind == "choose_action_card" and a.args.get("spend") and spent < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "xspend"]
                assert marks and marks[0].players[a.player].x_tokens == s.players[a.player].x_tokens - a.args["spend"]
                spent += 1
    assert built


def test_a_sponsor_a_skipped_turn_and_an_upgrade_have_marks_of_their_own(states):
    played = skipped = upgraded = 0
    for s in states:
        for a in legal_actions(s):
            p = s.players[a.player]
            if a.kind == "play_sponsor" and played < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "sponsor"]
                assert marks and a.args["card"] in marks[0].players[a.player].sponsors            # (the sponsor is in the zoo in that board)
                if a.args.get("from_display"):
                    assert marks[0].players[a.player].money == p.money - (s.display.index(a.args["card"]) + 1)          # (the price is paid, the sponsor's own gains not yet)
                played += 1
            elif a.kind == "skip_action" and not a.args.get("repeat") and skipped < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "gain"]
                assert marks and marks[0].players[a.player].x_tokens == min(5, p.x_tokens + 1)
                skipped += 1
            elif a.kind == "choose_effect" and isinstance(a.args.get("upgrade"), str) and upgraded < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "upgrade"]
                assert marks and next(c for c in marks[0].players[a.player].action_cards if c.type == a.args["upgrade"]).level == 2
                upgraded += 1
    assert played and skipped


def test_an_animal_and_a_card_from_the_display_have_marks_of_their_own(states):
    played = taken = 0
    for s in states:
        for a in legal_actions(s):
            p = s.players[a.player]
            if a.kind == "play_animal" and played < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "animal"]
                assert marks and a.args["card"] in marks[0].players[a.player].animals                  # (the animal is in the zoo in that board, its price paid)
                assert marks[0].players[a.player].money <= p.money                                         # (the price is paid, the animal's own money not yet)
                played += 1
            elif a.kind == "take_cards" and a.args.get("mode") in ("snap", "range") and taken < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "take"]
                assert marks and a.args["card"] in marks[0].players[a.player].hand and a.args["card"] not in marks[0].display
                taken += 1
    assert played and taken


def test_cards_drawn_from_the_deck_and_discarded_have_marks_of_their_own(states):
    drawn = discarded = 0
    for s in states:
        for a in legal_actions(s):
            p = s.players[a.player]
            if a.kind == "take_cards" and a.args.get("mode") == "deck" and drawn < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "take"]
                assert marks and len(marks[0].players[a.player].hand) > len(p.hand)                       # (the drawn cards are in the hand in that board)
                drawn += 1
            elif a.kind == "discard_cards" and s.prompt is not None and s.prompt.kind == "cards_discard" and discarded < 5:
                with recorder.recording() as rec:
                    apply(s, a)
                marks = [snap for t, snap in rec.marks if t == "discard"]
                assert marks and all(c not in marks[0].players[a.player].hand or p.hand.count(c) > 1 for c in a.args["cards"])
                discarded += 1
    assert drawn
