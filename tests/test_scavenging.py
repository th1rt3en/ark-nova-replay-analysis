"""Scavenging (live/scavenging.py, engine/opening.py, api/scavenging.py): a game that was played before starts again from its log or its record, and nobody learns the order of the decks."""
import json
import random
import re
import sys
from pathlib import Path

import pytest

from ark_nova.engine.game import apply, legal_actions, new_game
from ark_nova.live import projection, scavenging as sc
from ark_nova.live.lobbies import LobbyError
from ark_nova.replay.config import _sample_maps
from ark_nova.storage.index import TableRecord
from _logsel import sweep
from test_rated_games import World

ROOT = Path(__file__).resolve().parents[1]
LOGS = [p for p in sweep((ROOT / "log_examples").glob("*.json")) if p.stem in _sample_maps() and p.stem != "573904205"][:12]          # (573904205: a log the readers cannot follow)
needs_logs = pytest.mark.skipif(not LOGS, reason="log_examples/ is not in this checkout")


def _raw(path):
    m = _sample_maps()[path.stem]
    return json.loads(path.read_text(encoding="utf-8")), TableRecord(int(path.stem), player_maps=m["maps"], marine_worlds=m["marine_worlds"])


@needs_logs
@pytest.mark.parametrize("path", LOGS, ids=lambda p: p.stem)
def test_a_log_starts_again_the_same_way_and_no_view_shows_what_is_hidden(path):
    raw, rec = _raw(path)
    src = sc.from_log(raw, rec)
    st = new_game(src.options, ["1", "2"], src.tail_seed)
    assert st.to_dict() == new_game(src.options, ["1", "2"], src.tail_seed).to_dict()
    assert [p.map_id for p in st.players] == src.options["opening"]["maps"] and [p["map"] for p in src.public["players"]] == src.options["opening"]["maps"]
    assert "opening" not in json.dumps(src.public) and "main_order" not in json.dumps(src.public)
    hidden = json.dumps(st.main_deck[:3])[1:-1]
    for role, view in projection.views(st, {r: "x" for r in projection.ROLES}).items():
        text = json.dumps(view, default=str)
        assert "main_order" not in text and "tail_seed" not in text and hidden not in text
        for seat in (0, 1):
            if role != str(seat) and st.players[seat].hand:
                assert json.dumps(list(st.players[seat].hand))[1:-1] not in text
    rng = random.Random(7)
    for _ in range(60):
        st = apply(st, rng.choice(legal_actions(st)))


@pytest.mark.parametrize("table, maps", [("625229779", ["10", "3"]), ("843360887", ["13", "13"])])
def test_a_base_game_on_a_marine_worlds_map_starts_again(table, maps):
    """BGA had maps 10 and 13 in base games: an old game keeps its maps, a new base game still does not get them."""
    path = ROOT / "log_examples" / f"{table}.json"
    if not path.exists() or table not in _sample_maps():
        pytest.skip("log not in this checkout")
    src = sc.from_log(*_raw(path))
    st = new_game(src.options, ["1", "2"], src.tail_seed)
    assert src.public["marine_worlds"] is False and sorted(p.map_id for p in st.players) == sorted(maps)
    rng = random.Random(5)
    for _ in range(120):
        st = apply(st, rng.choice(legal_actions(st)))
    with pytest.raises(ValueError):
        new_game({"game_mode": "original", "marine_worlds_flag": False, "maps": maps}, ["1", "2"], 1)


def _tables(w, host, guest, table_id):
    made = host.post("/api/scavenging/tables", json={"table_id": table_id, "rated": False})
    assert made.status_code == 200, made.text
    lob = made.json()
    assert guest.post(f"/api/lobbies/{lob['id']}/join", json={"seat": 1}).status_code == 200
    return lob


@needs_logs
def test_a_table_is_played_from_the_lobby_and_the_registry_never_holds_the_decks():
    raw, rec = _raw(LOGS[0])
    w = World()
    w.app.state.scavenging.read_log = lambda t: (raw, rec)
    alice, bob = w.browser("Alice"), w.browser("Bob")
    assert w.browser().post("/api/scavenging/tables", json={"table_id": LOGS[0].stem}).status_code == 401
    lob = _tables(w, alice, bob, LOGS[0].stem)
    assert alice.post(f"/api/lobbies/{lob['id']}/side", json={"side": 1}).status_code == 200
    assert bob.post(f"/api/lobbies/{lob['id']}/side", json={"side": 1}).status_code == 409                   # (that place is taken)
    seen = bob.get(f"/api/lobbies/{lob['id']}")
    assert seen.json()["needs_log"] is False and "main_order" not in seen.text and "given" not in seen.json()
    started = alice.post(f"/api/lobbies/{lob['id']}/start", json={})
    assert started.status_code == 200, started.text
    gid = started.json()["game"]["game_id"]
    seat = alice.get(f"/api/games/{gid}/seat").json()
    assert w.service._seat_of(w.service._load(gid), seat["token"]) == 1                                      # (Alice took the second player's place)
    st = w.service._load(gid).state
    assert [p.map_id for p in st.players] == sc.from_log(raw, rec).options["opening"]["maps"]
    assert "main_order" not in w.browser().get(f"/api/games/{gid}/state").text
    assert "main_order" not in json.dumps(w.registry.latest(gid), default=str)


@needs_logs
def test_without_a_log_the_host_brings_it_before_the_start():
    raw, rec = _raw(LOGS[0])
    w = World()
    s = w.app.state.scavenging
    s.read_log, s.record_of, s.keep = (lambda t: None), (lambda t, index, projects, maps: rec), None
    alice, bob = w.browser("Alice"), w.browser("Bob")
    lob = _tables(w, alice, bob, LOGS[0].stem)
    assert lob["needs_log"] is True
    refused = alice.post(f"/api/lobbies/{lob['id']}/start", json={})
    assert refused.status_code == 409 and refused.json()["status"] == "needs_log"
    assert bob.post(f"/api/scavenging/lobbies/{lob['id']}/log", json={"log": raw}).status_code == 403          # (only the host)
    got = alice.post(f"/api/scavenging/lobbies/{lob['id']}/log", json={"log": raw})
    assert got.status_code == 200 and got.json()["needs_log"] is False, got.text
    assert alice.post(f"/api/lobbies/{lob['id']}/start", json={}).status_code == 200


@pytest.mark.parametrize("body", [{"min_elo": -1}, {"min_elo": True}, {"max_diff": 201}, {"marine_worlds": 1}, {"maps": []}, {"maps": ["no-such-map"]}, {"date_from": "soon"}])
def test_bad_filters_are_refused(body):
    with pytest.raises(LobbyError):
        sc.filters(body)


@pytest.mark.parametrize("value", ["", "abc", "12", "p12", "1; DROP TABLE x", None])
def test_bad_table_ids_are_refused(value):
    with pytest.raises(LobbyError):
        sc.ScavengeService.clean_id(value)


def test_a_search_brings_a_pool_and_the_queries_of_a_day_are_limited():
    asked = []

    class Finder(sc.BigQueryFinder):
        def _query(self, f):
            asked.append(f)
            return [{"table_id": str(i)} for i in range(3)]

    finder, f = Finder("t"), sc.filters({})
    assert sorted(finder.pick(f)["table_id"] for _ in range(3)) == ["0", "1", "2"] and len(asked) == 1          # ("Another game" asks nothing new)
    finder.QUERIES_PER_DAY = 2
    finder.pick(sc.filters({"min_elo": 1}))
    with pytest.raises(LobbyError) as e:
        finder.pick(sc.filters({"min_elo": 2}))
    assert e.value.status == 429


def test_the_search_table_reads_the_expansion_as_a_number():
    """`is_mw` of all_games_stat is an INT64: LOGICAL_OR(is_mw) is refused by BigQuery (dry run of 2026-12-25)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import setup_scavenging_index as s
    finally:
        sys.path.pop(0)
    assert re.search(r"LOGICAL_OR\(is_mw = 1\)", s.SQL)
    assert "'2024-11-26'" in s.SQL.format(table="t", source="s", first_day=s.FIRST_DAY)          # (the logs before it have a format the parser does not read)
