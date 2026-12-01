"""The replays watched before the replay pages reported their views (web/stats.html, 2026-12-01): read from Cloud Run's request logs (kept 30 days) and sent to the
Worker's statistics (`/internal/presence/import`, src `log`). A replay page asks one of GET /api/tables/<id>/replay, GET .../kept and POST .../upload (the quick view and
then the full one): the requests for the same table count as one view until 30 minutes pass without one (the logs do not tell visitors apart). The players' names come
from BigQuery: the table index (player ids) and the BGA name table, else the appendix of the logs the extension brought (its Elo keys are the player ids).

  python scripts/backfill_view_stats.py --until 2026-12-01T10:00:00Z [--service ark-nova-replay-analysis] [--days 31] [--dry-run]

`--until`: the time the replay pages started to send views (the deploy): later requests are left to them. Needs gcloud (logging read), the BigQuery client and the
environment LIVE_KEEPER_URL + INTERNAL_SECRET of the Worker to write to. Every run replaces the earlier backfill (`clear`), so it can be run again.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

GAP_MS = 30 * 60 * 1000
PATH = re.compile(r"/api/tables/(\d{1,12})/(replay|kept|upload)(?:\?|$)")
PROJECT = "freestyle-190711"


def ms(ts: str) -> int:
    return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000)


def requests(service: str, since: datetime, until: datetime) -> list:
    """[(at ms, table)] of the replay page requests that were answered (status < 400)."""
    flt = (f'resource.type="cloud_run_revision" AND resource.labels.service_name="{service}" AND httpRequest.requestUrl:"/api/tables/" '
           f'AND timestamp>="{since.isoformat()}" AND timestamp<"{until.isoformat()}"')
    gcloud = "gcloud.cmd" if os.name == "nt" else "gcloud"
    out = subprocess.run([gcloud, "logging", "read", flt, "--limit", "200000", "--format", "json(timestamp,httpRequest.requestMethod,httpRequest.requestUrl,httpRequest.status)"],
                         capture_output=True, text=True, check=True, encoding="utf8").stdout
    rows = []
    for e in json.loads(out or "[]"):
        h = e.get("httpRequest") or {}
        m = PATH.search(h.get("requestUrl", ""))
        if not m or int(h.get("status") or 0) >= 400:
            continue
        method, kind = h.get("requestMethod"), m.group(2)
        if (kind in ("replay", "kept") and method == "GET") or (kind == "upload" and method == "POST"):
            rows.append((ms(e["timestamp"]), m.group(1)))
    return sorted(rows)


def views(reqs: list) -> list:
    """The requests of one table less than GAP_MS apart are one view: [(at of its first request, table)]."""
    last, out = {}, []
    for at, table in reqs:
        if table not in last or at - last[table] > GAP_MS:
            out.append((at, table))
        last[table] = at
    return out


def names(tables: set) -> dict:
    """table -> [player names], from the table index + the BGA names, else the appendix's player ids + the BGA names."""
    if not tables:
        return {}
    from google.cloud import bigquery
    ids = sorted(int(t) for t in tables)
    sql = f"""
    WITH idx AS (SELECT DISTINCT CAST(table_id AS INT64) AS t, CAST(player_id AS INT64) AS pid FROM `{PROJECT}.ark_nova.table_index` WHERE CAST(table_id AS INT64) IN UNNEST(@ids)),
    app AS (SELECT DISTINCT CAST(table_id AS INT64) AS t, CAST(k AS INT64) AS pid
            FROM `{PROJECT}.ark_nova.base_projects_appendix`, UNNEST(REGEXP_EXTRACT_ALL(elos, r'"(\\d+)"')) AS k WHERE CAST(table_id AS INT64) IN UNNEST(@ids)),
    both AS (SELECT * FROM idx UNION DISTINCT SELECT * FROM app WHERE t NOT IN (SELECT t FROM idx))
    SELECT b.t, ARRAY_AGG(DISTINCT n.player IGNORE NULLS) AS names FROM both b
    LEFT JOIN `{PROJECT}.ark_nova.bga_player_elo` n ON SAFE_CAST(n.bga_player_id AS INT64) = b.pid GROUP BY b.t"""
    client = bigquery.Client(project=PROJECT)
    cfg = bigquery.QueryJobConfig(query_parameters=[bigquery.ArrayQueryParameter("ids", "INT64", ids)])
    job = client.query(sql, job_config=cfg)
    out = {str(r["t"]): list(r["names"] or []) for r in job.result()}
    print(f"names: {len(out)} of {len(tables)} tables, {(job.total_bytes_billed or 0) / 1e6:.0f} MB billed", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", required=True, help="ISO time the replay pages started to send views (UTC)")
    ap.add_argument("--service", default="ark-nova-replay-analysis")
    ap.add_argument("--days", type=int, default=31)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    until = datetime.fromisoformat(a.until.replace("Z", "+00:00")).astimezone(timezone.utc)
    reqs = requests(a.service, until - timedelta(days=a.days), until)
    vs = views(reqs)
    print(f"{len(reqs)} requests -> {len(vs)} views of {len({t for _, t in vs})} tables, {datetime.fromtimestamp(vs[0][0] / 1000, timezone.utc) if vs else '-'} to "
          f"{datetime.fromtimestamp(vs[-1][0] / 1000, timezone.utc) if vs else '-'}", flush=True)
    who = names({t for _, t in vs})
    rows = [{"at": at, "table": t, "names": who.get(t, [])[:4]} for at, t in vs]
    if a.dry_run:
        print(json.dumps(rows[:5], indent=4))
        return
    from ark_nova.live.presence import HttpPresence
    p = HttpPresence(os.environ["LIVE_KEEPER_URL"], os.environ["INTERNAL_SECRET"])
    total = 0
    for i in range(0, max(len(rows), 1), 500):
        total += p.import_views(rows[i:i + 500], clear=(i == 0))["imported"]
    print(f"imported {total} views", flush=True)


if __name__ == "__main__":
    main()
