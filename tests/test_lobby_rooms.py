"""The lobby without a host at an address of its own (live/lobbies.py `ROOMS`, /reconstruction/play-t2, play-bdw1 ... play-bdw4): two seats for whoever comes first, either player starts, the room is empty again afterwards.
The Worker's twin has the same rules in cloudflare/test/lobbies.test.ts ("rooms")."""
import random
import secrets

import pytest

from ark_nova.live import archive as arch
from ark_nova.live.lobbies import IDLE_SECONDS
from ark_nova.replay import from_record
from test_live_service import Player
from test_lobbies import WORKER, World, _lobby

SEED = 3
URL = "/api/lobbies/room/T2"
pytestmark = pytest.mark.skipif(bool(WORKER), reason="one room for all tests: cloudflare/test/lobbies.test.ts has the Worker's")


@pytest.fixture(autouse=True)
def _drafts(monkeypatch):
    monkeypatch.setenv("DRAFT_MAPS", "1")


def _sit(*players):
    out = None
    for p in players:
        r = p.post(URL + "/join", json={})
        assert r.status_code == 200, r.text
        out = r.json()
    return out


def _names(lob):
    return [s["username"] for s in lob["seats_detail"]]


def _clock(w, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(w.app.state.lobbies.store, "clock", lambda: clock[0])
    return clock


def test_without_the_switch_there_is_no_room(monkeypatch):
    w = World()
    alice = w.browser("Alice")
    assert alice.get("/api/lobbies/room/T9").status_code == 404 and alice.post("/api/lobbies/room/1/join", json={}).status_code == 404          # (only the rooms of `ROOMS`)
    monkeypatch.delenv("DRAFT_MAPS")                                                                   # production
    for r in (alice.get(URL), alice.post(URL + "/join", json={})):
        assert r.status_code == 404 and "not available" in r.json()["message"]
    assert alice.get("/api/lobbies").json()["mine"] is None


def test_an_empty_room_shows_two_free_seats_to_everybody_and_a_seat_needs_an_account():
    w = World()
    anon = w.browser()
    for c in (anon, w.browser("Alice")):
        seen = c.get(URL).json()
        assert (seen["id"], seen["players"], seen["host"], seen["is_member"], seen["can_start"]) == (None, 0, None, False, False) and _names(seen) == [None, None]
    assert anon.post(URL + "/join", json={}).status_code == 401


def test_the_settings_are_fixed():
    w = World()
    made = w.browser("Alice").post(URL + "/join", json={"marine_worlds": False, "promo_cards": False, "rated": True, "time_control": {"speed": "fast"}}).json()          # (whatever a page sends)
    assert (made["marine_worlds"], made["promo_cards"], made["peaceful"], made["rated"], made["mode_label"]) == (True, True, False, False, "Map T2")


def test_the_two_seats_are_shared_and_nobody_is_the_host():
    w = World()
    alice, bob, carol = w.browser("Alice"), w.browser("Bob"), w.browser("Carol")
    first = _sit(alice)
    assert first["my_seat"] == 0 and not first["is_host"] and not first["can_start"]
    assert _sit(alice)["players"] == 1                                                                # (a second click does not take the other seat)
    both = _sit(bob)
    assert both["id"] == first["id"] and _names(both) == ["Alice", "Bob"] and both["can_start"] and not any(s["host"] for s in both["seats_detail"])
    assert alice.get(URL).json()["can_start"]
    assert carol.post(URL + "/join", json={}).status_code == 409                                      # full
    seen = carol.get(URL).json()
    assert seen["full"] and not seen["is_member"] and not seen["can_start"]


def test_host_actions_do_not_exist():
    w = World()
    alice, bob = w.browser("Alice"), w.browser("Bob")
    lob = _sit(alice, bob)
    w.browser("Carol").get("/api/lobbies/inbox")                                                      # (online)
    for r in (alice.post(f"/api/lobbies/{lob['id']}/kick", json={"account_id": bob.get(URL).json()["you"]}), alice.post(f"/api/lobbies/{lob['id']}/invite", json={"username": "Carol"})):
        assert r.status_code == 403 and "no host" in r.json()["message"], r.text
    assert _names(alice.get(URL).json()) == ["Alice", "Bob"]


def test_it_is_not_in_the_list_of_open_lobbies():
    w = World()
    alice, bob = w.browser("Alice"), w.browser("Bob")
    lob = _sit(alice)
    assert bob.get("/api/lobbies").json()["lobbies"] == [] and w.browser().get("/api/lobbies").json()["lobbies"] == []
    assert alice.get("/api/lobbies").json()["mine"] == lob["id"]                                      # (their own page finds it)
    assert alice.post("/api/lobbies", json={}).status_code == 409                                     # one lobby at a time, both ways
    _lobby(bob)
    assert bob.post(URL + "/join", json={}).status_code == 409


def test_a_player_who_leaves_frees_the_seat_and_the_other_one_stays():
    w = World()
    alice, bob, carol = w.browser("Alice"), w.browser("Bob"), w.browser("Carol")
    _sit(alice, bob)
    assert alice.post("/api/lobbies/leave", json={}).status_code == 200                               # (the first one: a normal lobby would close)
    left = bob.get(URL).json()
    assert _names(left) == ["Bob", None] and left["my_seat"] == 0 and not left["can_start"]
    assert bob.post(f"/api/lobbies/{left['id']}/start", json={}).status_code == 409                   # not full
    assert _names(_sit(carol)) == ["Bob", "Carol"]
    for c in (bob, carol):
        c.post("/api/lobbies/leave", json={})
    assert alice.get(URL).json()["id"] is None                                                        # nobody is there: no lobby


def test_a_player_who_is_gone_frees_the_seat(monkeypatch):
    w = World()
    clock = _clock(w, monkeypatch)
    alice, bob = w.browser("Alice"), w.browser("Bob")
    _sit(alice, bob)
    clock[0] += IDLE_SECONDS - 5
    assert _names(bob.get(URL).json()) == ["Alice", "Bob"]
    clock[0] += 10                                                                                     # Alice was not seen for more than 90 s, Bob was
    assert _names(bob.get(URL).json()) == ["Bob", None]
    clock[0] += IDLE_SECONDS + 1
    assert w.browser().get(URL).json()["id"] is None


@pytest.mark.parametrize("starter", [0, 1])
def test_either_player_starts_and_the_room_is_free_for_the_next_two(starter):
    w = World()
    alice, bob, carol, dan = (w.browser(n) for n in ("Alice", "Bob", "Carol", "Dan"))
    lob = _sit(alice, bob)
    assert carol.post(f"/api/lobbies/{lob['id']}/start", json={}).status_code == 403                  # only the two
    r = (alice, bob)[starter].post(f"/api/lobbies/{lob['id']}/start", json={})
    assert r.status_code == 200, r.text
    gid = r.json()["game"]["game_id"]
    other = (bob, alice)[starter]
    assert other.get(f"/api/lobbies/{lob['id']}").json()["game"]["game_id"] == gid                    # (the page of the other one goes there too)
    assert {c.get(f"/api/games/{gid}/seat").json()["seat"] for c in (alice, bob)} == {0, 1}
    table = alice.get(f"/api/games/{gid}").json()
    assert table["status"] == "playing" and table["rated"] is False and sorted(table["names"]) == ["Alice", "Bob"]
    config = w.service._load(gid).state.config
    assert list(config.maps) == ["T2", "T2"] and config.marine_worlds and config.promo_cards
    clock = w.keeper.tables[gid].config["clock"]
    assert (clock["start"], clock["increment"]) == (600_000, 30_000)
    assert carol.get(URL).json()["id"] is None
    nxt = _sit(carol, dan)
    assert nxt["id"] != lob["id"] and nxt["can_start"]
    assert carol.post(f"/api/lobbies/{nxt['id']}/start", json={}).json()["game"]["game_id"] != gid


@pytest.mark.parametrize("room", ["BDW1", "BDW2", "BDW3", "BDW4"])
def test_the_bdw_maps_have_a_room_each_with_the_same_settings(room):
    w = World()
    alice, bob, carol = w.browser("Alice"), w.browser("Bob"), w.browser("Carol")
    url = f"/api/lobbies/room/{room}"
    assert carol.post(URL + "/join", json={}).status_code == 200                                      # (somebody sits in T2's room: another lobby)
    lob = [c.post(url + "/join", json={}).json() for c in (alice, bob)][1]
    assert lob["mode_label"] == f"Map {room}" and lob["can_start"] and _names(lob) == ["Alice", "Bob"]
    gid = bob.post(f"/api/lobbies/{lob['id']}/start", json={}).json()["game"]["game_id"]
    config = w.service._load(gid).state.config
    assert list(config.maps) == [room, room] and config.marine_worlds and config.promo_cards and not config.map_options.get("draft")
    assert carol.get(url).json()["id"] is None and _names(carol.get(URL).json()) == ["Carol", None]


def test_a_start_that_fails_leaves_both_in_their_seats(monkeypatch):
    w = World()
    alice, bob = w.browser("Alice"), w.browser("Bob")
    lob = _sit(alice, bob)

    def broken(*a, **k):
        raise RuntimeError("no table")

    with monkeypatch.context() as m:
        m.setattr(w.service, "create", broken)
        with pytest.raises(RuntimeError):
            bob.post(f"/api/lobbies/{lob['id']}/start", json={})
    again = alice.get(URL).json()
    assert again["status"] == "open" and _names(again) == ["Alice", "Bob"]
    assert alice.post(f"/api/lobbies/{lob['id']}/start", json={}).status_code == 200


def test_a_game_of_the_room_is_played_to_its_end(monkeypatch):
    """Both players move over the live routes until the game is over (about 35 s): an animal is played with a placement bonus of T2 on the way, and the finished game can be watched as a replay."""
    w = World()
    alice, bob = w.browser("Alice"), w.browser("Bob")
    lob = _sit(alice, bob)
    monkeypatch.setattr(secrets, "randbits", lambda n: SEED)                                          # the same deck and the same seats every time
    monkeypatch.setattr(secrets, "randbelow", lambda n: 0)
    gid = alice.post(f"/api/lobbies/{lob['id']}/start", json={}).json()["game"]["game_id"]
    rng = random.Random(3)
    players = [Player(c, gid, c.get(f"/api/games/{gid}/seat").json()["token"], rng) for c in (alice, bob)]
    weights = {"choose_effect": 3, "play_animal": 6, "support_project": 9, "place_building": 3, "skip_effect": .2, "skip_action": .05, "take_xtoken": .2}
    k, bonus_animals = 0, 0
    for _ in range(6000):
        if w.registry.latest(gid)["status"] != "playing":
            break                                                                                      # (the table is gone, the game is in the archive)
        for k in (k, 1 - k):                                                                           # (whoever has something to do; both may: one who can only undo waits for the other)
            v = players[k].state()
            acts = [a for a in (v.get("decision") or {"actions": []})["actions"] if a["kind"] not in ("undo_last", "restart_turn", "undo_initial")]
            if acts:
                break
        if not acts:                                                                                   # (Animals chosen, but no animal can be played: the turn is taken back)
            k, acts = next((i, [a]) for i in (0, 1) for a in (players[i].state().get("decision") or {"actions": []})["actions"] if a["kind"] == "restart_turn")
            v = players[k].state()
        a = rng.choices(acts, [weights.get(x["kind"], 1) for x in acts])[0]
        bonus_animals += a["kind"] == "play_animal" and "index" in a["args"]
        r = players[k].move(v["version"], a)
        assert r.status_code == 200, (a, r.text)
    row = w.registry.latest(gid)
    assert row["status"] == "finished" and row["maps"] == ["T2", "T2"], row
    assert bonus_animals
    body = from_record.replay_from_record(arch.decode(w.archive.read(row["gcs_path"])))
    assert [p["map_id"] for p in body["steps"][-1]["state"]["players"]] == ["T2", "T2"] and body["post_stats"]["ender"] is not None
    assert alice.get("/api/lobbies").json()["games"] == [] and alice.get(URL).json()["id"] is None
