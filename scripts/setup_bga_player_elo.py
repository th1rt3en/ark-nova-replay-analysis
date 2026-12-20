"""Build the table of BGA players that a new account's Elo is copied from (docs/accounts_plan.md, "Signup and the BGA Elo copy").

One row per BGA player id: the name and the `post_match_elo` of the newest table (table ids grow with time, so no date column has to be read), the peak `post_match_elo`
(signup starts an account at the current Elo or the peak minus 100, whichever is higher: `accounts/seeds.py` `start_elo`), the number of games and when the table was built.
It reads only player id, Elo, table id and name: about 340 MB a run (the date of the last game would add about 65 MB). Signup reads one row of this small table instead
of scanning the `all_games_stat` view. It replaces the table: `--schedule` makes (or updates) the BigQuery scheduled query that runs it every day (owner 2026-12-21:
"This need to be refreshed on a daily basis"), as the account that runs the script. With `--dry-run` it only reports what the query would read.
Needs credentials (`gcloud auth application-default login`).

    python scripts/setup_bga_player_elo.py [--dry-run] [--schedule [--service-account 725889947830-compute@developer.gserviceaccount.com]] [--table ...]
"""
import argparse

SOURCE = "freestyle-190711.ark_nova.all_games_stat"
SQL = """
CREATE OR REPLACE TABLE `{table}` AS
SELECT
  CAST(player_id AS STRING) AS bga_player_id,
  ARRAY_AGG(player ORDER BY table_id DESC LIMIT 1)[OFFSET(0)] AS player,
  COUNT(*) AS games,
  ARRAY_AGG(post_match_elo ORDER BY table_id DESC LIMIT 1)[OFFSET(0)] AS elo,
  MAX(post_match_elo) AS peak_elo,
  MAX(table_id) AS last_table_id,
  CURRENT_TIMESTAMP() AS as_of
FROM `{source}`
WHERE post_match_elo IS NOT NULL AND player_id IS NOT NULL
GROUP BY player_id
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default="freestyle-190711.ark_nova.bga_player_elo")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--schedule", action="store_true", help="make or update the daily scheduled query (and run the query once now)")
    ap.add_argument("--service-account", default="", help="the account the scheduled query runs as (e.g. the compute service account); empty = the account running this")
    a = ap.parse_args()
    from google.cloud import bigquery

    client = bigquery.Client()
    sql = SQL.format(table=a.table, source=SOURCE)
    job = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=a.dry_run))
    if a.dry_run:
        print(f"dry run: the query would read {job.total_bytes_processed / 1e6:.0f} MB and write {a.table}")
        return
    job.result()
    if a.schedule:
        schedule(sql, a.table, a.service_account)
    n = next(iter(client.query(f"SELECT COUNT(*) n FROM `{a.table}`").result()))["n"]
    print(f"{a.table}: {n} rows")


SCHEDULE_NAME = "bga_player_elo daily"
SCHEDULE = "every day 04:00"                                                # (UTC; the games of the day before are in the view by then)


def schedule(sql: str, table: str, service_account: str = "") -> None:
    """The BigQuery scheduled query that rebuilds the table every day (the `bq` command of the Cloud SDK): one per name, updated in place when it exists."""
    import json
    import shutil
    import subprocess

    project = table.split(".")[0]
    bq = shutil.which("bq") or shutil.which("bq.cmd") or "bq"
    run = lambda *args: subprocess.run([bq, f"--project_id={project}", *args], capture_output=True, text=True, check=True).stdout
    params = json.dumps({"query": sql})
    sa = [f"--service_account_name={service_account}"] if service_account else []
    old = [c for c in json.loads(run("ls", "--transfer_config", "--transfer_location=us", "--format=json") or "[]") if c.get("displayName") == SCHEDULE_NAME]
    if old:
        run("update", "--transfer_config", f"--params={params}", f"--schedule={SCHEDULE}", *sa, old[0]["name"])
        print(f"scheduled query updated: {old[0]['name']} ({SCHEDULE})")
    else:
        print(run("mk", "--transfer_config", "--data_source=scheduled_query", "--location=us", f"--display_name={SCHEDULE_NAME}", f"--schedule={SCHEDULE}", f"--params={params}", *sa).strip()
              or f"scheduled query made ({SCHEDULE})")

if __name__ == "__main__":
    main()
