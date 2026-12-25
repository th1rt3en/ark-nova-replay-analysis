"""Sandbox mode: one player alone, everything on the table can be changed at any time."""
import pytest
from fastapi.testclient import TestClient

from ark_nova.api.main import create_app
from ark_nova.config import Settings
from ark_nova.engine.state import GameState
from ark_nova.replay import sandbox


class Idx:
    def find(self, table_id, fallback=True):
        return None


class Logs:
    def read(self, gcs_path, table_id):
        raise AssertionError("no logs in the sandbox")


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(Settings(cache_dir="off"), Idx(), Logs()))


def _new(client, mw=True, maps=("1",)):
    r = client.post("/api/sandbox/new", json={"marine_worlds": mw, "maps": list(maps), "map_options": {"pack1": True, "pack2": True}})
    assert r.status_code == 200, r.text
    return r.json()


def _full(client, step):
    """The display is filled: before, no action can be chosen."""
    return _edit(client, step, "replenish") if None in step["engine_state"]["display"] else step


def _post_edit(client, step, op, args):
    return client.post("/api/sandbox/edit", json={"state": step["engine_state"], "meta": step["sandbox"], "op": op, "args": args})


def _edit(client, step, op, **args):
    r = _post_edit(client, step, op, args)
    assert r.status_code == 200, r.text
    return r.json()["steps"][0]


def _places(client, step, typ, move=None):
    """Where the page lets a building of this type be put (`move`: the id of one that is dragged)."""
    r = client.post("/api/sandbox/places", json={"state": step["engine_state"], "meta": step["sandbox"], "move": move})
    assert r.status_code == 200, r.text
    return [tuple(s) for s in r.json()["places"][typ]]


def _me(step):
    return step["engine_state"]["players"][0]


def _play(client, step, kind, **args):
    if kind == "choose_action_card":
        step = _full(client, step)
    r = client.post("/api/sandbox/apply", json={"state": step["engine_state"], "meta": step["sandbox"], "action": {"player": 0, "kind": kind, "args": args}})
    assert r.status_code == 200, r.text
    steps = r.json()["steps"]
    assert len(steps) == 1
    return steps[0]


def _pass(client, step):
    """A turn that only puts an action card back."""
    step = _full(client, step)
    a = next(a for a in step["actions"] if a["kind"] == "skip_action")
    step = _play(client, step, "skip_action", **a["args"])
    return _play(client, step, "confirm_turn")


def test_a_new_game_is_ready_with_an_empty_hand_and_nobody_else(client):
    body = _new(client, maps=("11",))
    step = body["steps"][-1]
    st = step["engine_state"]
    assert _me(step)["hand"] == [] and _me(step)["endgame_hand"] == [] and st["display"] == [None] * 6 and body["maps"][0]["id"] == "11"
    assert st["phase"] == "turn" and (step.get("replenish") or {a["player"] for a in step["actions"]} == {0}) and len(set(st["base_projects"])) == 3
    assert {k: len(v) for k, v in step["sandbox"]["initial"].items()} == {"5": 2, "8": 2, "99": 1} and st["conservation_options"] == step["sandbox"]["initial"]


def test_the_turn_always_comes_back_also_through_a_break(client):
    step = _new(client, mw=False)["steps"][-1]
    for n in range(1, 4):
        step = _pass(client, step)
        assert step["engine_state"]["turn"] == n and step["engine_state"]["active_player"] == 0 and (step.get("replenish") or {a["player"] for a in step["actions"]} == {0})
    state = GameState.from_dict(step["engine_state"])
    state.break_position = 9
    step = _pass(client, {**step, "engine_state": state.to_dict()})
    for _ in range(20):                                                       # the income of the break is the player's to take, nobody else is asked
        assert (step.get("replenish") or {a["player"] for a in step["actions"]} == {0})
        if step["engine_state"]["prompt"]["kind"] != "effects":
            break
        a = step["actions"][0]
        step = _play(client, step, a["kind"], **a["args"])
    assert step["engine_state"]["round"] == 2 and step["engine_state"]["prompt"] == {"kind": "choose_action_card", "player": 0, "args": {}}


def test_100_points_set_by_hand_do_not_end_the_game_and_earned_ones_do(client):
    step = _new(client, mw=False)["steps"][-1]
    high = _edit(client, step, "set_value", field="appeal", value=113)
    high = _edit(client, high, "set_value", field="conservation", value=20)
    assert high["sandbox"]["endless"] and _pass(client, high)["engine_state"]["phase"] == "turn"
    low = _edit(client, high, "set_value", field="appeal", value=10)
    assert not low["sandbox"]["endless"]
    over = _pass(client, {**high, "sandbox": {**high["sandbox"], "endless": False}})
    assert over["engine_state"]["phase"] == "over" and over["engine_state"]["end_triggered_by"] == 0


def test_the_numbers_the_action_cards_the_workers_and_the_tiles(client):
    step = _new(client)["steps"][-1]
    for field, v in (("money", 77), ("x_tokens", 5), ("appeal", 40), ("conservation", 9), ("reputation", 15)):
        step = _edit(client, step, "set_value", field=field, value=v)
        assert _me(step)[field] == v
    assert _me(_edit(client, step, "set_value", field="x_tokens", value=9))["x_tokens"] == 5          # (kept within the track)
    order = ["build", "cards", "animals", "association", "sponsors"]
    step = _edit(client, step, "reorder", order=order)
    assert [c["type"] for c in _me(step)["action_cards"]] == order
    card = next(c for c in _me(_edit(client, step, "set_card", type="build", variant=3, level=2))["action_cards"] if c["type"] == "build")
    assert (card["variant"], card["level"]) == (3, 2)
    free = lambda s: sum(t["location"] == "reserve" for t in _me(s)["tokens"])
    more = _edit(client, step, "workers", what="add")
    assert free(more) == free(step) + 1 and free(_edit(client, more, "workers", what="remove")) == free(step)
    zoo = _edit(client, step, "add_tile", tile="partner", name="Africa")
    spot = next(t["location"] for t in _me(zoo)["tokens"] if t["type"] == "partner-Africa")
    assert not any(t["type"] == "partner-Africa" for t in _me(_edit(client, zoo, "remove_tile", location=spot))["tokens"])


def test_the_cards_of_the_hand_and_of_the_display(client):
    step = _new(client)["steps"][-1]
    deck = step["engine_state"]["main_deck"]
    drawn = _edit(client, step, "add_hand", zone="hand")
    assert _me(drawn)["hand"] == [deck[0]]
    both = _edit(client, drawn, "add_hand", zone="hand", card=deck[5])
    assert _me(both)["hand"] == [deck[0], deck[5]] and deck[5] not in both["engine_state"]["main_deck"]
    out = _edit(client, both, "discard", zone="hand", card=deck[0])
    assert _me(out)["hand"] == [deck[5]] and out["engine_state"]["main_discard"] == [deck[0]]
    assert len(_me(_edit(client, out, "add_hand", zone="endgame"))["endgame_hand"]) == 1
    assert _post_edit(client, out, "add_hand", {"zone": "endgame", "card": deck[7]}).status_code == 422
    from ark_nova.engine.game import is_wave
    dry = [k for k in deck[20:] if not is_wave(k)][:6]
    for i, k in enumerate(dry):
        out = _edit(client, out, "display_add", index=i, card=k)
    shown = out["engine_state"]["display"]
    assert shown == dry and "sub_steps" not in out
    moved = _edit(client, out, "display_move", index=0, to=3)
    assert moved["engine_state"]["display"] == [*shown[1:4], shown[0], *shown[4:]]
    gone = _edit(client, moved, "display_remove", index=1)
    assert gone["engine_state"]["display"] == [shown[1], None, shown[3], shown[0], *shown[4:]] and shown[2] in gone["engine_state"]["main_discard"]
    assert _edit(client, gone, "add_hand", zone="hand")["engine_state"]["display"] == gone["engine_state"]["display"]          # (a card from the deck leaves the gap)
    assert _edit(client, gone, "add_hand", zone="hand", card=shown[1])["engine_state"]["display"] == [shown[3], shown[0], *shown[4:], None, None]          # (one from the display: the others move up)
    assert _post_edit(client, gone, "display_add", {"index": 0}).status_code == 422
    assert _edit(client, gone, "display_add", index=1, card=(plain := next(k for k in deck[60:] if not is_wave(k) and k not in dry)))["engine_state"]["display"][1] == plain


def test_a_card_with_a_wave_icon_put_into_the_display_makes_the_wave(client):
    from ark_nova.engine.game import is_wave
    step = _new(client)["steps"][-1]
    deck = step["engine_state"]["main_deck"]
    waves, dry = [k for k in deck[10:] if is_wave(k)], [k for k in deck[10:] if not is_wave(k)]
    alone = _edit(client, step, "display_add", index=2, card=waves[0])                    # (nothing else lies there: nothing goes)
    assert alone["engine_state"]["display"] == [None, None, waves[0], None, None, None] and "sub_steps" not in alone
    out = step
    for i in range(5):
        out = _edit(client, out, "display_add", index=i, card=dry[i])
    full = _edit(client, out, "display_add", index=5, card=waves[0])
    assert full["engine_state"]["display"] == [*dry[1:5], waves[0], None] and full["engine_state"]["main_discard"] == [dry[0]]
    assert len(full["sub_steps"]) == 1 and full["sub_steps"][0]["state"]["display"] == [*dry[:5], waves[0]] and "by the wave" in full["sub_label"]


def test_the_base_projects_and_the_bonuses_change_at_any_time(client):
    step = _new(client)["steps"][-1]
    a, b, c = step["engine_state"]["base_projects"]
    assert _edit(client, step, "set_project", slot=0, card=c)["engine_state"]["base_projects"] == [c, b, a]          # (on the board already: they change places)
    new = _edit(client, step, "set_project", slot=1)["engine_state"]
    assert new["base_projects"][1] not in (a, b, c) and b in new["base_projects_unused"]
    x, y = step["sandbox"]["initial"]["5"]
    z = step["sandbox"]["initial"]["8"][0]
    swapped = _edit(client, step, "set_bonus", threshold="5", slot=0, bonus=z)
    assert swapped["sandbox"]["initial"]["5"] == [z, y] and swapped["sandbox"]["initial"]["8"][0] == x and swapped["engine_state"]["conservation_options"] == swapped["sandbox"]["initial"]
    taken = GameState.from_dict(step["engine_state"])
    taken.conservation_options["5"].remove(x)                                                # (a bonus that was taken: its place can be filled again)
    back = _edit(client, {**step, "engine_state": taken.to_dict()}, "set_bonus", threshold="5", slot=0)
    assert len(back["engine_state"]["conservation_options"]["5"]) == 2 and back["sandbox"]["initial"]["5"][0] != x


def test_a_new_building_follows_the_rules_and_a_sponsors_building_brings_its_card(client):
    body = _new(client)
    step = body["steps"][-1]
    offer = {b["type"]: b.get("card") for b in body["buildings"]}
    assert offer["size-3"] is None and offer["meerkat"] == "S243" and "large-aquarium" in offer and "large-aquarium" not in {b["type"] for b in _new(client, mw=False)["buildings"]}
    state = GameState.from_dict(step["engine_state"])
    from ark_nova.engine import build_action
    from ark_nova.engine.board import board_of
    bd = board_of(state.players[0])
    def spots(typ, taken=()):
        return [(x, y, k) for x, y in sorted(bd.cells) for k in range(6) if all(c in bd.cells and c not in bd.blocked and c not in taken for c in build_action.footprint(typ, x, y, k))]
    level2 = _edit(client, step, "set_card", type="build", variant=0, level=2)
    for s, may in ((step, False), (level2, True)):                                              # (terrain never, the Build II spaces only with the upgraded Build action, the border first)
        cells = {c for x, y, k in _places(client, s, "size-1") for c in build_action.footprint("size-1", x, y, k)}
        assert cells and {bd.terrain[c] for c in cells} == {"plain"} and bool(cells & set(bd.flags)) == (may and bool(set(bd.flags) & set(bd.border))) and cells <= set(bd.border)
        assert bool(_places(client, s, "reptile-house")) == may
    rock = next(c for c in bd.cells if bd.terrain[c] != "plain" and c not in bd.blocked)
    assert _post_edit(client, step, "build", {"type": "size-1", "x": rock[0], "y": rock[1], "rotation": 0}).status_code == 422
    x, y, k = _places(client, step, "meerkat")[0]
    one = _edit(client, step, "build", type="meerkat", x=x, y=y, rotation=k)
    assert _me(one)["sponsors"] == ["S243"] and "S243" not in one["engine_state"]["main_deck"] and _me(one)["money"] == 25 and _me(one)["appeal"] == 0
    assert _post_edit(client, one, "build", {"type": "size-1", "x": x, "y": y, "rotation": 0}).status_code == 422       # (occupied)
    assert _post_edit(client, one, "build", {"type": "meerkat", "x": x, "y": y, "rotation": 0}).status_code == 422
    built = _me(one)["buildings"][0]
    legal = _places(client, one, "meerkat", built["id"])                                        # (one that is dragged follows the same rules)
    X, Y, K = legal[-1]
    assert (X, Y, K) != (x, y, k) and all(_post_edit(client, one, "move", {"id": built["id"], "x": a, "y": b, "rotation": c}).status_code == 422 for a, b, c in [q for q in spots("meerkat") if q not in legal][::40])
    moved = _edit(client, one, "move", id=built["id"], x=X, y=Y, rotation=K)
    assert [(b["x"], b["y"], b["rotation"]) for b in _me(moved)["buildings"]] == [(X, Y, K)]
    gone = _edit(client, moved, "demolish", id=built["id"])
    assert _me(gone)["buildings"] == [] and _me(gone)["sponsors"] == [] and gone["engine_state"]["main_discard"] == ["S243"]
    card = _edit(client, moved, "discard", zone="sponsors", card="S243")
    assert _me(card)["buildings"] == [] and _me(card)["sponsors"] == []


def test_an_edit_in_the_middle_of_an_action_leaves_the_action_open(client):
    step = _new(client, mw=False)["steps"][-1]
    step = _edit(client, step, "set_value", field="x_tokens", value=5)
    order = ["build", "cards", "animals", "association", "sponsors"]
    step = _edit(client, step, "reorder", order=order)
    step = _play(client, step, "choose_action_card", type="build", spend=4)
    step = _edit(client, step, "set_value", field="money", value=100)
    step = _edit(client, step, "reorder", order=order[::-1])
    assert step["engine_state"]["prompt"]["kind"] == "build_place"
    a = next(a for a in step["actions"] if a["kind"] == "place_building" and a["args"]["type"] == "size-5")
    step = _play(client, step, "place_building", **a["args"])
    assert _me(step)["money"] <= 100 and len(_me(step)["buildings"]) == 1


def test_a_setup_game_starts_on_a_placeholder_map_and_any_map_can_be_shown(client):
    r = client.post("/api/sandbox/new", json={"marine_worlds": True, "setup": True})
    assert r.status_code == 200 and r.json()["setup"] == {"stage": "map"} and r.json()["maps"][0]["id"] == "1"
    assert client.get("/api/sandbox/map/12").json()["id"] == "12" and client.get("/api/sandbox/map/nope").status_code == 404


def test_every_map_is_available_with_or_without_marine_worlds(client):
    base = {m["id"] for m in client.get("/api/sandbox/maps?marine_worlds=false&pack1=true&pack2=true").json()["maps"]}
    assert base == {m["id"] for m in client.get("/api/sandbox/maps?marine_worlds=true&pack1=true&pack2=true").json()["maps"]} and "12" in base
    r = client.post("/api/sandbox/new", json={"marine_worlds": False, "maps": ["12"], "map_options": {"pack1": True, "pack2": True}})
    assert r.status_code == 200, r.text


def test_a_snap_can_be_taken_back_and_the_confirm_that_replenishes_the_display_cannot(client):
    """The sandbox plays turns like a live game: the snap itself reveals nothing (the display is replenished when the turn is confirmed), so it is reversible; the confirm is not."""
    step = _new(client, mw=False)["steps"][-1]
    for i in range(6):
        step = _edit(client, step, "display_add", index=i)
    step = _edit(client, step, "reorder", order=["animals", "build", "association", "sponsors", "cards"])
    step = _play(client, step, "choose_action_card", type="cards", spend=0)
    snap = next(a for a in step["actions"] if a["kind"] == "take_cards" and a["args"].get("mode") == "snap")
    snapped = _play(client, step, "take_cards", **snap["args"])
    assert not snapped["irreversible"] and None in snapped["engine_state"]["display"]
    assert {"confirm_turn", "undo_last"} <= {a["kind"] for a in snapped["actions"]}
    confirm = _play(client, snapped, "confirm_turn")
    assert confirm["engine_state"]["display"] == [c for c in snapped["engine_state"]["display"] if c] + [None] and confirm["engine_state"]["active_player"] == 0


def test_the_sandbox_offers_the_maps_1_to_8_unless_the_options_add_more(client):
    ids = lambda q="": [m["id"] for m in client.get("/api/sandbox/maps?marine_worlds=true" + q).json()["maps"]]
    assert ids() == list("12345678")
    assert ids("&alt=include") == list("12345678") + [f"{n}a" for n in "12345678"] and ids("&alt=replace") == [f"{n}a" for n in "12345678"]
    assert ids("&pack1=true") == list("12345678") + ["9", "10"]
    refused = client.post("/api/sandbox/new", json={"marine_worlds": True, "maps": ["11"]})                 # (map 11 is in pack 2)
    assert refused.status_code != 200


def test_the_display_is_never_replenished_from_the_deck(client):
    """Random turns (snaps, breaks, waves, shark attacks ...): no card of the deck comes into the display, and its gaps are closed when a turn is over."""
    import random
    from ark_nova.replay import sandbox
    for seed in (1, 2, 3):
        rnd, step = random.Random(seed), _new(client)["steps"][-1]
        for i in range(6):
            step = _edit(client, step, "display_add", index=i)
        for n in range(120):
            if step["state"]["phase"] == "over" or {a["kind"] for a in step["actions"]} <= {"undo_last", "restart_turn"}:          # (over, or an action that cannot be done: the player takes it back)
                break
            step = _full(client, step) if step.get("replenish") else step
            before = [c for c in step["engine_state"]["display"] if c]
            a = rnd.choice([a for a in step["actions"] if a["kind"] not in ("undo_last", "restart_turn")])
            step = sandbox.play(step["engine_state"], step["sandbox"], a)[-1]
            now = step["engine_state"]["display"]
            assert len(now) == 6 and {c for c in now if c} <= set(before), a
            if a["kind"] == "confirm_turn" and step["engine_state"]["prompt"]["kind"] == "choose_action_card":
                assert now == [c for c in now if c] + [None] * now.count(None)


def test_no_action_is_begun_before_the_display_is_full(client):
    step = _new(client)["steps"][-1]
    assert step["replenish"] and step["actions"] == []
    r = client.post("/api/sandbox/apply", json={"state": step["engine_state"], "meta": step["sandbox"], "action": {"player": 0, "kind": "choose_action_card", "args": {"type": "build", "spend": 0}}})
    assert r.status_code == 422
    full = _edit(client, step, "replenish")
    assert None not in full["engine_state"]["display"] and full["actions"] and "replenish" not in full and full["engine_state"]["config"]["manual_display"]
    assert _post_edit(client, full, "replenish", {}).status_code == 422
    gap = _edit(client, full, "display_remove", index=2)
    assert gap["replenish"] and _edit(client, gap, "display_add", index=2, card=None)["engine_state"]["main_deck"] is not None


def test_another_map_in_the_middle_takes_the_buildings_with_their_sponsors_and_nothing_else(client):
    step = _new(client)["steps"][-1]
    x, y, k = _places(client, step, "meerkat")[0]
    step = _edit(client, step, "build", type="meerkat", x=x, y=y, rotation=k)
    step = _edit(client, step, "add_hand", zone="hand")
    step = _edit(client, step, "add_tile", tile="partner", name="Africa")
    while step["engine_state"]["prompt"]["kind"] != "choose_action_card":
        step = _play(client, step, step["actions"][0]["kind"], **step["actions"][0]["args"])
    was = _me(step)
    new = _edit(client, step, "set_map", map="4")
    now = _me(new)
    assert now["map_id"] == "4" and now["buildings"] == [] and now["sponsors"] == [] and "S243" in new["engine_state"]["main_discard"] and new["engine_state"]["config"]["maps"] == ["4", "4"]
    assert all(now[f] == was[f] for f in ("money", "hand", "animals", "tokens", "action_cards", "conservation", "reputation", "x_tokens"))
    assert _post_edit(client, new, "set_map", {"map": "nope"}).status_code == 422
    going = _play(client, new, "choose_action_card", type="build", spend=0)
    assert _post_edit(client, going, "set_map", {"map": "1"}).status_code == 422


def test_the_cards_stored_in_the_caves_are_discarded_with_the_map(client):
    step = _new(client, maps=("11",))["steps"][-1]
    state = GameState.from_dict(step["engine_state"])
    kept = [state.main_deck.pop(0) for _ in range(2)]
    state.players[0].stored = list(kept)
    new = _edit(client, {**step, "engine_state": state.to_dict()}, "set_map", map="4")
    assert _me(new)["stored"] == [] and new["engine_state"]["main_discard"] == kept


def test_the_cards_action_draws_the_cards_the_player_chose(client):
    step = _edit(client, _new(client, mw=False)["steps"][-1], "reorder", order=["animals", "build", "association", "sponsors", "cards"])
    step = _play(client, step, "choose_action_card", type="cards", spend=0)
    a = next(a for a in step["actions"] if a["kind"] == "take_cards" and a["args"]["mode"] == "deck")
    n, deck = a["args"]["count"], step["engine_state"]["main_deck"]
    assert n > 1
    def draw(cards):
        return client.post("/api/sandbox/apply", json={"state": step["engine_state"], "meta": step["sandbox"], "action": {"player": 0, "kind": "take_cards", "args": a["args"], "draw": cards}})
    r = draw([None] * (n - 1) + [deck[40]])
    assert r.status_code == 200, r.text
    new = r.json()["steps"][0]["engine_state"]
    assert new["players"][0]["hand"] == [*deck[:n - 1], deck[40]] and new["main_deck"] == [k for k in deck[n - 1:] if k != deck[40]]
    assert draw([deck[40]] * n).status_code == 422 and draw([None] * (n - 1) + ["S999"]).status_code == 422 and draw([deck[40]] * (n + 1)).status_code == 422


def _sent(client, step, action, **extra):
    return client.post("/api/sandbox/apply", json={"state": step["engine_state"], "meta": step["sandbox"], "action": {k: action[k] for k in ("player", "kind", "args")} | extra})


def test_a_move_that_draws_asks_first_and_brings_the_chosen_cards(client):
    """Every kind of draw, as pending effects of a turn: a card off the deck, Hunter (revealed cards), a targeted draw (a person sponsor), Scavenging, Adapt."""
    from ark_nova import data
    from ark_nova.engine.state import Prompt
    from ark_nova.replay import sandbox
    base = GameState.from_dict(_full(client, _new(client)["steps"][-1])["engine_state"])
    for _ in range(6):
        base.main_discard.append(base.main_deck.pop(5))
    meta = _new(client)["steps"][-1]["sandbox"]
    person = lambda k: k[0] == "S" and data.cards_by_key()[k].get("type") == "HUMAN"
    cases = {"draw": ({"kind": "take", "source": "x", "optional": False}, "main_deck", 1), "reveal": ({"kind": "reveal", "source": "S245", "x": 4, "filter": "any", "optional": False, "player": 0}, "main_deck", 4),
             "search": ({"kind": "search_sponsor", "person": True, "optional": False, "player": 0}, "main_deck", 1), "discard": ({"kind": "scavenge", "source": "A402", "x": 3, "optional": False, "player": 0}, "main_discard", 3),
             "endgame": ({"kind": "adapt", "source": "A402", "n": 2, "optional": False, "player": 0}, "endgame_deck", 2)}
    for kind, (effect, pile, n) in cases.items():
        state = GameState.from_dict(base.to_dict())
        state.current_action = {"seat": 0, "type": "animals", "strength": 5}
        state.prompt = Prompt(kind="effects", player=0, args={"pending": [effect], "resume": {"kind": "end", "seat": 0}})
        step = sandbox.payload(state, "", meta)
        a = next(a for a in step["actions"] if a["kind"] in ("take_cards", "choose_effect") and a["args"].get("mode", "deck") == "deck")
        slots = _sent(client, step, a, ask=True).json()["draw"]
        assert [s["kind"] for s in slots] == [kind] * n, kind
        pool = slots[0].get("only") or getattr(state, pile)
        assert kind != "search" or all(person(k) for k in pool)
        pick = pool[-1]
        r = _sent(client, step, a, draw=[pick] + [None] * (n - 1))
        assert r.status_code == 200, (kind, r.text)
        new = GameState.from_dict(r.json()["steps"][0]["engine_state"])
        effect_now = ((new.prompt.args or {}).get("pending") or [{}])[0] if new.prompt else {}
        where = {"draw": new.players[0].hand, "search": new.players[0].hand, "reveal": new.main_deck[:4], "discard": effect_now.get("cards") or [], "endgame": new.endgame_deck[:2]}[kind]
        assert pick in where and len(where) == n, kind
        assert _sent(client, step, a, draw=["S999"] * n).status_code == 422
        assert "steps" in _sent(client, step, a).json()
    step = _full(client, _new(client)["steps"][-1])
    assert "steps" in _sent(client, step, next(a for a in step["actions"] if a["kind"] == "choose_action_card"), ask=True).json()          # (nothing is drawn: played at once)


def test_the_player_can_replenish_the_display_between_two_snaps(client):
    from ark_nova.engine.state import Prompt
    from ark_nova.replay import sandbox
    step = _full(client, _new(client, mw=False)["steps"][-1])
    state = GameState.from_dict(step["engine_state"])
    state.current_action = {"seat": 0, "type": "animals", "strength": 5}
    state.prompt = Prompt(kind="effects", player=0, args={"pending": [{"kind": "take", "source": "A402", "snap": True, "pair": True, "optional": False, "player": 0}], "resume": {"kind": "end", "seat": 0}})
    state.display[2] = None
    left, top = [c for c in state.display if c], state.main_deck[0]
    step = sandbox.payload(state, "", step["sandbox"])
    a = next(a for a in step["actions"] if a["args"].get("refill"))
    assert _sent(client, step, a, ask=True).json()["steps"][0]["engine_state"]["display"] == [*left, top]
    new = _sent(client, step, a).json()["steps"][0]
    assert new["engine_state"]["display"] == [*left, top] and new["engine_state"]["config"]["manual_display"] and "replenished" in new["label"]


def test_an_animal_put_into_the_zoo_brings_only_its_icons(client):
    step = _full(client, _new(client)["steps"][-1])
    key = next(k for k in step["engine_state"]["main_deck"] if k[0] == "A")
    out = _edit(client, step, "add_played", zone="animals", card=key)
    me, old = _me(out), _me(step)
    assert me["animals"] == [key] and key not in out["engine_state"]["main_deck"] and me["icons"] != old["icons"]
    assert all(me[f] == old[f] for f in ("money", "appeal", "conservation", "reputation", "buildings", "hand")) and out["engine_state"]["prompt"] == step["engine_state"]["prompt"]
    assert _post_edit(client, out, "add_played", {"zone": "animals", "card": key}).status_code == 422          # (it is in the zoo already)
    assert _post_edit(client, out, "add_played", {"zone": "sponsors", "card": key}).status_code == 422


def test_every_sponsor_can_be_put_into_the_zoo_and_the_turn_goes_on_after_its_effects(client):
    step = _full(client, _new(client)["steps"][-1])
    st = step["engine_state"]
    for key in sorted(k for k in st["main_deck"] + st["display"] if k[0] == "S"):
        out = _edit(client, step, "add_played", zone="sponsors", card=key)
        assert _me(out)["sponsors"] == [key] and key not in _me(out)["hand"], key
        assert _me(out)["money"] >= _me(step)["money"], key                                                      # (it costs nothing)
        if out["engine_state"]["prompt"]["kind"] != "effects":
            assert out["engine_state"]["current_action"] is None and out["engine_state"]["prompt"]["kind"] == "choose_action_card", key
        else:
            assert any(a["kind"] not in sandbox.TAKE_BACK for a in out["actions"]), key


def test_the_effects_of_a_sponsor_put_into_the_zoo_are_taken_one_by_one(client):
    step = _full(client, _new(client)["steps"][-1])
    out = _edit(client, step, "add_played", zone="sponsors", card="S261")                                      # Guided School Tours: 1 appeal, 1 conservation
    assert len(out["engine_state"]["prompt"]["args"]["pending"]) == 2
    more = _edit(client, out, "add_played", zone="sponsors", card="S273")                                      # another one while they wait: its effects join them
    assert _me(more)["sponsors"] == ["S261", "S273"] and len(more["engine_state"]["prompt"]["args"]["pending"]) > 2
    for _ in range(8):
        if out["engine_state"]["prompt"]["kind"] != "effects":
            break
        a = next(a for a in out["actions"] if a["kind"] == "choose_effect")
        out = _play(client, out, "choose_effect", **a["args"])
    assert out["engine_state"]["prompt"]["kind"] == "choose_action_card" and out["engine_state"]["current_action"] is None
    assert _me(out)["appeal"] == _me(step)["appeal"] + 1 and _me(out)["conservation"] == _me(step)["conservation"] + 1
