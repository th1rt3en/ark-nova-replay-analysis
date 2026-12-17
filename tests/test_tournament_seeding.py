"""Seeding, work package T6 (docs/tournament_revamp_plan.md section 11): the windows (a BGA season, a month, a range), peak / Emu Elo from one lookup (a fake here: the
real one is a BigQuery query), the platform rating, the admin's order, ranks with ties and the unseeded last, and over the routes the seeds stored with their definition."""
import pytest

from ark_nova.tournaments import seeding
from test_tournament_stages import _seeded_cup
from test_tournament_structure import Cup, _ok

SEASONS = [{"name": "Season 21", "start": "2026-07-01T00:00:00Z", "end": "2026-10-01T00:00:00Z"}]


def test_windows_and_definitions():
    assert seeding.window_of({"month": "2026-12"}, []) == {"kind": "month", "label": "December 2026", "start": "2026-12-01T00:00:00+00:00", "end": "2027-01-01T00:00:00+00:00"}
    assert seeding.window_of({"season": "Season 21"}, SEASONS)["end"] == "2026-10-01T00:00:00+00:00"
    assert seeding.window_of({"from": "2026-11-01T00:00:00+01:00", "to": "2026-11-15"}, [])["start"] == "2026-10-31T23:00:00+00:00"
    for bad in ({"season": "Season 99"}, {"month": "2026-13"}, {"from": "2026-11-02", "to": "2026-11-01"}, {}):
        with pytest.raises(seeding.SeedError):
            seeding.window_of(bad, SEASONS)
    d = seeding.check({"source": "emu_elo", "window": {"season": "Season 21"}}, SEASONS)
    assert d["label"] == "Emu Elo (mean of the peak and the current BGA Elo), Season 21"
    with pytest.raises(seeding.SeedError):
        seeding.check({"source": "manual", "order": []}, [])
    assert seeding.bga_id("84390486") == 84390486 and seeding.bga_id("P12") is None


def test_peak_emu_and_platform_values_and_the_ranks():
    asked = []

    def history(ids, start, end):
        asked.append((sorted(ids), start, end))
        return {"11": {"peak": 640.0, "current": 600.0}, "22": {"peak": 610.0, "current": 690.0}, "33": {"peak": None, "current": 500.0}}
    accounts = ["11", "22", "33", "P4"]
    peak = seeding.values(seeding.check({"source": "bga_peak", "window": {"month": "2026-11"}}, []), accounts, history)
    assert peak == {"11": 640.0, "22": 610.0, "33": None, "P4": None} and asked[0][0] == [11, 22, 33]                   # (one lookup; a platform-only account is not asked)
    emu = seeding.values(seeding.check({"source": "emu_elo", "window": {"month": "2026-11"}}, []), accounts, history)
    assert emu == {"11": 620.0, "22": 650.0, "33": None, "P4": None}
    assert seeding.ranks(emu, accounts) == {"22": 1, "11": 2, "33": None, "P4": None}
    assert seeding.ranks({"a": 5.0, "b": 7.0, "c": 5.0}, ["c", "a", "b"]) == {"b": 1, "c": 2, "a": 3}                 # (ties keep the sign-up order)
    plat = seeding.values({"source": "platform_elo"}, ["x", "y"], ratings=lambda ids: {"x": (512.0, 3, 1)})
    assert plat == {"x": 512.0, "y": None}
    with pytest.raises(seeding.SeedError) as e:
        seeding.values(seeding.check({"source": "bga_peak", "window": {"month": "2026-11"}}, []), accounts, None)
    assert e.value.code == "no_bga"


def test_seeds_over_the_routes_are_stored_with_their_definition():
    w = _seeded_cup()
    assert _ok(w.admin.get(f"/api/tournaments/{w.tid}/seed_sources"))["bga"] is False
    assert w.admin.post(f"/api/tournaments/{w.tid}/seeds", json={"definition": {"source": "bga_peak", "window": {"month": "2026-11"}}}).json()["status"] == "no_bga"
    w.ms.bga_history = lambda ids, start, end: {}
    r = _ok(w.admin.post(f"/api/tournaments/{w.tid}/seeds", json={"definition": {"source": "bga_peak", "window": {"month": "2026-11"}}}))
    assert all(e["seed"] is None for e in r["entrants"])                           # (the test accounts have no BGA id: nobody is seeded, they go last)
    for name, rating in (("Alice", 480.0), ("Bobby", 530.0), ("Catty", 505.0)):
        w.store._accounts[w.id_of(name)] = w.store._accounts[w.id_of(name)].__class__(**{**w.store._accounts[w.id_of(name)].__dict__, "rating": rating})
    r = _ok(w.admin.post(f"/api/tournaments/{w.tid}/seeds", json={"definition": {"source": "platform_elo"}, "reason": "the platform rating this time"}))
    by = {e["username"]: e for e in r["entrants"]}
    assert [by[n]["seed"] for n in ("Bobby", "Catty", "Alice")] == [1, 2, 3] and by["Bobby"]["seed_value"] == 530.0 and by["Bobby"]["seed_source"]["source"] == "platform_elo"
    r = _ok(w.admin.post(f"/api/tournaments/{w.tid}/seeds", json={"definition": {"source": "manual", "order": ["danny", "Alice"]}}))
    assert [(e["username"], e["seed"]) for e in r["entrants"]][:2] == [("Danny", 1), ("Alice", 2)] and {e["seed"] for e in r["entrants"][2:]} == {None}
    assert w.admin.post(f"/api/tournaments/{w.tid}/seeds", json={"definition": {"source": "manual", "order": ["Nobody"]}}).json()["status"] == "not_entrant"
    assert w.alice.post(f"/api/tournaments/{w.tid}/seeds", json={"definition": {"source": "platform_elo"}}).status_code == 403
    actions = [a["action"] for a in _ok(w.admin.get(f"/api/tournaments/{w.tid}/audit"))["audit"]]
    assert actions.count("seeds_computed") == 3


def test_nobody_to_seed():
    w = Cup()
    assert w.admin.post(f"/api/tournaments/{w.tid}/seeds", json={"definition": {"source": "platform_elo"}}).json()["status"] == "no_entrants"
