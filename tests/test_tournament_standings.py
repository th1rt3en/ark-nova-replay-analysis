"""Standings and tiebreakers, work package T4 (docs/tournament_revamp_plan.md section 9): `tournaments/standings.py` on hand-made results (points per series and per game,
every tiebreaker, recursive head-to-head, the tiebreak match that keeps a place open, the coin), then over the routes a round robin whose tie goes to a tiebreak stage
and a playoff and a determination match made from the table."""
import pytest

from ark_nova.tournaments import standings
from test_tournament_stages import _seeded_cup, _series_by_label
from test_tournament_structure import _ok


def R(a, b, ga, gb, per_game=False):
    return {"a": a, "b": b, "ga": ga, "gb": gb, "winner": "a" if ga > gb else "b" if gb > ga else "draw", "per_game": per_game}


def order(tbl):
    return [r["account"] for r in tbl["rows"]]


def test_points_per_series_and_per_game():
    res = [R("A", "B", 2, 1), R("A", "C", 0, 2), R("B", "C", 2, 0)]
    t = standings.table(["A", "B", "C"], res, {"points": "series", "tiebreakers": ["game_diff"]}, complete=True)
    rows = {r["account"]: r for r in t["rows"]}
    assert [rows[p]["points"] for p in "ABC"] == [1, 1, 1] and [rows[p]["game_diff"] for p in "ABC"] == [-1, 1, 0]
    assert order(t) == ["B", "C", "A"] and [r["decided_by"] for r in t["rows"]] == ["game_diff"] * 3
    bo2 = [R("A", "B", 1, 1, True), R("A", "C", 2, 0, True), R("B", "C", 2, 0, True)]
    t = standings.table(["A", "B", "C"], bo2, None, complete=True)                  # (auto: a Bo2 scores per game)
    assert [(r["account"], r["points"]) for r in t["rows"]] == [("A", 3), ("B", 3), ("C", 0)]
    assert t["rows"][2]["decided_by"] == "points" and t["rows"][0]["tied"] and t["rows"][0]["rank"] == t["rows"][1]["rank"] == 1
    assert {r["account"]: r["drawn"] for r in t["rows"]} == {"A": 1, "B": 1, "C": 0}


def test_head_to_head_is_recursive_and_only_when_every_pair_met():
    # A, B, C, D on 2 wins each; among the four A and B have 2, C and D 1; then the smaller blocks start again: A beat B, C beat D
    res = [R("A", "B", 1, 0), R("A", "C", 1, 0), R("D", "A", 1, 0), R("B", "C", 1, 0), R("B", "D", 1, 0), R("C", "D", 1, 0), R("C", "E", 1, 0), R("D", "F", 1, 0)]
    t = standings.table(["F", "E", "D", "C", "B", "A"], res, {"tiebreakers": ["h2h"]})
    assert {r["account"]: r["points"] for r in t["rows"]} == {"A": 2, "B": 2, "C": 2, "D": 2, "E": 0, "F": 0}
    assert order(t)[:4] == ["A", "B", "C", "D"] and [r["decided_by"] for r in t["rows"][:4]] == ["h2h"] * 4
    assert [(r["rank"], r["tied"]) for r in t["rows"][4:]] == [(5, True), (5, True)]          # (E and F never met: they share 5th place)
    # a pair that never met (a league): h2h does not apply, the next tiebreaker decides
    t = standings.table(["P", "Q", "S"], [R("P", "S", 1, 0), R("S", "Q", 2, 1), R("Q", "P", 1, 0)], {"points": "series", "tiebreakers": ["h2h", "game_wins"]})
    assert order(t) == ["S", "Q", "P"] and [r["decided_by"] for r in t["rows"]] == ["h2h", "h2h", "game_wins"]      # (game wins split P off, then S beat Q)
    league = [R("P", "S", 2, 0), R("Q", "T", 2, 1)]                                   # (P and Q on one win each, they have not met)
    t = standings.table(["P", "Q", "S", "T"], league, {"tiebreakers": ["h2h", "game_diff"]})
    assert order(t)[:2] == ["P", "Q"] and t["rows"][0]["decided_by"] == "game_diff"


def test_sonneborn_berger_per_series_and_per_game():
    # oct_26: SB = the opponent's points for every game you won against them (1-1 counts once, 2-0 twice)
    res = [R("A", "C", 2, 0, True), R("B", "C", 1, 1, True), R("B", "D", 1, 1, True), R("A", "D", 0, 2, True), R("C", "D", 2, 0, True)]
    t = standings.table(["A", "B", "C", "D"], res, {"points": "games", "tiebreakers": ["sb_game"]})
    rows = {r["account"]: r for r in t["rows"]}
    assert [rows[p]["points"] for p in "ABCD"] == [2, 2, 3, 3]
    assert rows["A"]["sb_game"] == 2 * 3 and rows["B"]["sb_game"] == 3 + 3                 # (A: 2 wins x C's 3; B: one win each against C and D)
    assert rows["C"]["sb_game"] == 1 * 2 + 2 * 3 and rows["D"]["sb_game"] == 1 * 2 + 2 * 2
    assert order(t)[:2] == ["C", "D"] and rows["A"]["tied"] and rows["B"]["tied"] and rows["A"]["rank"] == 3
    s = standings.table(["A", "B", "C"], [R("A", "B", 2, 0), R("B", "C", 2, 1), R("C", "A", 2, 0), R("A", "C", 1, 1)], {"points": "series", "tiebreakers": ["sb_series", "buchholz"]})
    rows = {r["account"]: r for r in s["rows"]}
    assert rows["A"]["sb_series"] == rows["B"]["points"] + 0.5 * rows["C"]["points"] and rows["A"]["buchholz"] == rows["B"]["points"] + 2 * rows["C"]["points"]


def test_a_tiebreak_match_keeps_the_place_open_and_the_coin_comes_after_it():
    cycle = [R("A", "B", 1, 0), R("B", "C", 1, 0), R("C", "A", 1, 0)]
    cfg = {"tiebreakers": ["h2h", "tiebreak_match", "coin"]}
    t = standings.table(["A", "B", "C"], cycle, cfg, complete=True, coin_seed=7)
    assert all(r["tied"] and r.get("pending") == "tiebreak_match" for r in t["rows"]) and t["tiebreak_needed"] == [["A", "B", "C"]]
    with pytest.raises(standings.StandingsError) as e:
        standings.take(t, [1])
    assert e.value.code == "tied" and set(e.value.players) == {"A", "B", "C"}
    tb = [R("B", "A", 1, 0), R("B", "C", 1, 0), R("A", "C", 1, 0)]
    t = standings.table(["A", "B", "C"], cycle, cfg, complete=True, tiebreaks=tuple(tb), coin_seed=7)
    assert order(t) == ["B", "A", "C"] and {r["decided_by"] for r in t["rows"]} == {"tiebreak_match"} and standings.take(t, [1, 2]) == ["B", "A"]
    t = standings.table(["A", "B", "C"], cycle, {"tiebreakers": ["h2h", "coin"]}, complete=True, coin_seed=7)
    assert not any(r["tied"] for r in t["rows"]) and {r["decided_by"] for r in t["rows"]} == {"coin"}
    assert order(t) == order(standings.table(["A", "B", "C"], cycle, {"tiebreakers": ["h2h", "coin"]}, coin_seed=7))      # (the same coin every time)
    with pytest.raises(standings.StandingsError):
        standings.check_config({"tiebreakers": ["coin", "h2h"]})
    with pytest.raises(standings.StandingsError):
        standings.take(standings.table(["A", "B"], [], None), [1])                 # (still being played)


def _played_round_robin(w, results, tiebreakers):
    """A one-group round robin of the cup's players (Bo1) with the tiebreakers; `results` = {frozenset of two names: winner}."""
    st = w.stage(name="Groups", type="round_robin", config={"format": "Bo1", "groups": 1, "standings": {"points": "series", "tiebreakers": tiebreakers}})
    _ok(w.admin.post(f"/api/stages/{st['id']}/draw", json={}))
    d = _ok(w.admin.get(f"/api/tournaments/{w.tid}"))
    for s in d["series"]:
        if s["stage_id"] == st["id"]:
            pair = frozenset(s["players"][x]["username"] for x in "ab")
            w.win(s["id"], results[pair])
    return st


def test_a_tie_goes_to_a_tiebreak_stage_and_the_playoff_takes_the_top_of_the_table():
    w = _seeded_cup(3)
    f = frozenset
    st = _played_round_robin(w, {f(("Alice", "Bobby")): "Alice", f(("Bobby", "Catty")): "Bobby", f(("Alice", "Catty")): "Catty"}, ["h2h", "tiebreak_match"])
    view = _ok(w.admin.get(f"/api/stages/{st['id']}/standings"))
    tbl = view["tables"][0]
    assert tbl["complete"] and all(r["tied"] and r["pending"] == "tiebreak_match" for r in tbl["rows"]) and sorted(tbl["tiebreak_needed"][0]) == ["Alice", "Bobby", "Catty"]
    assert "coin" not in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["stages"][0]["draw"]           # (the coin of a stage stays secret)
    po = w.stage(name="Final", type="playoff", config={"format": "Bo1", "from": st["id"], "top": 2})
    refused = w.admin.post(f"/api/stages/{po['id']}/draw", json={}).json()
    assert refused["status"] == "tied" and "tiebreak match" in refused["message"]
    tb = w.stage(name="Tiebreak", type="tiebreak", config={"from": st["id"]})
    assert tb["config"]["formats"]["default"] == "Bo1"
    assert _ok(w.admin.post(f"/api/stages/{tb['id']}/draw", json={}))["series_count"] == 3
    for s in _ok(w.admin.get(f"/api/tournaments/{w.tid}"))["series"]:
        if s["stage_id"] == tb["id"]:
            names = {s["players"][x]["username"] for x in "ab"}
            w.win(s["id"], "Bobby" if "Bobby" in names else "Catty")
    rows = _ok(w.admin.get(f"/api/stages/{st['id']}/standings"))["tables"][0]["rows"]
    assert [(r["username"], r["rank"], r["decided_by"]) for r in rows] == [("Bobby", 1, "tiebreak_match"), ("Catty", 2, "tiebreak_match"), ("Alice", 3, "tiebreak_match")]
    _ok(w.admin.post(f"/api/stages/{po['id']}/draw", json={}))
    final = _series_by_label(w)["Final"]
    assert [final["players"][x]["username"] for x in "ab"] == ["Bobby", "Catty"]


def test_a_determination_match_between_two_places_with_a_head_start_and_its_winner_goes_on():
    w = _seeded_cup(4)
    f = frozenset
    wins = {f(("Alice", "Bobby")): "Alice", f(("Alice", "Catty")): "Alice", f(("Alice", "Danny")): "Alice", f(("Bobby", "Catty")): "Bobby", f(("Bobby", "Danny")): "Bobby",
            f(("Catty", "Danny")): "Catty"}
    st = _played_round_robin(w, wins, ["h2h"])
    rows = _ok(w.admin.get(f"/api/stages/{st['id']}/standings"))["tables"][0]["rows"]
    assert [(r["username"], r["points"], r["decided_by"]) for r in rows] == [("Alice", 3, "points"), ("Bobby", 2, "points"), ("Catty", 1, "points"), ("Danny", 0, "points")]
    det = w.stage(name="Determination", type="determination", config={"from": st["id"], "ranks": [2, 3], "format": {"games": 3, "head_start": {"slot": "a", "wins": 1}}})
    _ok(w.admin.post(f"/api/stages/{det['id']}/draw", json={}))
    d = _series_by_label(w)["Determination A"]
    assert [d["players"][x]["username"] for x in "ab"] == ["Bobby", "Catty"] and d["score"] == {"a": 1, "b": 0}
    fin = w.stage(name="Final stage", type="single_elim", config={"format": "Bo1", "sources": [{"stage": st["id"], "ranks": [1]}, {"stage": det["id"], "take": "winners"}]})
    assert w.admin.post(f"/api/stages/{fin['id']}/draw", json={}).json()["status"] == "not_complete"
    w.win(d["id"], "Catty")
    w.win(d["id"], "Catty")
    _ok(w.admin.post(f"/api/stages/{fin['id']}/draw", json={}))
    final = _series_by_label(w)["Final"]
    assert [final["players"][x]["username"] for x in "ab"] == ["Alice", "Catty"]
    bad = w.admin.post(f"/api/tournaments/{w.tid}/stages", json={"stage": {"name": "X", "type": "playoff", "config": {"format": "Bo1", "from": det["id"]}}}).json()
    assert bad["status"] == "bad_source"


def test_a_series_half_played_gives_its_points_per_game_at_once():
    half = {"a": "x", "b": "y", "ga": 1, "gb": 0, "winner": None, "per_game": True, "partial": True}
    rows = {r["account"]: r for r in standings.table(["x", "y", "z"], [half], {"points": "auto", "tiebreakers": ["h2h", "sb_series"]})["rows"]}
    assert (rows["x"]["points"], rows["x"]["game_wins"], rows["x"]["played"], rows["x"]["won"], rows["x"]["rank"]) == (1, 1, 0, 0, 1)
    assert (rows["y"]["points"], rows["y"]["game_losses"], rows["y"]["rank"]) == (0, 1, 2)
    by_series = standings.table(["x", "y"], [{**half, "per_game": False}], {"points": "series"})["rows"]
    assert all(r["points"] == 0 and r["game_wins"] == 0 for r in by_series)                    # (points per series: nothing before the series is over)
