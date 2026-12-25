"""Hire Association (Association action card, variant 2): a worker is hired instead of supporting a project on side I only; side II lowers a task's strength with extra workers."""
from ark_nova.engine import association, bonuses
from ark_nova.engine.state import Prompt
from test_engine_turn import _build_state


def _tasks(level, page, done=()):
    st = _build_state()
    seat = st.active_player
    p = st.players[seat]
    bonuses.hire_worker(st, seat)
    p.money = 50
    st.config.confirm_turns = page
    args = {"level": level, "strength": 7, "left": 5, "done": list(done), "variant": 2, "donated": False}
    st.prompt = Prompt(kind="association_tasks", player=seat, args=args)
    return [(a.kind, a.args.get("task")) for a in association.task_actions(st, p, args)]


def test_side_one_hires_a_worker():
    assert ("association_task", "hire") in _tasks(1, True)


def test_side_two_hires_nobody_and_the_donation_is_offered_once_no_task_is_left():
    got = _tasks(2, True, done=("reputation", "partner", "university"))
    assert got == [("donate", None), ("finish_association", None)]


def test_a_replay_still_follows_its_log():
    assert ("association_task", "hire") in _tasks(2, False)
