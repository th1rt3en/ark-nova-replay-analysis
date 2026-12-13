"""The engine counts every row of the replay's results table (`gamestats`, named by `from_record.post_stats`) and the map rows (`mapstats.from_engine`);
a fork opens with the game before the fork point (its history) and its last step carries the results table when the game is over."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.engine import gamestats
from ark_nova.replay.from_record import POST_STATS_FULL, post_stats
from ark_nova.replay.mapstats import from_engine
from ark_nova.replay.view import build_replay_view
from ark_nova.storage.index import TableRecord
from ark_nova.storage.logs import LogNotFound

LOG_DIR = Path(__file__).resolve().parents[1] / "log_examples"


def _log(table) -> Path:
    path = LOG_DIR / f"{table}.json"
    if not path.exists():
        pytest.skip(f"log {table} not available")              # (log_examples/ differs between machines, like the other log-based tests)
    return path


def _view(table: str):
    raw = json.loads(_log(table).read_text(encoding="utf-8"))
    return build_replay_view(raw, TableRecord(int(table), f"{table}.json"), with_states=True)


def _last_engine_state(states):
    return next(s for s in reversed(states) if s is not None)


# The numbers of web/js/results.js `countStats` on this log (checked once against the engine on all sample logs; the engine must keep counting them the same)  (drawn without the starting hand: 22 / 21 before 11 December 2026)
TABLE_953650099 = [
    {"turns": 27, "act": {"build": 4, "animals": 6, "cards": 4, "association": 7, "sponsors": 7}, "xPass": 1, "xGained": 11, "xUsed": 11, "money": 158, "spentOther": 0, "animals": 10,
     "sponsors": 4, "released": 2, "projects": 5, "partners": 1, "universities": 2, "reputation": 0, "breaks": 3, "income": 102, "kioskIncome": 14, "onAnimals": 127, "onBuildings": 38,
     "onDonations": 0, "onRange": 5, "drawn": 14, "fromRange": 4, "bonusDraws": 0, "snapped": 5, "manualSnaps": 0, "projectSnaps": 3, "discarded": 7, "workers": 4, "donations": 0,
     "advances": 18, "freeTwos": 3, "clever": 3, "enclosures": 8, "kiosks": 1, "pavilions": 4, "unique": 1},
    {"turns": 27, "act": {"build": 3, "animals": 5, "cards": 4, "association": 6, "sponsors": 9}, "xPass": 0, "xGained": 6, "xUsed": 6, "money": 135, "spentOther": 17, "animals": 8,
     "sponsors": 9, "released": 2, "projects": 4, "partners": 3, "universities": 3, "reputation": 0, "breaks": 1, "income": 63, "kioskIncome": 0, "onAnimals": 108, "onBuildings": 20,
     "onDonations": 2, "onRange": 5, "drawn": 13, "fromRange": 4, "bonusDraws": 0, "snapped": 7, "manualSnaps": 2, "projectSnaps": 4, "discarded": 5, "workers": 4, "donations": 1,
     "advances": 26, "freeTwos": 3, "clever": 5, "enclosures": 6, "kiosks": 0, "pavilions": 0, "unique": 2}]


def test_the_engine_counts_the_rows_of_the_replays_table():
    view, states = _view("953650099")
    last = _last_engine_state(states)
    ps = post_stats({"stats": gamestats.final(last), "result": {}, "end": {"end_triggered_by": last.end_triggered_by}})
    assert ps["players"] == TABLE_953650099
    assert ps["available"] == POST_STATS_FULL and ps["first"] == 0 and ps["ender"] == 0


@pytest.mark.parametrize("table", ["953650099", "920295323", "941429583", "927683584", "904989085"])          # maps 6a, T1, 13, 14, 11 / 4a
def test_the_engine_counts_the_map_rows_as_the_log_does(table):
    view, states = _view(table)
    last = _last_engine_state(states)
    if not all(last.config.map_known):
        pytest.skip("the maps of this log are not known here (data_manual/sample_maps.json): the engine skips the turns that need them")
    engine = from_engine(gamestats.final(last), [str(p.map_id) for p in last.players])
    for mine, logged in zip(engine, view["map_stats"]):
        assert {k: v for k, v in mine.items() if k != "map"} == {k: v for k, v in logged.items() if k != "map"}


def test_a_turn_from_a_log_built_snapshot_keeps_the_engines_counts():
    """A turn the engine could not play restarts the next one from a state built from the log, whose statistics are empty: the engine's counts go on from the last state it played."""
    view, states = _view("770429314")
    turns = [sum(st["turns"] for st in s.stats) for s in states if s is not None and s.stats]
    assert turns == sorted(turns) and turns[-1] > 40


def test_old_statistics_get_the_new_counters():
    view, states = _view("953650099")
    state = _last_engine_state(states)
    for st in state.stats:
        for k in gamestats.EXTRA:
            st.pop(k)
    gamestats.ensure(state)
    assert all(st["drawn"] == 0 and st["first"] == 0 for st in state.stats)
    assert post_stats({"stats": [{k: v for k, v in st.items() if k != "first"} for st in state.stats]})["available"] != POST_STATS_FULL      # (a record made before: only the rows it has)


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
    tid = 953650099
    c = TestClient(create_app(Settings(cache_dir="off"), Idx(TableRecord(tid, "x.json")), Logs({"x.json": _log(tid).read_bytes()})))
    c.tid = tid
    return c


def test_a_fork_brings_the_game_before_the_fork_point(client):
    replay = client.get(f"/api/tables/{client.tid}/replay").json()
    step = 300
    body = client.post(f"/api/tables/{client.tid}/fork", json={"step": step, "seed": 1}).json()
    assert [s["label"] for s in body["history"]] == [s["label"] for s in replay["steps"][:step]]
    assert body["fork"]["history"] == step and body["fork"]["stats_missing"] == 0 and len(body["steps"]) == 1 and body["steps"][0]["actions"]
    assert all("engine_state" not in s and "actions" not in s for s in body["history"])                   # (the history is looked at only: nothing in it can be played)
    assert not any(k in body for k in ("normal_turns", "turn_start", "break_markers", "map_stats")) and body["result"] == []     # (the rest of the original game is not the fork's)


def test_the_last_step_of_a_fork_carries_its_results_table(client):
    cur = client.post(f"/api/tables/{client.tid}/fork", json={"step": 505, "seed": 1}).json()["steps"][0]
    names = ["A", "B"]
    for _ in range(300):
        if cur["state"]["phase"] == "over":
            break
        assert "post_stats" not in cur
        acts = cur["actions"]
        a = next((x for x in acts if x["kind"] == "choose_action_card"), None) or next((x for x in acts if x["kind"] in ("finish_animals", "finish_build", "skip_effect", "skip_action")), acts[0])
        r = client.post("/api/fork/apply", json={"state": cur["engine_state"], "action": {"player": a["player"], "kind": a["kind"], "args": a["args"]}, "names": names})
        assert r.status_code == 200, r.text
        cur = r.json()
    assert cur["state"]["phase"] == "over"
    ps, ms = cur["post_stats"], cur["map_stats"]
    assert ps["available"] == POST_STATS_FULL and len(ps["players"]) == 2 and ps["players"][0]["turns"] >= 27 and ps["first"] == 0
    assert [m["map"] for m in ms] == ["6a", "6a"] and all("clever_map" in m and "ignore_animals" in m for m in ms)
