"""The result of a finished series on Discord (tournaments/discord.py): the text, once per series, only for a tournament that has it on, tried again when Discord did not take it."""
from ark_nova.tournaments import discord
from test_matches import Tour


def _play(w, mid, loser):
    gid = w.both_ready(mid)["game_id"]
    w.concede(gid, 0 if w.keeper.state(gid)["config"]["account_0"] == w.id_of(loser) else 1)
    return gid


def test_a_finished_series_is_posted_once(monkeypatch):
    w, sent, up = Tour(), [], [False]
    monkeypatch.setattr(discord, "post", lambda hook, text: (sent.append((hook, text)), up[0])[1])
    w.ms.discord_webhook = "https://example.invalid/hook"
    tid = w.tournament()
    s = w.admin.post(f"/api/tournaments/{tid}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo2", "maps": {"type": "random_mirror"}}).json()
    m1, m2 = [m["id"] for m in s["matches"]]
    w.ms._update("tournament", tid, lambda x: {**x, "discord": True})
    g1 = _play(w, m1, "Bobby")
    assert sent == []                                                       # (one game is over, the series is not)
    g2 = _play(w, m2, "Alice")
    assert len(sent) == 1 and not w.ms._get("series", s["id"])[0].get("posted")      # (Discord was down: not posted)
    up[0] = True
    w.ms.tick()
    w.ms.tick()
    assert len(sent) == 2 and w.ms._get("series", s["id"])[0]["posted"]
    r1, r2 = [{p["username"]: p for p in m["result"]["players"]} for m in w.ms.series_view(s["id"])["matches"]]
    line = lambda n, g, r: (f"[Game {n}](https://emufriends.pet/observation-tower?table={g}): ||{r['Alice']['score']} - {r['Bobby']['score']} ({r['Alice']['map']}) | "
                            "Turns: FF||")                                          # (both games were conceded)
    assert sent[1][1] == f"**Alice vs. Bobby**\n\n{line(1, g1, r1)}\n{line(2, g2, r2)}\n\nOverall result: ||1-1||"


def test_conceded_and_lost_on_time():
    def text(outcome, winner):
        r = {"game_id": "p1", "replay_url": "/observation-tower?table=p1", "outcome": outcome, "winner": winner, "players": [{"account_id": "2", "score": 40, "map": "3a", "turns": 12}, {"account_id": "1", "score": 55, "map": "3a", "turns": 11}]}
        return discord.message({"status": "finished", "score": {"a": 1, "b": 0}, "players": {"a": {"id": "1", "username": "A"}, "b": {"id": "2", "username": "B"}},
                                "matches": [{"status": "finished", "series": {"game_no": 1}, "result": r}]})
    assert "||55 - 40 (3a) | Turns: 11||" in text("points", 1)
    assert "||55 - 40 (3a) | Turns: FF||" in text("conceded", 1)
    assert "||1 - 0 (3a) | Turns: TO||" in text("overtime", 1) and "||0 - 1 (3a) | Turns: TO||" in text("overtime", 0)


def test_nothing_is_posted_without_the_flag_and_names_are_plain(monkeypatch):
    w, sent = Tour(), []
    monkeypatch.setattr(discord, "post", lambda hook, text: sent.append(text) or True)
    w.ms.discord_webhook = "https://example.invalid/hook"
    s = w.admin.post(f"/api/tournaments/{w.tournament()}/series", json={"a": "Alice", "b": "Bobby", "format": "Bo1"}).json()
    _play(w, s["matches"][0]["id"], "Bobby")
    assert sent == [] and discord._plain("nds_dc") == "nds\\_dc"
