"""Full-throated (A411 Grizzly Bear, ...): in a game played in the page (`confirm_turns`) the worker is a button of its own (`gain_worker`), so the player chooses when to
hire it (a worker can pay a map reward); a replay hires it as the animal is played, as BGA's log shows (owner 2026-12-10)."""
from ark_nova.engine import animal_abilities, bonuses
from ark_nova.engine.actions import Action
from ark_nova.engine.game import new_game
from ark_nova.live import bgalog

KEY = "A411"


def _game(confirm):
    return new_game({"game_mode": "random-mirrored", "marine_worlds_flag": False, "confirm_turns": confirm}, ["1", "2"], 1)


def _supply(st, seat=0):
    return len(bonuses.worker_tokens(st.players[seat], "supply_"))


def test_played_in_the_page_the_worker_is_an_effect_and_nothing_is_hired_yet():
    st = _game(True)
    before = _supply(st)
    out = animal_abilities.effects_for(st, 0, KEY, "Full-throated", None)
    assert out == [{"kind": "gain_worker", "source": KEY, "optional": False}]
    assert _supply(st) == before


def test_the_effect_is_the_reputation_workers_button():          # (resolved by the same `gain_worker` branch of bonuses.resolve: hire_worker)
    st = _game(True)
    before = _supply(st)
    from ark_nova.engine.state import Prompt
    e = animal_abilities.effects_for(st, 0, KEY, "Full-throated", None)[0]
    st.prompt = Prompt("effects", 0, {"pending": [e]})
    acts = bonuses.legal(st, e, 0, 0)
    assert [a.args for a in acts] == [{"index": 0, "apply": "gain_worker"}]
    assert _supply(st) == before


def test_no_worker_left_no_effect():
    st = _game(True)
    for t in bonuses.worker_tokens(st.players[0], "supply_"):
        t.location = "reserve"
    assert animal_abilities.effects_for(st, 0, KEY, "Full-throated", None) == []


def test_a_replay_hires_the_worker_at_once():
    st = _game(False)
    before = _supply(st)
    assert animal_abilities.effects_for(st, 0, KEY, "Full-throated", None) == []
    assert _supply(st) == before - 1


def test_the_log_line_names_full_throated():
    import copy
    from ark_nova.engine.state import Prompt
    st = _game(True)
    e = animal_abilities.effects_for(st, 0, KEY, "Full-throated", None)[0]
    st.prompt = Prompt("effects", 0, {"pending": [e]})
    new = copy.deepcopy(st)
    bonuses.hire_worker(new, 0)
    t = bgalog.texts(st, Action(0, "choose_effect", {"index": 0, "apply": "gain_worker"}), new, ["P1", "P2"])
    assert "P1 gains a new Association worker (Full-throated)" in t["full"], t["full"]
