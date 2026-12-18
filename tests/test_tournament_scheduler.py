"""The match scheduler (tournaments/timeslots.py and MatchService: default play times, the times published to a tournament, suggested times for a series,
proposing and accepting one; a missed time is no penalty)."""
from datetime import datetime, timezone

import pytest

from ark_nova.tournaments import timeslots
from test_tournament_stages import _seeded_cup
from test_tournament_structure import _ok

D = 24 * 60
SUN, MON, WED, SAT = 0, 1, 3, 6


def _at(day, hh, mm=0):
    return day * D + hh * 60 + mm


def _utc(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def test_a_pattern_is_checked_and_merged():
    p = timeslots.normalize({"tz": "Europe/Berlin", "slots": [[_at(MON, 20), _at(MON, 22)], [_at(MON, 19), _at(MON, 20, 30)], [_at(SAT, 23), 7 * D]]})
    assert p == {"tz": "Europe/Berlin", "slots": [[_at(MON, 19), _at(MON, 22)], [_at(SAT, 23), 7 * D]]}
    assert timeslots.normalize(None) is None
    for bad in ({"tz": "Mars/Base", "slots": []}, {"tz": "UTC", "slots": [[10, 20]]}, {"tz": "UTC", "slots": [[60, 30]]}, {"tz": "UTC", "slots": [[0, 7 * D + 15]]},
                {"tz": "UTC", "slots": [[True, 15]]}, {"slots": []}, [[0, 15]]):
        with pytest.raises(timeslots.SlotError):
            timeslots.normalize(bad)


def test_the_weekly_times_follow_the_players_own_zone_across_a_change_of_daylight_saving_time():
    p = {"tz": "Europe/Berlin", "slots": [[_at(SUN, 20), _at(SUN, 22)]]}
    winter = timeslots.free_utc(p, _utc("2027-03-20T00:00"), _utc("2027-03-22T00:00"))           # (Sunday 21 March: CET, UTC+1)
    summer = timeslots.free_utc(p, _utc("2027-03-27T00:00"), _utc("2027-03-29T00:00"))           # (Sunday 28 March: CEST from 02:00, UTC+2)
    assert winter == [(_utc("2027-03-21T19:00"), _utc("2027-03-21T21:00"))]
    assert summer == [(_utc("2027-03-28T18:00"), _utc("2027-03-28T20:00"))]
    late = {"tz": "UTC", "slots": [[_at(SAT, 23), 7 * D], [0, 60]]}                              # (Saturday 23:00 to Sunday 01:00: one window)
    assert timeslots.free_utc(late, _utc("2027-01-01T00:00"), _utc("2027-01-04T00:00")) == [(_utc("2027-01-02T23:00"), _utc("2027-01-03T01:00"))]


def test_the_suggestions_are_the_windows_both_players_are_free_for_a_game():
    berlin = {"tz": "Europe/Berlin", "slots": [[_at(MON, 19), _at(MON, 23)], [_at(WED, 20), _at(WED, 21)]]}          # (Mon 18-22 UTC; Wed 19-20 UTC)
    ny = {"tz": "America/New_York", "slots": [[_at(MON, 13), _at(MON, 16, 30)], [_at(WED, 14, 30), _at(WED, 15, 15)]]}   # (Mon 18-21:30 UTC; Wed 19:30-20:15 UTC)
    now = _utc("2027-01-03T12:00")                                                               # (a Sunday)
    got = timeslots.suggest(berlin, ny, now)
    assert got[:2] == [{"start": "2027-01-04T18:00+00:00", "end": "2027-01-04T21:30+00:00"}, {"start": "2027-01-11T18:00+00:00", "end": "2027-01-11T21:30+00:00"}]
    assert len(got) == 2                                                                         # (Wednesday's common half hour is too short for a game)
    assert timeslots.suggest(berlin, ny, _utc("2027-01-04T19:07")) [0]["start"] == "2027-01-04T19:15+00:00"      # (from now on, on a block)
    assert timeslots.suggest(berlin, ny, now, until=_utc("2027-01-06T00:00")) == got[:1]        # (until the deadline)


def _week(tz="UTC", *ranges):
    return {"tz": tz, "slots": [list(r) for r in ranges]}


def test_play_times_are_saved_published_and_suggested_then_proposed_and_accepted():
    w = _seeded_cup(2)
    w.now[0] = _utc("2027-01-03T12:00").timestamp()                                               # (a Sunday noon)
    s = w.series("Alice", "Bobby", "Bo3")
    sid = s["id"]
    # the profile's table
    assert _ok(w.alice.get("/api/me/timeslots")) == {"default": None}
    mine = _week("UTC", (_at(MON, 18), _at(MON, 22)), (_at(TUE := 2, 18), _at(TUE, 19)))
    assert _ok(w.alice.post("/api/me/timeslots", json={"pattern": mine}))["default"] == mine
    assert w.alice.post("/api/me/timeslots", json={"pattern": {"tz": "UTC", "slots": [[1, 2]]}}).json()["status"] == "bad_timeslots"
    # the tournament's table opens with the default until something is published
    assert _ok(w.alice.get(f"/api/tournaments/{w.tid}/timeslots")) == {"published": None, "default": mine}
    sched = _ok(w.alice.get(f"/api/series/{sid}/schedule"))
    assert sched["published"] == {"a": False, "b": False} and sched["suggestions"] == [] and sched["proposal"] is None
    _ok(w.alice.post(f"/api/tournaments/{w.tid}/timeslots", json={"pattern": mine}))
    assert _ok(w.alice.get(f"/api/tournaments/{w.tid}"))["registration"]["you"]["slots_published"] is True
    assert w.cat.post(f"/api/tournaments/{w.tid}/timeslots", json={"pattern": mine}).json()["status"] == "not_entrant"
    assert _ok(w.alice.get(f"/api/series/{sid}/schedule"))["suggestions"] == []                     # (the opponent has not published yet)
    _ok(w.bob.post(f"/api/tournaments/{w.tid}/timeslots", json={"pattern": _week("UTC", (_at(MON, 20), _at(MON, 23)))}))
    assert w.inbox("Alice").count("schedule") == 1 and "schedule" not in w.inbox("Bobby")             # (told that times can be suggested now; Bobby published second)
    sched = _ok(w.alice.get(f"/api/series/{sid}/schedule"))
    assert sched["published"] == {"a": True, "b": True} and sched["suggestions"][0] == {"start": "2027-01-04T20:00+00:00", "end": "2027-01-04T22:00+00:00"}
    assert w.cat.get(f"/api/series/{sid}/schedule").status_code == 403                               # (only the players and the admins)
    row = next(r for r in _ok(w.bob.get("/api/tournaments/mine"))["series"] if r["series"] == sid)
    assert row["schedule"]["suggestions"] == sched["suggestions"]
    # Alice proposes the first suggestion for the series, Bobby accepts it in one click
    when = sched["suggestions"][0]["start"]
    _ok(w.alice.post(f"/api/series/{sid}/time", json={"time": when}))
    prop = _ok(w.bob.get(f"/api/series/{sid}/schedule"))["proposal"]
    assert prop["time"] == when and prop["by"] == "Alice" and prop["by_side"] == "a" and not prop["agreed"] and prop["all_games"]
    assert w.bob.post(f"/api/series/{sid}/accept_time", json={"time": "2027-01-05T20:00+00:00"}).json()["status"] == "time_changed"
    assert _ok(w.bob.post(f"/api/series/{sid}/accept_time", json={"time": when}))["proposal"]["agreed"] is True
    assert w.inbox("Bobby").count("match_time") == 2 and w.inbox("Alice").count("match_time") == 2     # (one notice for the series, not one per game of the Bo3: proposed, then agreed)
    games = _ok(w.admin.get(f"/api/series/{sid}"))["matches"]
    assert all(m["time"]["agreed"] and m["time"]["at"] == when for m in games)
    # the time passes and nobody played: no penalty, they choose another time
    w.now[0] = _utc("2027-01-05T09:00").timestamp()
    row = next(r for r in _ok(w.alice.get("/api/tournaments/mine"))["series"] if r["series"] == sid)
    assert row["action"]["kind"] == "time" and "has passed" in row["action"]["text"]
    assert row["schedule"]["proposal"]["passed"] is True and row["schedule"]["suggestions"][0]["start"] == "2027-01-11T20:00+00:00"
    _ok(w.bob.post(f"/api/series/{sid}/time", json={"time": row["schedule"]["suggestions"][0]["start"]}))
    assert _ok(w.alice.get(f"/api/series/{sid}/schedule"))["proposal"]["by"] == "Bobby"
    # withdrawing the published times stops the suggestions
    _ok(w.bob.post(f"/api/tournaments/{w.tid}/timeslots", json={"pattern": None}))
    assert _ok(w.alice.get(f"/api/series/{sid}/schedule"))["suggestions"] == []
