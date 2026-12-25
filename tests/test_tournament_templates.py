"""The templates an admin saves from a tournament, and full runs of common formats (tournament_formats.json) with scripted results (an admin sets the result of every
game), a game voided and played again and a walkover in the last stage. A run must reach a winner."""
import json
import random
from pathlib import Path

import pytest

from test_tournament_structure import Cup, _ok

FORMATS = json.loads(Path(__file__).with_name("tournament_formats.json").read_text())      # (common formats: settings and stages, a stage names an earlier one by its place)


def _open_matches(d, stage):
    sids = set(stage["series_ids"])
    return [m for s in d["series"] if s["id"] in sids for m in s["matches"] if m["status"] == "open"]


def _settled(w, tid, st):
    """What an admin does with a tie at the cut of a playoff: takes the table's order as it stands (the tied players in the order shown) and draws with that list."""
    d = _ok(w.admin.get(f"/api/tournaments/{tid}"))
    src = next(x for x in d["stages"] if x["id"] == st["config"]["from"])
    names = {e["account_a"]: e["username"] for e in d["entrants"]}
    out = []
    for tbl in src["standings"]:
        out += [names[r["account"]] for r in sorted(tbl["rows"], key=lambda r: r["rank"])][:st["config"]["top"]]
    return out


def _run(key, players=None, seed=1):
    w = Cup()
    rnd = random.Random(seed)
    n = players or FORMATS[key]["players"]
    t = _build(w, key)
    names = ["Alice", "Bobby", "Catty", "Danny"] + [f"Plyr{i:03d}" for i in range(n - 4)]
    for i, name in enumerate(names):
        if i >= 4:
            w.browser(name)
        _ok(w.admin.post(f"/api/tournaments/{t['id']}/entrants", json={"player": name, "seed": i + 1}))
    voided = walkover = False
    stages = _ok(w.admin.get(f"/api/tournaments/{t['id']}"))["stages"]
    for k, st in enumerate(stages):
        r = w.admin.post(f"/api/stages/{st['id']}/draw", json={})
        if st["type"] == "tiebreak" and r.status_code != 200:
            assert r.json()["status"] == "no_ties", r.text                       # (a tiebreak stage is drawn only when a tie needs it)
            continue
        if r.status_code == 409 and r.json()["status"] == "tied":                # (a shared place at the cut, after every tiebreaker: the admin settles it and draws with the list)
            r = w.admin.post(f"/api/stages/{st['id']}/draw", json={"players": _settled(w, t["id"], st)})
        assert r.status_code == 200, (key, st["name"], r.text)
        for _ in range(500):
            d = _ok(w.admin.get(f"/api/tournaments/{t['id']}"))
            stage = next(x for x in d["stages"] if x["id"] == st["id"])
            todo = _open_matches(d, stage)
            if not todo:
                break
            if k == len(stages) - 1 and not walkover and len(todo) > 1:     # (a walkover in the last stage)
                sid = todo[0]["series"]["id"]
                _ok(w.admin.post(f"/api/series/{sid}/override", json={"winner": "a", "walkover": True, "reason": "did not show"}))
                walkover = True
                continue
            for m in todo:
                _ok(w.admin.post(f"/api/matches/{m['id']}/override", json={"winner": rnd.choice("ab"), "reason": "scripted"}))
            if not voided:                                                     # (a game voided after it was set: it opens again and is played again)
                m = todo[0]
                _ok(w.admin.post(f"/api/matches/{m['id']}/override", json={"winner": "void", "reason": "replay agreed"}))
                voided = True
        else:
            raise AssertionError(f"{key}: the stage {st['name']} never ended")
        done = _ok(w.admin.get(f"/api/tournaments/{t['id']}"))
        stage = next(x for x in done["stages"] if x["id"] == st["id"])
        mine = [s for s in done["series"] if s["id"] in set(stage["series_ids"])]
        assert mine and all(s["status"] == "finished" or s.get("bye") for s in mine), (key, st["name"], [s["status"] for s in mine])
        for tbl in stage.get("standings") or []:
            assert tbl["complete"], (key, st["name"])
    last = [s for s in done["series"] if s["id"] in set(stage["series_ids"])]
    final = max(last, key=lambda s: (s.get("round") or 0))
    assert final["winner"] in ("a", "b"), (key, final)
    assert voided
    return done


@pytest.mark.parametrize("key", sorted(FORMATS))
def test_every_format_plays_through(key):
    _run(key)


def _build(w, key, **kw):
    f = FORMATS[key]
    return _ok(w.admin.post("/api/tournaments/build", json={"name": key, "settings": f["settings"], "stages": f["stages"], "players": f["players"], **kw}))


def test_there_are_no_templates_until_an_admin_saves_one():
    w = Cup()
    assert _ok(w.admin.get("/api/tournaments/templates"))["templates"] == []
    assert w.alice.get("/api/tournaments/templates").status_code == 403
    assert w.admin.get("/api/tournaments/templates/TPnope").status_code == 404
    t = _build(w, "league_bo3_top4")
    assert w.alice.post(f"/api/tournaments/{t['id']}/template", json={"name": "Mine"}).status_code == 403
    saved = _ok(w.admin.post(f"/api/tournaments/{t['id']}/template", json={"name": "Our league"}))
    assert w.admin.post(f"/api/tournaments/{t['id']}/template", json={"name": "our LEAGUE"}).status_code == 409
    row, = _ok(w.admin.get("/api/tournaments/templates"))["templates"]
    assert (row["key"], row["name"], [s["type"] for s in row["stages"]]) == (saved["key"], "Our league", ["league", "playoff"])
    assert w.alice.post(f"/api/tournaments/templates/{saved['key']}/delete", json={}).status_code == 403
    _ok(w.admin.post(f"/api/tournaments/templates/{saved['key']}/delete", json={}))
    assert _ok(w.admin.get("/api/tournaments/templates"))["templates"] == [] and w.admin.get(f"/api/tournaments/templates/{saved['key']}").status_code == 404
    assert _ok(w.admin.get(f"/api/tournaments/{t['id']}"))["tournament"]["id"] == t["id"]     # (the tournament stays)


@pytest.mark.parametrize("key", sorted(FORMATS))
def test_a_saved_template_makes_the_same_tournament_again(key):
    w = Cup()
    t = _build(w, key)
    saved = _ok(w.admin.post(f"/api/tournaments/{t['id']}/template", json={"name": key}))
    tpl = _ok(w.admin.get(f"/api/tournaments/templates/{saved['key']}"))
    again = _ok(w.admin.post("/api/tournaments/build", json={"name": "Again", "settings": tpl["settings"], "stages": tpl["stages"], "players": FORMATS[key]["players"]}))
    assert again["settings"] == t["settings"] and not set(again["stage_ids"]) & set(t["stage_ids"])
    second = _ok(w.admin.get("/api/tournaments/templates/" + _ok(w.admin.post(f"/api/tournaments/{again['id']}/template", json={"name": "Second"}))["key"]))
    assert second["stages"] == tpl["stages"]                                                   # (the stages name each other by place: the same list from both)
