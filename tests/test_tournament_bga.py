"""Series played on BGA (docs/tournament_bga_play.md, `tournaments/bgaplay.py`): a player reports the table, the other confirms or disputes, an admin settles; a table the
index knows counts at once; a report nobody answers counts after 48 hours. And the archive (`tournaments/archive.py`): an edition from the organizers' sheets becomes a
finished tournament with its standings, its bracket, the players by BGA id, and a circuit page with the yearly summary."""
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from ark_nova.accounts.store import Account
from ark_nova.tournaments import archive, bgaplay
from test_tournament_structure import Cup, _ok


def _bga_series(w, fmt="Bo3"):
    s = w.series("Alice", "Bobby", fmt)
    return s, s["matches"][0]["id"]


def test_parse_table_takes_a_link_or_a_number():
    assert bgaplay.parse_table("https://boardgamearena.com/table?table=941197851") == "941197851"
    assert bgaplay.parse_table("https://boardgamearena.com/10/arknova?table=941197851&x=1") == "941197851"
    assert bgaplay.parse_table(" 941197851 ") == "941197851"
    for bad in ("", "https://boardgamearena.com/player?id=1", "abc"):
        with pytest.raises(Exception):
            bgaplay.parse_table(bad)


def test_a_player_reports_the_other_confirms_and_the_series_goes_on():
    w = Cup()
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"settings": {"venue": "bga"}}))
    s, mid = _bga_series(w)
    m = _ok(w.alice.get(f"/api/matches/{mid}"))
    assert m["venue"] == "bga" and m["you"]["can_report"] and not m["you"]["can_ready"]
    assert w.alice.post(f"/api/matches/{mid}/ready", json={}).json()["status"] == "on_bga"
    assert w.cat.post(f"/api/matches/{mid}/bga_report", json={"table": "123456789", "winner": "a"}).status_code == 403
    m = _ok(w.alice.post(f"/api/matches/{mid}/bga_report", json={"table": "https://boardgamearena.com/table?table=123456789", "winner": "a", "scores": {"a": 120, "b": 99}}))
    assert m["status"] == "open" and m["report"]["status"] == "pending" and m["report"]["table"] == "123456789"
    assert m["you"]["can_withdraw"] and not m["you"]["can_answer"]
    assert "bga_report" in w.inbox("Bobby")
    assert w.alice.post(f"/api/matches/{mid}/bga_answer", json={"accept": True}).json()["status"] == "own_report"
    b = _ok(w.bob.get(f"/api/matches/{mid}"))
    assert b["you"]["can_answer"] and not b["you"]["can_withdraw"]
    done = _ok(w.bob.post(f"/api/matches/{mid}/bga_answer", json={"accept": True}))
    assert done["status"] == "finished" and done["result"]["venue"] == "bga" and done["result"]["winner_side"] == "a"
    assert done["result"]["bga_url"].endswith("table=123456789") and done["result"]["replay_url"] is None      # (the test index has no log of the table: no Replay link)
    assert [p["score"] for p in done["result"]["players"]] == [120, 99] and done["result"]["reported"]["confirmed_by"] == w.id_of("Bobby")
    sv = _ok(w.admin.get(f"/api/series/{s['id']}"))
    assert sv["score"] == {"a": 1, "b": 0} and sv["matches"][1]["status"] == "open"
    nxt = sv["matches"][1]["id"]
    assert w.bob.post(f"/api/matches/{nxt}/bga_report", json={"table": "123456789", "winner": "b"}).json()["status"] == "table_used"
    mine = _ok(w.bob.get("/api/tournaments/mine"))["series"][0]["action"]
    assert mine["kind"] == "report" and "report the table" in mine["text"]


def test_a_dispute_waits_for_an_admin_and_the_reporter_can_take_a_report_back():
    w = Cup()
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"settings": {"venue": "bga"}}))
    s, mid = _bga_series(w)
    _ok(w.alice.post(f"/api/matches/{mid}/bga_report", json={"table": "555555", "winner": "a"}))
    m = _ok(w.alice.post(f"/api/matches/{mid}/bga_answer", json={"accept": False}))
    assert m["report"] is None and m["status"] == "open"
    _ok(w.alice.post(f"/api/matches/{mid}/bga_report", json={"table": "555555", "winner": "a"}))
    m = _ok(w.bob.post(f"/api/matches/{mid}/bga_answer", json={"accept": False, "reason": "I won that one"}))
    assert m["report"]["status"] == "disputed" and m["report"]["dispute"] == "I won that one" and "bga_dispute" in w.inbox("Alice")
    adm = _ok(w.admin.get(f"/api/matches/{mid}"))
    assert adm["you"]["can_answer"] and adm["you"]["can_report"]
    fixed = _ok(w.admin.post(f"/api/matches/{mid}/bga_report", json={"table": "555555", "winner": "b", "reason": "checked the table"}))
    assert fixed["status"] == "finished" and fixed["result"]["winner_side"] == "b" and fixed["result"]["reported"]["by_admin"]
    corrected = _ok(w.admin.post(f"/api/matches/{mid}/bga_report", json={"table": "555556", "winner": "a", "reason": "wrong table"}))   # (an admin corrects a result)
    assert corrected["result"]["game_id"] == "555556" and corrected["result"]["winner_side"] == "a"
    assert _ok(w.admin.get(f"/api/series/{s['id']}"))["score"] == {"a": 1, "b": 0}


def test_a_report_nobody_answers_counts_after_48_hours():
    w = Cup()
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"settings": {"venue": "bga"}}))
    s, mid = _bga_series(w, "Bo1")
    _ok(w.bob.post(f"/api/matches/{mid}/bga_report", json={"table": "777777", "winner": "b"}))
    assert w.ms.tick()["bga_accepted"] == 0
    w.now[0] += 49 * 3600
    assert w.ms.tick()["bga_accepted"] == 1
    m = _ok(w.alice.get(f"/api/matches/{mid}"))
    assert m["status"] == "finished" and m["result"]["reported"]["auto"]
    assert _ok(w.admin.get(f"/api/series/{s['id']}"))["winner"] == "b"


def test_a_table_the_index_knows_counts_at_once_and_a_wrong_one_is_refused():
    w = Cup()
    _ok(w.admin.post(f"/api/tournaments/{w.tid}", json={"settings": {"venue": "bga"}}))
    for name, bga in (("Xenia", "90000001"), ("Yusuf", "90000002")):                # (accounts made with a BGA id have it as their id)
        draft = Account("", "new", name, name.lower(), "x", "", "2026-12-18T10:00:00", "")
        w.store.create_account(replace(draft, email=f"{name.lower()}@example.com", email_lower=f"{name.lower()}@example.com"), bga)
    s = w.series("Xenia", "Yusuf", "Bo3")
    mid = s["matches"][0]["id"]
    tables = {"111111": {"players": ["90000001", "90000002"], "maps": {"90000001": "1a", "90000002": "4a"}, "winner": "90000002"},
              "222222": {"players": ["90000001", "12345"], "maps": {}, "winner": None}}
    w.ms.bga_lookup = tables.get
    x = w.store.by_id("90000001")
    with pytest.raises(Exception) as e:
        w.ms.report_bga(x, mid, "222222", "a")
    assert e.value.code == "wrong_table"
    with pytest.raises(Exception) as e:
        w.ms.report_bga(x, mid, "111111", "a")
    assert e.value.code == "winner_mismatch"
    m = w.ms.report_bga(x, mid, "111111")                                           # (no winner given: the index says)
    assert m["status"] == "finished" and m["result"]["winner_side"] == "b" and m["result"]["reported"]["verified"]
    assert [p["map"] for p in m["result"]["players"]] == ["1a", "4a"]
    m2 = w.ms.report_bga(x, s["matches"][1]["id"], "333333", "a")                     # (not in the index: waits for the other player)
    assert m2["report"]["status"] == "pending" and not m2["report"]["verified"]


# ---- the archive ----------------------------------------------------------------------------------------------------------------------
def _edition():
    """A small Ostrich month: a Bo3 knockout of four players (one walkover recorded in the sheet), and a Swiss of Bo2s before it."""
    g = lambda t, a, b, w, n=None: {"table": t, "score": [a, b], "winner": w, "turns": "30", "maps": ["1a", "4a"], "row": 0, **({"names": n} if n else {})}
    sw = [{"code": "1", "a": "Ann", "b": "Ben", "ids": ["11", "12"], "ctx": {"Round": "MD1"}, "games": [g("900001", 120, 100, 0), g("900002", 90, 110, 1)], "score": [1, 1], "notes": []},
          {"code": "2", "a": "Cid", "b": "Dot", "ids": ["13", "14"], "ctx": {"Round": "MD1"}, "games": [g("900003", 120, 100, 0), g("900004", 130, 100, 0)], "score": [2, 0], "notes": []}]
    ko = [{"code": "3", "a": "Ann", "b": "Dot", "ids": ["11", "14"], "ctx": {"Round": "SF"}, "games": [g("900005", 120, 100, 0), g("900006", 120, 100, 0)], "score": [2, 0], "notes": []},
          {"code": "4", "a": "Cid", "b": "Ben", "ids": ["13", "12"], "ctx": {"Round": "SF"}, "games": [], "score": [0, 0], "recorded_score": [0, 2], "notes": ["Cid drops out"]},
          {"code": "5", "a": "Ann", "b": "Ben", "ids": ["11", "12"], "ctx": {"Round": "F"}, "games": [g("900007", 100, 120, 1), g("900008", 125, 125, 0), g("900009", 99, 130, 1)],
           "score": [1, 2], "notes": []}]
    ko[2]["games"][1]["tiebreak"] = True
    return {"key": "ostrich-2025-03", "circuit": "Ostrich Owlympics", "edition": "March 2025", "year": 2025, "month": 3, "source": "https://example.com/sheet",
            "players": {"11": "Ann", "12": "Ben", "13": "Cid", "14": "Dot"}, "aliases": {},
            "stages": [{"name": "Swiss", "kind": "swiss", "series": sw}, {"name": "Playoffs", "kind": "knockout", "series": ko}]}


def test_an_archived_edition_is_a_finished_tournament_with_its_tables_bracket_and_circuit():
    w = Cup()
    store = w.ms.docs._docs
    docs = archive.build(_edition(), store.reserve, "2026-12-18T10:00:00+00:00")
    archive.write(docs, store, "2026-12-18T10:00:00+00:00")
    tid = docs[0][1]
    assert archive.existing(store) == {"ostrich-2025-03": tid}
    d = _ok(w.cat.get(f"/api/tournaments/{tid}"))
    assert d["phase"] == "finished" and d["tournament"]["archived"]["source"] == "https://example.com/sheet" and d["tournament"]["settings"] == {"venue": "bga"}
    swiss, playoffs = d["stages"][0], d["stages"][1]
    assert swiss["type"] == "league" and playoffs["type"] == "single_elim" and [r["name"] for r in playoffs["rounds"]] == ["Semi-finals", "Final"]
    rows = swiss["standings"][0]["rows"]
    assert [(r["username"], r["points"]) for r in rows][:1] == [("Cid", 2)] and {r["username"] for r in rows} == {"Ann", "Ben", "Cid", "Dot"}
    by = {s["label"]: s for s in d["series"]}
    assert by["4"]["override"]["walkover"] and by["4"]["winner"] == "b" and by["4"]["score"] == {"a": 0, "b": 2}
    assert by["5"]["format"] == "Bo3" and by["5"]["winner"] == "b" and by["5"]["players"]["b"]["username"] == "Ben"
    g = by["5"]["matches"][0]["result"]
    assert g["bga_url"].endswith("900007") and g["players"][0]["map"] == "1a" and g["players"][1]["turns"] == 30
    assert {e["username"] for e in d["entrants"]} == {"Ann", "Ben", "Cid", "Dot"}
    lst = _ok(w.cat.get("/api/tournaments"))["tournaments"]
    row = next(t for t in lst if t["id"] == tid)
    assert row["archived"] and row["circuit"]["name"] == "Ostrich Owlympics" and row["phase"] == "finished"
    assert _ok(w.cat.get("/api/tournaments/circuits"))["circuits"] == [{"name": "Ostrich Owlympics", "kind": "month", "editions": 1, "years": [2025]}]
    v = _ok(w.cat.get("/api/tournaments/circuits/Ostrich Owlympics?year=2025"))
    assert v["editions"][0]["winner"]["username"] == "Ben" and v["editions"][0]["runner_up"]["username"] == "Ann" and v["months"] == [3]
    summ = {r["username"]: r for r in v["summary"]}
    assert summ["Ben"]["titles"] == 1 and summ["Ann"]["best"] == "Final" and summ["Dot"]["months"] == {"3": "Semi-finals"} and summ["Cid"]["months"] == {"3": "Semi-finals"}
    assert (summ["Ben"]["series_won"], summ["Ben"]["series_lost"], summ["Ben"]["series_drawn"]) == (2, 0, 1)
    assert [r["username"] for r in v["summary"]][0] == "Ben"
    assert w.cat.get("/api/tournaments/circuits/Nope").status_code == 404
    m = _ok(w.cat.get(f"/api/matches/{by['5']['match_ids'][0]}"))
    assert m["tournament"]["archived"] and not m["you"]["can_report"]


def test_a_player_who_signs_up_with_the_bga_id_gets_the_archived_history():
    w = Cup()
    store = w.ms.docs._docs
    ed = _edition()
    archive.write(archive.build(ed, store.reserve, "2026-12-18T10:00:00+00:00"), store, "2026-12-18T10:00:00+00:00")
    draft = Account("", "new", "AnnNew", "annnew", "x", "", "2026-12-18T10:00:00", "")
    w.store.create_account(replace(draft, email="ann@example.com", email_lower="ann@example.com"), "11")
    v = w.ms.circuit_view("Ostrich Owlympics", 2025)
    assert "AnnNew" in {r["username"] for r in v["summary"]} and "Ann" not in {r["username"] for r in v["summary"]}


def test_an_archived_edition_keeps_its_digest_and_page_until_an_admin_corrects_a_result():
    w = Cup()
    store = w.ms.docs._docs
    docs = archive.build(_edition(), store.reserve, "2026-12-18T10:00:00+00:00")
    archive.write(docs, store, "2026-12-18T10:00:00+00:00")
    tid = docs[0][1]
    _ok(w.cat.get("/api/tournaments"))
    dg = store.get("tournament", tid)[0]["archived"]["digest"]                 # (stored on the first read: a new process reads one document)
    assert dg["finish"]["12"] == "Winner" and dg["record"]["12"] == [2, 0, 1, 5, 2] and dg["phase"] == "finished"
    calls = []
    real = store.list
    store.list = lambda *a, **k: calls.append(a[0]) or real(*a, **k)
    _ok(w.cat.get("/api/tournaments/circuits/Ostrich Owlympics?year=2025"))
    assert "series" not in calls                                                 # (the circuit page reads the digests only)
    _ok(w.cat.get(f"/api/tournaments/{tid}"))
    calls.clear()
    page = _ok(w.cat.get(f"/api/tournaments/{tid}"))                            # (the page is kept in memory)
    assert "series" not in calls and "match" not in calls
    final = next(s for s in page["series"] if s["label"] == "5")
    _ok(w.admin.post(f"/api/series/{final['id']}/override", json={"winner": "a", "score": {"a": 2, "b": 1}, "reason": "the sheet was wrong"}))
    assert "digest" not in store.get("tournament", tid)[0]["archived"]
    v = _ok(w.cat.get("/api/tournaments/circuits/Ostrich Owlympics?year=2025"))
    assert v["editions"][0]["winner"]["username"] == "Ann"
    page = _ok(w.cat.get(f"/api/tournaments/{tid}"))
    assert next(s for s in page["series"] if s["label"] == "5")["winner"] == "a"


def test_the_list_page_is_one_answer_and_a_warm_server_reads_no_document():
    """GET /api/tournaments carries the cards, the circuits and the viewer's series; its documents stay in memory until this process writes one."""
    w = Cup()
    store = w.ms.docs._docs
    archive.write(archive.build(_edition(), store.reserve, "2026-12-18T10:00:00+00:00"), store, "2026-12-18T10:00:00+00:00")
    w.ms.__dict__.pop("_list_cache", None)                                       # (written past the service, as the import script does: the TTL covers that)
    first = _ok(w.alice.get("/api/tournaments"))
    assert w.tid in {t["id"] for t in first["tournaments"]} and first["mine"] == {"series": [], "tournaments": []}
    assert [c["name"] for c in first["circuits"]] == ["Ostrich Owlympics"] and first["circuits"][0]["editions"][0]["winner"]["username"] == "Ben"
    calls = []
    real_list, real_get = store.list, store.get
    store.list = lambda *a, **k: calls.append(("list", a[0])) or real_list(*a, **k)
    store.get = lambda *a, **k: calls.append(("get", a[0])) or real_get(*a, **k)
    again = _ok(w.cat.get("/api/tournaments"))
    assert calls == [] and again["tournaments"] == first["tournaments"]          # (warm: no store call at all)
    assert _ok(TestClient(w.app).get("/api/tournaments"))["mine"] is None
    s = w.series("Alice", "Bobby", "Bo1")                                         # (a write: the next list reads again and shows it at once)
    after = _ok(w.alice.get("/api/tournaments"))
    assert ("list", "series") in calls and [r["series"] for r in after["mine"]["series"]] == [s["id"]]


def test_a_bga_table_links_its_replay_only_when_its_log_is_collected_and_the_stored_result_is_not_changed():
    w = Cup()
    store = w.ms.docs._docs
    docs = archive.build(_edition(), store.reserve, "2026-12-18T10:00:00+00:00")
    archive.write(docs, store, "2026-12-18T10:00:00+00:00")
    tid = docs[0][1]
    asked = []
    w.ms.logged_tables = lambda ids: asked.append(set(ids)) or {"900007"}
    d = _ok(w.cat.get(f"/api/tournaments/{tid}"))
    final = next(s for s in d["series"] if s["label"] == "5")
    links = [m["result"]["replay_url"] for m in final["matches"]]
    assert links == ["/observation-tower?table=900007", None, None]
    assert all(m["result"]["bga_url"] for m in final["matches"])                            # (the BGA table is always linked)
    assert len(asked) == 1 and "900001" in asked[0]                                          # (one lookup for the whole page)
    again = _ok(w.cat.get(f"/api/tournaments/{tid}"))                                        # (the page kept in memory still has every link: only the answer lost them)
    assert [m["result"]["replay_url"] for m in next(s for s in again["series"] if s["label"] == "5")["matches"]] == links
    m = _ok(w.cat.get(f"/api/matches/{final['match_ids'][1]}"))
    assert m["result"]["replay_url"] is None
    w.ms.logged_tables = lambda ids: 1 / 0                                                   # (the index is down: the links stay)
    assert _ok(w.cat.get(f"/api/matches/{final['match_ids'][1]}"))["result"]["replay_url"].endswith("900008")


def test_a_game_played_here_links_its_result_page():
    ms = bgaplay.BgaPlay()
    view = {"series": [{"matches": [{"result": {"game_id": "E12", "replay_url": "/observation-tower?table=E12"}}]}]}
    out = ms._game_links(view)
    assert out["series"][0]["matches"][0]["result"]["result_url"] == "/end?game=E12"
    assert "result_url" not in view["series"][0]["matches"][0]["result"]                    # (a copy: the stored document is not changed)
