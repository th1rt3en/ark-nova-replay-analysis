"""Seeds of a tournament's entrants (docs/tournament_revamp_plan.md section 11, work package T6). Pure, except `BigQueryEloHistory`, the one query of a seeding.

A definition: {"source": "bga_peak" | "emu_elo" | "platform_elo" | "manual", "window": {...}, "order": [...]}
- `bga_peak`: the highest BGA Elo after a game (`post_match_elo`) in the window;
- `emu_elo`: the mean of `bga_peak` over the window and the current BGA Elo (the latest `post_match_elo`);
- `platform_elo`: the rating of the account on our platform;
- `manual`: `order` = the admin's order (usernames, the best first).
A window (bga_peak / emu_elo): {"season": "<name of src/ark_nova/tournaments/bga_seasons.json>"} | {"month": "2026-11"} | {"from": ISO, "to": ISO} (UTC; `to` excluded).

A seed is a rank: 1 is the top seed (`brackets.order`, the White rule "higher seed"). The value it came from is kept beside it (`seed_value`) with the definition
(`seed_source`), so a later recompute never changes a running tournament silently. An entrant without a value (no BGA id, no game in the window) has no seed: they go
last, in random order (`brackets.order`), unless the admin gives them one by hand.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

SOURCES = ("bga_peak", "emu_elo", "platform_elo", "manual")
LABELS = {"bga_peak": "Peak BGA Elo", "emu_elo": "Emu Elo (mean of the peak and the current BGA Elo)", "platform_elo": "Platform rating", "manual": "The admin's order"}
SEASONS_FILE = Path(__file__).resolve().parent / "bga_seasons.json"        # (not in data/: that folder is the rules' fingerprint, engine/version.py)


class SeedError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def seasons(path: Path = SEASONS_FILE) -> list:
    """BGA's seasons [{"name", "start", "end"}] (UTC ISO), added by hand when BGA starts a new one."""
    try:
        return list(json.loads(path.read_text(encoding="utf-8")).get("seasons") or [])
    except (OSError, ValueError):
        return []


def _utc(v: str, field: str) -> datetime:
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise SeedError("bad_window", f"{field} must be an ISO time.") from None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def window_of(raw, known_seasons: list) -> dict:
    """{"kind", "label", "start", "end"} (UTC ISO; `end` excluded) of a window."""
    if not isinstance(raw, dict):
        raise SeedError("bad_window", 'window is {"season": name}, {"month": "2026-11"} or {"from": ISO, "to": ISO}.')
    if raw.get("season"):
        s = next((x for x in known_seasons if x.get("name") == raw["season"]), None)
        if s is None:
            raise SeedError("no_season", f"No BGA season named {raw['season']}: the known ones are {', '.join(x['name'] for x in known_seasons) or 'none yet'} (src/ark_nova/tournaments/bga_seasons.json).")
        start, end = _utc(s["start"], "start"), _utc(s["end"], "end")
        kind, label = "season", s["name"]
    elif raw.get("month"):
        try:
            y, m = (int(x) for x in str(raw["month"]).split("-"))
            start = datetime(y, m, 1, tzinfo=timezone.utc)
        except (ValueError, TypeError):
            raise SeedError("bad_window", "month is YYYY-MM.") from None
        end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc)
        kind, label = "month", start.strftime("%B %Y")
    elif raw.get("from") and raw.get("to"):
        start, end = _utc(raw["from"], "from"), _utc(raw["to"], "to")
        kind, label = "range", f"{start.date()} to {end.date()}"
    else:
        raise SeedError("bad_window", 'window is {"season": name}, {"month": "2026-11"} or {"from": ISO, "to": ISO}.')
    if end <= start:
        raise SeedError("bad_window", "The window ends before it starts.")
    return {"kind": kind, "label": label, "start": start.isoformat(), "end": end.isoformat()}


def check(raw, known_seasons: list) -> dict:
    """A definition, normalized: {"source", "label", "window" (BGA sources), "order" (manual)}."""
    if not isinstance(raw, dict) or raw.get("source") not in SOURCES:
        raise SeedError("bad_source", f"source is one of {', '.join(SOURCES)}.")
    out = {"source": raw["source"], "label": LABELS[raw["source"]]}
    if raw["source"] in ("bga_peak", "emu_elo"):
        out["window"] = window_of(raw.get("window"), known_seasons)
        out["label"] += f", {out['window']['label']}"
    if raw["source"] == "manual":
        order = raw.get("order")
        if not isinstance(order, list) or not order or not all(isinstance(x, str) and x.strip() for x in order):
            raise SeedError("bad_order", "order is the usernames, the best first.")
        out["order"] = [x.strip() for x in order]
    return out


def bga_id(account_id: str) -> Optional[int]:
    """The BGA player id of an account (its id, when it is a BGA id; a platform-only account `P{n}` has none)."""
    return int(account_id) if isinstance(account_id, str) and account_id.isdigit() else None


def values(defn: dict, accounts: list, history: Optional[Callable] = None, ratings: Optional[Callable] = None) -> dict:
    """{account id: value or None}. `history(player_ids, start, end)` -> {player id (str): {"peak", "current"}} (one query); `ratings(ids)` -> {id: (rating, games, wins)}."""
    src = defn["source"]
    if src == "platform_elo":
        got = ratings(accounts) if ratings else {}
        return {a: (float(got[a][0]) if a in got else None) for a in accounts}
    if src in ("bga_peak", "emu_elo"):
        if history is None:
            raise SeedError("no_bga", "The BGA game index is not available here.")
        ids = [bga_id(a) for a in accounts if bga_id(a) is not None]
        got = history(ids, defn["window"]["start"], defn["window"]["end"]) if ids else {}
        out = {}
        for a in accounts:
            row = got.get(str(bga_id(a))) if bga_id(a) is not None else None
            peak = row.get("peak") if row else None
            if src == "bga_peak":
                out[a] = float(peak) if peak is not None else None
            else:
                cur = row.get("current") if row else None
                out[a] = (float(peak) + float(cur)) / 2 if peak is not None and cur is not None else None
        return out
    raise SeedError("bad_source", f"No values for {src}.")


def ranks(vals: dict, order: list) -> dict:
    """{account: seed or None}: the highest value is seed 1; equal values keep `order` (the sign-up order); no value = no seed."""
    have = [a for a in order if vals.get(a) is not None]
    have.sort(key=lambda a: -vals[a])                                      # (a stable sort: ties in sign-up order)
    out = {a: None for a in order}
    for i, a in enumerate(have):
        out[a] = i + 1
    return out


class BigQueryEloHistory:
    """The peak `post_match_elo` in a window and the latest one, for a list of BGA player ids: one query over the games view (~450 MB billed, once per seeding)."""

    def __init__(self, table: str):
        self._table = table
        self._client = None

    def __call__(self, player_ids: list, start: str, end: str) -> dict:
        from google.cloud import bigquery                                  # the `gcp` extra

        self._client = self._client or bigquery.Client()
        config = bigquery.QueryJobConfig(query_parameters=[bigquery.ArrayQueryParameter("ids", "INT64", [int(x) for x in player_ids]),
                                                           bigquery.ScalarQueryParameter("start", "TIMESTAMP", start), bigquery.ScalarQueryParameter("end", "TIMESTAMP", end)])
        sql = (f"SELECT CAST(player_id AS STRING) AS pid, MAX(IF(game_ended_at >= @start AND game_ended_at < @end, post_match_elo, NULL)) AS peak, "
               f"ARRAY_AGG(post_match_elo ORDER BY game_ended_at DESC LIMIT 1)[OFFSET(0)] AS current FROM `{self._table}` "
               f"WHERE player_id IN UNNEST(@ids) AND post_match_elo IS NOT NULL GROUP BY pid")
        return {r["pid"]: {"peak": r["peak"], "current": r["current"]} for r in self._client.query(sql, job_config=config).result()}
