"""A move of a fork / the sandbox with several log lines comes with a board per line (`sub_steps`), like the replay's steps (replay/fork.py `add_sub_steps`)."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.storage.index import TableRecord

LOG = Path(__file__).resolve().parents[1] / "log_examples" / "714192218.json"


class Idx:
    def __init__(self, rec):
        self.rec = rec

    def find(self, table_id, fallback=True):
        return self.rec if table_id == self.rec.table_id else None


class Logs:
    def __init__(self, data):
        self.data = data

    def read(self, gcs_path, table_id):
        return self.data


@pytest.fixture(scope="module")
def client():
    if not LOG.exists():
        pytest.skip("log not available")
    return TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(714192218, "x.json")), Logs(LOG.read_bytes())))


def _fork(client, move):
    r = client.post("/api/tables/714192218/fork", json={"move": move, "seed": 2})
    assert r.status_code == 200, r.text
    return r.json()["steps"][0]


def _play(client, step, kind):
    a = next(x for x in step["actions"] if x["kind"] == kind)
    r = client.post("/api/fork/apply", json={"state": step["engine_state"], "action": {k: a[k] for k in ("player", "kind", "args")}, "names": ["A", "B"]})
    assert r.status_code == 200, r.text
    return a["player"], r.json()


def test_a_sponsor_break_has_a_board_per_line(client):
    start = _fork(client, "77")
    seat, step = _play(client, start, "sponsor_break")
    lines = step["label"].split("\n")
    assert len(lines) == 3 and "advances the break" in lines[0] and "gains" in lines[1]
    subs = step["sub_steps"]
    assert [s["label"] for s in subs] == lines[:2] and step["sub_label"] == lines[2]
    before, broke, paid, end = start["state"], subs[0]["state"], subs[1]["state"], step["state"]
    assert broke["break_position"] > before["break_position"]
    assert broke["players"][seat]["money"] == before["players"][seat]["money"]                 # (the token first: no money yet)
    assert paid["players"][seat]["money"] > broke["players"][seat]["money"] == before["players"][seat]["money"]
    assert paid["break_position"] == broke["break_position"] == end["break_position"]
    assert end["players"][seat]["money"] == paid["players"][seat]["money"]


def test_a_move_of_one_line_has_no_sub_steps(client):
    start = _fork(client, "77")
    seat, step = _play(client, start, "sponsor_break")
    nxt = next(a for a in step["actions"] if a["kind"] == "confirm_turn")          # (a fork waits for the Confirm of the turn before the next player's move)
    r = client.post("/api/fork/apply", json={"state": step["engine_state"], "action": {k: nxt[k] for k in ("player", "kind", "args")}, "names": ["A", "B"]})
    body = r.json()
    if "\n" not in body["label"]:
        assert "sub_steps" not in body and "sub_label" not in body
    else:
        assert len(body["sub_steps"]) == len([x for x in body["label"].split("\n") if x.strip()]) - 1


def test_an_exported_fork_keeps_a_board_per_line_and_forks_again_from_moves_only():
    from ark_nova.replay.fork import move_addresses
    from ark_nova.storage.forks import MemoryForkStore
    if not LOG.exists():
        pytest.skip("log not available")
    c = TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(714192218, "x.json")), Logs(LOG.read_bytes()), fork_store=MemoryForkStore()))
    fk = c.post("/api/tables/714192218/fork", json={"move": "77", "seed": 2}).json()
    start = fk["steps"][0]
    seat, step = _play(c, start, "sponsor_break")
    act = {k: v for k, v in next(x for x in start["actions"] if x["kind"] == "sponsor_break").items() if k in ("player", "kind", "args")}
    nxt = {k: v for k, v in next(x for x in step["actions"] if x["kind"] == "confirm_turn").items() if k in ("player", "kind", "args")}
    r = c.post("/api/tables/714192218/forks", json={"start_state": start["engine_state"], "actions": [act, nxt], "players": [{"id": p["id"], "name": p["name"], "color": p["color"]} for p in fk["players"]],
                                                      "origin": {"step": fk["fork"]["step"], "seed": 2, "label": fk["fork"]["label"]}})
    assert r.status_code == 200, r.text
    body = c.get(f"/api/tables/714192218/forks/{r.json()['id']}/replay").json()
    at = fk["fork"]["step"]
    mine = body["steps"][at + 1:]
    assert [bool(s.get("sub")) for s in mine[:3]] == [True, True, False]                    # (two lines with their boards, then the move's own step)
    assert [s["label"].split(" ", 1)[1] for s in mine[:3]] == [x.split(" ", 1)[1] for x in step["label"].split("\n")]          # (the same lines; the page names the players A and B here)
    assert [s["state"]["players"][seat]["money"] for s in mine[:2]] == [s["state"]["players"][seat]["money"] for s in step["sub_steps"]]
    addr = move_addresses(body["steps"])
    assert addr[at + 2] == addr[at + 1] + ".1" and addr[at + 3] == addr[at + 1] + ".2"           # (one number, like the replay: 78, 78.1, 78.2)
    assert not mine[0]["fork"] and mine[2]["fork"]
    assert c.post("/api/tables/714192218/fork", json={"step": at + 1, "fork_id": 1}).status_code == 422          # (a line is no position to fork from)
    again = c.post("/api/tables/714192218/fork", json={"step": at + 3, "fork_id": 1})
    assert again.status_code == 200 and again.json()["steps"][0]["state"]["players"][seat]["money"] == step["state"]["players"][seat]["money"]


def test_line_boards_take_the_next_mark_of_their_kind():
    from ark_nova.replay.fork import line_boards
    marks = [("refill", "a"), ("gain", "b"), ("card_back", "c"), ("gain", "d")]
    lines = ["Ann chooses action card Cards with strength 3", "Ann gains 2 money (Cards)", "The display is replenished with Koala",
             "Ann gains 1 appeal (x)", "Ann places action card Cards at position 1 (finishing action)"]
    assert line_boards(lines, marks) == [None, 1, 1, 3, 3]          # (a refill mark before the cursor is not taken back; a line without a mark keeps the board before it)
