"""The result of a finished series, posted to a Discord channel (owner 2026-12-25). Only for a tournament whose document has `discord: true` (set by hand) and only where the server has the
webhook's address: the environment variable DISCORD_RESULTS_WEBHOOK. That address is a secret (whoever has it can write in the channel): never in the code, a document or a log."""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request

log = logging.getLogger(__name__)
SITE = "https://emufriends.pet"
TIMEOUT = 5


def _plain(name) -> str:
    """A player's name as it is: Discord must not read "_" or "*" in it as formatting."""
    return re.sub(r"([\\_*~`|>\[\]()#])", r"\\\1", str(name or "?"))


def message(series: dict) -> str | None:
    """The text for a series (`MatchService.series_view`), or None unless every game of it that counts was played (a result set by an admin or a walkover is not posted)."""
    if series.get("status") != "finished" or series.get("override") or series.get("annulled") or not all(series["players"].get(x) for x in ("a", "b")):
        return None
    p1, p2 = series["players"]["a"], series["players"]["b"]
    games = [m for m in series["matches"] if m["status"] not in ("not_needed", "cancelled")]
    lines = []
    for m in games:
        r = m.get("result") or {}
        by = {str(p.get("account_id")): p for p in r.get("players") or []}
        a, b = by.get(str(p1["id"])), by.get(str(p2["id"]))
        if not a or not b or not r.get("game_id") or not r.get("replay_url") or r.get("outcome") == "admin":
            return None
        url = r["replay_url"] if r["replay_url"].startswith("http") else SITE + r["replay_url"]
        maps = list(dict.fromkeys(str(p["map"]) for p in (a, b) if p.get("map")))
        turns = [p["turns"] for p in (a, b) if p.get("turns") is not None]          # (the lower one, as in the match history)
        s1, s2, count = a.get("score"), b.get("score"), min(turns) if turns else "?"
        if r.get("outcome") == "conceded":                                 # (the score when it was conceded; owner 2026-12-25)
            count = "FF"
        elif r.get("outcome") == "overtime":                               # (lost on time: 1-0 for the winner)
            won = r["players"][r["winner"]] if r.get("winner") is not None else None
            s1, s2, count = int(won is a), int(won is b), "TO"
        lines.append(f"[Game {m['series']['game_no']}]({url}): ||{s1} - {s2} ({' / '.join(maps) or '?'}) | Turns: {count}||")
    if not lines:
        return None
    return f"**{_plain(p1['username'])} vs. {_plain(p2['username'])}**\n\n" + "\n".join(lines) + f"\n\nOverall result: ||{series['score']['a']}-{series['score']['b']}||"


def post(webhook: str, text: str) -> bool:
    """True once Discord has taken the message. Nobody is pinged by a name, and the links bring no preview (it would show the result next to the hidden one)."""
    body = json.dumps({"content": text, "allowed_mentions": {"parse": []}, "flags": 4}).encode()
    for attempt in (1, 2):
        try:
            req = urllib.request.Request(webhook, data=body, headers={"Content-Type": "application/json", "User-Agent": "ParkNova (https://emufriends.pet, 1.0)"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
                return 200 <= res.status < 300
        except urllib.error.HTTPError as e:
            log.warning("Discord refused a series result: %s", e.code)
            if e.code != 429 and e.code < 500:
                return False
        except Exception as e:                                             # noqa: BLE001 (offline, a timeout: only the kind is logged, the text could hold the address)
            log.warning("Discord could not be reached: %s", type(e).__name__)
        if attempt == 1:
            time.sleep(1)
    return False
