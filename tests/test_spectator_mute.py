"""Muting a spectator of a table (live/chat.py `mute_table`, api/chat.py): who may do it, and that the muted one cannot write, also after the game."""
from test_chat import _end, _table
from test_rated_games import World


def _id(w, name):
    return "a:" + str(w.accounts.store.by_username(name.lower()).id)


def _mute(browser, gid, who, muted=True, token=None):
    return browser.post(f"/api/chat/tables/{gid}/mute", headers={"X-Seat-Token": token} if token else {}, json={"id": who, "muted": muted})


def test_a_player_mutes_a_spectator_and_lets_them_write_again():
    w = World()
    gid, tokens = _table(w)
    carol, dave, url = w.browser("Carol"), w.browser("Dave"), f"/api/chat/tables/{gid}"
    assert _mute(w.browser(), gid, _id(w, "Carol"), token=tokens[1]).json() == {"id": _id(w, "Carol"), "muted": True}
    r = carol.post(url, json={"text": "hello"})
    assert r.status_code == 403 and r.json()["status"] == "muted"
    assert carol.get(url).status_code == 200                                                    # (a muted spectator still reads)
    assert dave.post(url, json={"text": "hi"}).status_code == 200                               # (nobody else is muted)
    assert _mute(w.browser(), gid, _id(w, "Carol"), False, tokens[0]).status_code == 200
    assert carol.post(url, json={"text": "hello"}).status_code == 200


def test_only_the_players_and_the_admins_may_mute():
    w = World()
    gid, tokens = _table(w)
    carol, boss = w.browser("Carol"), w.browser("Boss")
    for b, token in ((w.browser(), None), (carol, None), (carol, "not-a-seat-token")):
        r = _mute(b, gid, _id(w, "Boss"), token=token)
        assert r.status_code == 403 and r.json()["status"] == "forbidden"
    w.accounts.store.grant_role(_id(w, "Boss")[2:], "admin", "", "2026-12-28T00:00:00+00:00")
    assert _mute(boss, gid, _id(w, "Carol")).status_code == 200
    assert carol.post(f"/api/chat/tables/{gid}", json={"text": "x"}).status_code == 403
    assert _mute(boss, gid, "g:0123456789ab").status_code == 200                                # (a guest)
    for bad in ("seat0", "", None, "a:" + "x" * 50):
        assert _mute(boss, gid, bad).status_code == 422
    assert _mute(boss, gid, _id(w, "Carol"), "yes").status_code == 422
    assert _mute(boss, "E99999", _id(w, "Carol")).status_code == 404


def test_a_muted_spectator_stays_muted_in_the_chat_of_the_ended_game():
    w = World()
    gid, tokens = _table(w)
    carol = w.browser("Carol")
    assert _mute(w.browser(), gid, _id(w, "Carol"), token=tokens[0]).status_code == 200
    _end(w, gid, tokens)
    r = carol.post(f"/api/chat/tables/{gid}", json={"text": "gg"})
    assert r.status_code == 403 and r.json()["status"] == "muted"
    assert w.browser("Dave").post(f"/api/chat/tables/{gid}", json={"text": "gg"}).status_code == 200
