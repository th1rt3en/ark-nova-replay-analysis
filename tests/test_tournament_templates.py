"""Work package T9 (docs/tournament_revamp_plan.md): the template library. Every template is built and played through with scripted results (an admin sets the
result of every game), with admin overrides in the middle of the run: a game voided and played again, a walkover in the last stage. The run must reach a winner."""
import random

import pytest

from ark_nova.tournaments import templates
from test_tournament_structure import Cup, _ok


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
    n = players or templates.TEMPLATES[key]["players"]
    t = _ok(w.admin.post("/api/tournaments/from_template", json={"template": key}))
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


@pytest.mark.parametrize("key", sorted(templates.TEMPLATES))
def test_every_template_plays_through(key):
    _run(key)


def test_the_templates_are_listed_and_need_an_admin():
    w = Cup()
    got = _ok(w.admin.get("/api/tournaments/templates"))["templates"]
    assert {x["key"] for x in got} == set(templates.TEMPLATES) and all(x["stages"] and x["based_on"] for x in got)
    assert all(x["open_signup"] == x["based_on"][0].startswith("Ostrich Owlympics") for x in got)   # (Emu Cup has a fixed number of players, Ostrich Owlympics takes who signs up)
    assert len(got) == 8                                                                       # (one per distinct format, owner 2026-12-17)
    assert w.alice.get("/api/tournaments/templates").status_code == 403
    assert w.admin.post("/api/tournaments/from_template", json={"template": "nope"}).status_code == 404
    t = _ok(w.admin.post("/api/tournaments/from_template", json={"template": "league_bo3_top4", "name": "Ostrich Owlympics (August 2027)"}))
    assert t["name"] == "Ostrich Owlympics (August 2027)" and t["settings"]["marine_worlds"] is True and len(t["stage_ids"]) == 2


def test_every_template_previews():
    w = Cup()
    for key, tpl in templates.TEMPLATES.items():
        p = _ok(w.admin.post("/api/tournaments/preview", json={"stages": tpl["stages"], "players": tpl["players"], "settings": tpl["settings"]}))
        assert p["stages"][0]["players"] == tpl["players"] and p["stages"][-1]["series"] >= 1, key
