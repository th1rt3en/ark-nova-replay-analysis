"""A fork's discard pile: the cards in it at the fork point get one fixed order from the seed (`replay/fork.py` `fix_discard`), Scavenging takes the top of it without
shuffling, cards discarded later go to random places of it (`engine/cards.py` `settle_discard`), an empty draw pile gets it in that order. Outside a fork (replays, sandbox,
live games) the pile is shuffled before every Scavenging, exactly as before."""
from pathlib import Path
from types import SimpleNamespace

from ark_nova.engine import animal_abilities
from ark_nova.engine.cards import ensure_main_deck, peek_main_deck, take_discard
from ark_nova.engine.rng import Rng
from ark_nova.engine.state import GameState
from ark_nova.replay.fork import fix_discard, reorder_decks

OLD = [f"A{400 + i}" for i in range(12)]          # the pile at the fork point
NEW = [f"S{200 + i}" for i in range(6)]           # discarded in the fork


def pile(order, discard=None, deck=None, rng=12345):
    return SimpleNamespace(main_discard=list(discard if discard is not None else OLD), discard_order=order, main_deck=list(deck or []), rng=rng)


def forked(seed=777, **kw):
    st = pile(None, **kw)
    fix_discard(st, seed)
    return st


def test_the_order_of_the_fork_point_depends_only_on_the_seed_and_the_cards():
    a, b, c = forked(5), forked(5, discard=list(reversed(OLD))), forked(6)
    assert sorted(a.discard_order) == sorted(OLD)
    assert a.discard_order == b.discard_order                     # (the order the log had the pile in does not matter)
    assert a.discard_order != c.discard_order                     # (another seed, another order)


def test_scavenging_takes_the_top_of_the_fixed_order():
    st = forked()
    top = st.discard_order[:3]
    assert take_discard(st, 3) == top
    assert st.discard_order == forked().discard_order[3:]
    assert sorted(st.main_discard) == sorted(set(OLD) - set(top))


def test_new_discards_go_to_random_places_but_the_old_cards_keep_their_order():
    orders, positions = forked().discard_order, set()
    for r in range(40):                                           # (other moves before the Scavenging: another random state)
        st = forked(rng=r)
        st.main_discard += NEW
        drawn = take_discard(st, len(OLD) + len(NEW))
        assert [c for c in drawn if c in OLD] == orders           # A before B at the fork point: A always comes up first
        positions.add(drawn.index(NEW[0]))
    assert len(positions) > 5                                     # (a new card can lie anywhere: top, middle, bottom)


def test_the_cards_not_kept_go_back_to_random_places():
    st = forked(rng=3)
    drawn = take_discard(st, 3)
    st.main_discard += drawn[1:]                                  # (keep one, discard the rest)
    rest = take_discard(st, len(st.main_discard))
    assert [c for c in rest if c in OLD and c not in drawn] == [c for c in forked().discard_order[3:]]
    assert sorted(rest) == sorted(set(OLD) - {drawn[0]})


def test_a_card_taken_out_of_the_pile_otherwise_leaves_the_order():
    st = forked()
    gone = st.discard_order[0]
    st.main_discard.remove(gone)                                  # (Horse Whisperer takes a Petting Zoo animal out of the pile)
    assert take_discard(st, 1) == [forked().discard_order[1]]


def test_an_empty_draw_pile_gets_the_discard_pile_in_its_order_and_peek_agrees():
    st = forked(deck=["F001"], rng=9)
    st.main_discard += NEW
    seen = peek_main_deck(st, 10)
    ensure_main_deck(st, 10)
    assert st.main_deck[:10] == seen and st.main_deck[0] == "F001"
    assert [c for c in st.main_deck if c in OLD] == forked().discard_order
    assert st.main_discard == [] and st.discard_order == []


def test_outside_a_fork_the_pile_is_shuffled_as_before():
    st = pile(None, rng=4242)
    old = list(st.main_discard)
    rng = Rng(4242)
    rng.shuffle(old)                                              # (the engine before: shuffle the pile in place, take the top)
    assert take_discard(st, 3) == old[:3]
    assert st.main_discard == old[3:] and st.rng == rng.state and st.discard_order is None


def test_a_fork_of_a_replay_has_the_order_and_scavenging_follows_it():
    from fastapi.testclient import TestClient
    from ark_nova.api.main import create_app
    from ark_nova.config import Settings
    from ark_nova.storage.index import TableRecord
    path = next(p for p in sorted((Path(__file__).resolve().parents[1] / "log_examples").glob("*.json")) if p.stat().st_size < 12_000_000 and p.stem != "573904205")
    tid = int(path.stem)
    raw = path.read_bytes()
    idx = SimpleNamespace(find=lambda t: TableRecord(tid, "x.json") if t == tid else None)
    logs = SimpleNamespace(read=lambda gcs_path, table_id: raw)
    c = TestClient(create_app(Settings(cache_dir="off"), idx, logs))
    steps = c.get(f"/api/tables/{tid}/replay").json()["steps"]
    step = max(i for i, s in enumerate(steps) if s["fork"] and len(s["state"]["main_discard"]) >= 4)
    a = c.post(f"/api/tables/{tid}/fork", json={"step": step, "seed": 4711}).json()["steps"][0]
    b = c.post(f"/api/tables/{tid}/fork", json={"step": step, "seed": 4711}).json()["steps"][0]
    st = GameState.from_dict(a["engine_state"])
    assert st.discard_order and sorted(st.discard_order) == sorted(st.main_discard)
    assert GameState.from_dict(b["engine_state"]).discard_order == st.discard_order      # (Fork again with this seed: the same order)
    assert "discard_order" not in a["state"]                                               # (the view of the step does not show it)
    top = st.discard_order[:2]
    effects = animal_abilities.activate(st, 0, "A401", "Scavenging", 2)
    assert "cards" not in effects[0]                                                      # (a fork draws them with the effect's reveal move, engine/effects.py `SHOWN_FIRST`)
    assert animal_abilities.take_discard(st, 2) == top
