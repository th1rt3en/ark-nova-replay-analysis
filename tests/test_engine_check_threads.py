"""The API runs the engine in worker threads (`run_in_threadpool`): two tables can be inside `legal_actions` at the same time. The depth counters of the two checks
inside it (`_has_moves`: does an action card leave a move; `animals_stopped`: the moves refused while an Animals action cannot play an animal) were module-wide,
so while one table was inside a check, the check of every other table was skipped: an action card without a move was offered, and a deck draw that the
"Action stopped" rule refuses was legal (Marine Worlds browser audit, 2026-12-15). Each test holds one table inside the check in a second thread and asks
the legal moves of another table meanwhile: they must be the same as when it is asked alone."""
import threading

from ark_nova.engine import game
from ark_nova.engine.actions import Action
from ark_nova.engine.game import apply, legal_actions, new_game
from ark_nova.engine.state import Phase


def _no_animal_to_play():
    """Live-play rules, no animal in hand or on the display: the Animals card is not offered (tests/test_animal_abilities.py)."""
    st = new_game({"game_mode": "random-mirrored", "marine_worlds_flag": True, "strict_actions": True}, ["1", "2"], 4242)
    while st.phase is not Phase.TURN:
        st = apply(st, legal_actions(st)[0])
    p = st.players[st.active_player]
    p.hand = [k for k in p.hand if not k.startswith("A")]
    card = next(c for c in p.action_cards if c.type == "animals")
    card.level, card.variant = 2, 1
    p.x_tokens = 5
    st.display = [k if k and not k.startswith("A") else None for k in st.display]
    return st


def _held_inside(monkeypatch, module, name, run):
    """Run `run` in a second thread and stop it the first time it calls `module.name` (that is: inside the check); returns a function that lets it go on."""
    real = getattr(module, name)
    inside, go_on, holder = threading.Event(), threading.Event(), {}

    def held(*args, **kwargs):
        if threading.current_thread() is holder["thread"] and not inside.is_set():
            inside.set()
            assert go_on.wait(20)
        return real(*args, **kwargs)

    monkeypatch.setattr(module, name, held)
    holder["thread"] = threading.Thread(target=run, daemon=True)
    holder["thread"].start()
    assert inside.wait(20), "the other table never reached the check"

    def release():
        go_on.set()
        holder["thread"].join(20)
    return release


def _kinds(acts):
    return sorted((a.player, a.kind, sorted((k, str(v)) for k, v in a.args.items())) for a in acts)


def test_an_action_card_check_of_another_table_does_not_switch_this_one_off(monkeypatch):
    here, other = _no_animal_to_play(), _no_animal_to_play()
    alone = legal_actions(here)
    assert not any(a.kind == "choose_action_card" and a.args.get("type") == "animals" for a in alone)
    release = _held_inside(monkeypatch, game, "_has_moves_inner", lambda: legal_actions(other))
    try:
        meanwhile = legal_actions(here)
    finally:
        release()
    assert _kinds(meanwhile) == _kinds(alone)


def test_the_action_stopped_check_of_another_table_does_not_switch_this_one_off(monkeypatch):
    from tests.test_animal_abilities import _must_play_state
    s = apply(_must_play_state(10), Action(0, "choose_action_card", {"type": "animals", "spend": 0}))          # (no animal can be played: the deck draw is refused)
    alone = legal_actions(s)
    assert not any(a.kind == "take_cards" and a.args.get("mode") == "deck" for a in alone)
    release = _held_inside(monkeypatch, game.turns, "irreversible", lambda: legal_actions(s))
    try:
        meanwhile = legal_actions(s)
    finally:
        release()
    assert _kinds(meanwhile) == _kinds(alone)
