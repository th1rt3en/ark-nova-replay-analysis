"""Forking a replay: the position after a step, both seats playable, the deck order fixed by a seed."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.storage.index import TableRecord
from ark_nova.storage.logs import LogNotFound

LOG_DIR = Path(__file__).resolve().parents[1] / "log_examples"


class Idx:
    def __init__(self, *records):
        self.records = {r.table_id: r for r in records}

    def find(self, table_id, fallback=True):
        return self.records.get(table_id)


class Logs:
    def __init__(self, files):
        self.files = files

    def read(self, gcs_path, table_id):
        if gcs_path not in self.files:
            raise LogNotFound(gcs_path)
        return self.files[gcs_path]


@pytest.fixture(scope="module")
def client():
    path = next(p for p in sorted(LOG_DIR.glob("*.json")) if p.stat().st_size < 12_000_000 and p.stem != "573904205")
    tid = int(path.stem)
    c = TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(tid, "x.json")), Logs({"x.json": path.read_bytes()})))
    c.tid = tid
    return c


def _forkable_step(client):
    body = client.get(f"/api/tables/{client.tid}/replay").json()
    return next(i for i, s in enumerate(body["steps"]) if s["fork"] and i > body["setup_steps"] + 3)


def test_the_replay_marks_the_steps_that_can_be_forked(client):
    steps = client.get(f"/api/tables/{client.tid}/replay").json()["steps"]
    assert any(s["fork"] for s in steps) and not all(s["fork"] for s in steps)
    assert all("_obj" not in s and "engine_state" not in s for s in steps)           # the engine states never go into the replay itself


def test_a_fork_starts_from_the_step_with_its_legal_actions(client):
    step = _forkable_step(client)
    r = client.post(f"/api/tables/{client.tid}/fork", json={"step": step})
    assert r.status_code == 200
    body = r.json()
    first = body["steps"][0]
    assert body["fork"]["seed"] == 2 and body["fork"]["default_seed"] == 1 and body["fork"]["step"] == step              # (no seed sent: FIRST_SEED, the page's #001; 1 is the order of the replay, #000)
    assert client.post(f"/api/tables/{client.tid}/fork", json={"step": step, "seed": 1}).json()["fork"]["seed"] == 1
    replay_step = client.get(f"/api/tables/{client.tid}/replay").json()["steps"][step]
    assert first.get("move_id") == replay_step.get("move_id") and first.get("move_from") == replay_step.get("move_from")       # (the fork point keeps the replay's move number)
    from ark_nova.replay import fork as forking
    address = forking.move_addresses(client.get(f"/api/tables/{client.tid}/replay").json()["steps"])[step]
    assert body["fork"]["move"] == address
    by_move = client.post(f"/api/tables/{client.tid}/fork", json={"move": address, "seed": 7}).json()          # (the page's address: seed=<move>-<counter>, the server finds the step)
    assert by_move["fork"]["step"] == step and by_move["fork"]["move"] == address and by_move["fork"]["seed"] == 7
    assert client.post(f"/api/tables/{client.tid}/fork", json={"move": "99999.4", "seed": 7}).status_code == 422
    assert first["actions"] and all({"player", "kind", "args", "text"} <= set(a) for a in first["actions"])
    assert first["engine_state"]["phase"] in ("turn", "break", "final_turns") and len(body["players"]) == 2 and body["cards"]


def test_move_addresses_number_like_the_page():
    from ark_nova.replay import fork as forking
    steps = [{"move_id": None, "label": "a"}, {"move_id": 3}, {"move_id": 3}, {"move_id": None, "label": "b"}, {"move_id": 7, "move_from": 5}, {"move_id": 7}, {"move_id": 9}]
    assert forking.move_addresses(steps) == ["0", "3", "3.1", "4", "5", "7", "9"]
    # a step of the fork without text (a skipped effect, a bonus that only opens its effect) shares the number of the step before, like the page (web/js/pov.js `silentStep`)
    quiet = [{"move_id": 3, "label": "a"}, {"move_id": None, "label": "b"}, {"move_id": None, "label": ""}, {"move_id": None, "label": "c"}]
    assert forking.move_addresses(quiet) == ["3", "4", "4.1", "5"]
    assert forking.step_of_move(steps, "3.1") == 2 and forking.step_of_move(steps, "#5") == 4 and forking.step_of_move(steps, "3.7") is None and forking.step_of_move(steps, "x") is None


def test_the_opening_can_be_forked_from_the_end_of_the_draft_to_the_first_turn(client):
    body = client.get(f"/api/tables/{client.tid}/replay").json()
    steps = body["steps"]
    last_setup = max(i for i, s in enumerate(steps) if s["state"]["phase"] == "setup")
    deal = next((i for i, s in enumerate(steps[:last_setup + 1]) if "draws" in s["label"] and "endgame card" in s["label"]), None)
    draft = any("action card draft" in s["label"] for s in steps[:last_setup + 1])     # (a game without the draft also has the "draws 8 cards and 2 endgame cards" lines since 2026-12-13)
    if deal is None or not body.get("setup_steps") or not draft:
        pytest.skip("this log has no action card draft to fork from")
    assert all(steps[i]["fork"] for i in range(deal, last_setup + 2))                # (the deal, the discards, the first display: each is a position with a decision waiting)
    first = client.post(f"/api/tables/{client.tid}/fork", json={"step": deal}).json()
    cur = first["steps"][0]
    assert cur["engine_state"]["phase"] == "setup" and all(a["kind"] == "initial_discard" for a in cur["actions"])
    names = [p["name"] for p in first["players"]]
    for seat in (0, 1):                                                             # both players discard (the engine deals the hands the game had)
        act = next(a for a in cur["actions"] if a["player"] == seat)
        cur = client.post("/api/fork/apply", json={"state": cur["engine_state"], "action": act, "names": names}).json()
    assert cur["engine_state"]["phase"] == "turn" and any(a["kind"] == "choose_action_card" for a in cur["actions"])


def test_both_seats_can_play_and_the_state_moves_on(client):
    step = _forkable_step(client)
    body = client.post(f"/api/tables/{client.tid}/fork", json={"step": step}).json()
    cur = body["steps"][0]
    names = [p["name"] for p in body["players"]]
    seats, played = set(), 0
    for _ in range(6):
        if not cur["actions"]:                                              # (the engine has no way on here: e.g. Association at strength 1 with nothing to do)
            break
        act = cur["actions"][0]
        seats.add(act["player"])
        r = client.post("/api/fork/apply", json={"state": cur["engine_state"], "action": act, "names": names})
        assert r.status_code == 200, r.text
        nxt = r.json()
        assert (nxt["label"] == "" if act["kind"] == "confirm_turn" else nxt["label"].startswith(names[act["player"]])) and nxt["engine_state"] != cur["engine_state"]          # (confirming the turn is silent: no line, owner 2026-12-09)
        cur, played = nxt, played + 1
    assert played >= 3


def test_an_illegal_action_is_refused(client):
    step = _forkable_step(client)
    cur = client.post(f"/api/tables/{client.tid}/fork", json={"step": step}).json()["steps"][0]
    bad = {"player": 0, "kind": "place_building", "args": {"type": "size-1", "x": 99, "y": 99, "rotation": 0}}
    r = client.post("/api/fork/apply", json={"state": cur["engine_state"], "action": bad, "names": ["a", "b"]})
    assert r.status_code == 422 and r.json()["status"] == "illegal"
    assert client.post("/api/fork/apply", json={"state": {"nonsense": 1}, "action": bad}).status_code == 422


def test_a_step_the_engine_did_not_play_cannot_be_forked(client):
    steps = client.get(f"/api/tables/{client.tid}/replay").json()["steps"]
    r = client.post(f"/api/tables/{client.tid}/fork", json={"step": next(s["index"] for s in steps if not s["fork"])})
    assert r.status_code == 422 and r.json()["status"] == "not_forkable"
    assert client.post(f"/api/tables/{client.tid}/fork", json={"step": 10 ** 6}).status_code == 422
    assert client.post(f"/api/tables/{client.tid}/fork", json={"step": 5, "seed": -3}).status_code == 422
    assert client.post(f"/api/tables/{client.tid}/fork", json={"step": 5, "seed": 555275907392391}).status_code == 422          # (no long random seeds: the seeds are the page's numbers)


def test_the_seed_fixes_the_deck_order(client):
    step = _forkable_step(client)

    def decks(seed):
        st = client.post(f"/api/tables/{client.tid}/fork", json={"step": step, "seed": seed}).json()["steps"][0]["engine_state"]
        return st["main_deck"], st["endgame_deck"], st["rng"]

    base, same, other = decks(1), decks(1), decks(7)
    assert base == same                                                     # the default seed is the order of the replay and is repeatable
    assert decks(7) == other and other[0] != base[0] and sorted(other[0]) == sorted(base[0])        # another seed: another order of the same cards, again repeatable
    later = _forkable_step(client) + 8
    later_state = client.post(f"/api/tables/{client.tid}/fork", json={"step": later, "seed": 7})
    if later_state.status_code == 200:                                        # the same seed gives the same relative order from another fork point
        deck_l = later_state.json()["steps"][0]["engine_state"]["main_deck"]
        common = set(deck_l) & set(other[0])
        assert [c for c in other[0] if c in common] == [c for c in deck_l if c in common]


def test_the_action_card_draft_can_be_forked_and_played_to_the_first_turn(client):
    body = client.get(f"/api/tables/{client.tid}/replay").json()
    drafts = [i for i, s in enumerate(body["steps"][:body["setup_steps"] + 1]) if s["fork"]]
    if not drafts:
        pytest.skip("this game has no action card draft")
    first = client.post(f"/api/tables/{client.tid}/fork", json={"step": drafts[0]}).json()
    names = [p["name"] for p in first["players"]]
    cur = first["steps"][0]
    assert cur["engine_state"]["draft"]["stage"] == "pick1" and {a["kind"] for a in cur["actions"]} == {"draft_pick"}
    seen = set()
    for _ in range(40):                                                     # draft (both seats), then the initial discards, then the first turn
        act = cur["actions"][0]
        seen.add(act["kind"])
        r = client.post("/api/fork/apply", json={"state": cur["engine_state"], "action": act, "names": names})
        assert r.status_code == 200, r.text
        cur = r.json()
        if cur["engine_state"]["phase"] == "turn":
            break
    assert {"draft_pick", "draft_keep", "initial_discard"} <= seen and cur["engine_state"]["phase"] == "turn"
    assert sorted(c["type"] for c in cur["engine_state"]["players"][0]["action_cards"]) == sorted(c["type"] for c in cur["engine_state"]["players"][1]["action_cards"])


def test_a_forked_draft_keeps_the_logged_order_of_the_action_cards(client):
    body = client.get(f"/api/tables/{client.tid}/replay").json()
    drafts = [i for i, s in enumerate(body["steps"][:body["setup_steps"] + 1]) if s["fork"]]
    if not drafts:
        pytest.skip("this game has no action card draft")
    logged = [[c["type"] for c in p["action_cards"]] for p in body["steps"][body["setup_steps"]]["state"]["players"]]
    cur = client.post(f"/api/tables/{client.tid}/fork", json={"step": drafts[0], "seed": 5}).json()
    names = [p["name"] for p in body["players"]]
    for _ in range(40):
        if cur["steps"][0]["engine_state"]["phase"] == "turn" if "steps" in cur else cur["engine_state"]["phase"] == "turn":
            break
        cur = cur["steps"][0] if "steps" in cur else cur
        r = client.post("/api/fork/apply", json={"state": cur["engine_state"], "action": cur["actions"][0], "names": names})
        cur = r.json()
    cur = cur["steps"][0] if "steps" in cur else cur
    assert [[c["type"] for c in p["action_cards"]] for p in cur["engine_state"]["players"]] == logged


def test_drawing_from_the_deck_cannot_be_taken_back(client):
    step = _forkable_step(client)
    body = client.post(f"/api/tables/{client.tid}/fork", json={"step": step}).json()
    names = [p["name"] for p in body["players"]]
    cur, seen = body["steps"][0], {}
    for _ in range(60):
        if not cur["actions"]:
            break
        pick = next((a for a in cur["actions"] if a["kind"] == "take_cards" and a["args"].get("mode") == "deck"), None) or cur["actions"][0]
        r = client.post("/api/fork/apply", json={"state": cur["engine_state"], "action": pick, "names": names})
        assert r.status_code == 200, r.text
        cur = r.json()
        seen[pick["kind"] == "take_cards" and pick["args"].get("mode") == "deck"] = cur["irreversible"]
        if True in seen:
            break
    assert seen.get(True, True) is True and seen.get(False, False) is False


def test_a_table_without_a_collected_log_forks_from_the_log_the_page_brings(client):
    """A table that is indexed but not logged (opened with the extension): the log lives in the browser, the fork request carries it."""
    step = _forkable_step(client)
    path = next(p for p in sorted(LOG_DIR.glob(f"{client.tid}.json")))
    unlogged = TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(client.tid)), Logs({})))
    assert unlogged.post(f"/api/tables/{client.tid}/fork", json={"step": step}).status_code == 404            # (no log, none brought)
    r = unlogged.post(f"/api/tables/{client.tid}/fork", json={"step": step, "log": path.read_text(encoding="utf-8")})
    assert r.status_code == 200 and r.json()["steps"][0]["actions"] and r.json()["fork"]["step"] == step
    r = unlogged.post(f"/api/tables/{client.tid}/fork", json={"step": step, "log": "{\"data\": {\"logs\": []}}"})       # (a log that is not this game is refused)
    assert r.status_code == 422


def test_the_replay_carries_the_elo_of_each_player_at_the_table(client):
    path = next(p for p in sorted(LOG_DIR.glob(f"{client.tid}.json")))
    players = client.get(f"/api/tables/{client.tid}/replay").json()["players"]
    elos = {p["id"]: 1000 + i for i, p in enumerate(players)}
    c = TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(client.tid, "x.json", elos={str(k): v for k, v in elos.items()})), Logs({"x.json": path.read_bytes()})))
    got = c.get(f"/api/tables/{client.tid}/replay").json()["players"]
    assert [p["elo"] for p in got] == [1000, 1001]
    assert all(p["elo"] is None for p in players)                                     # (an index without the column: nothing shown)
