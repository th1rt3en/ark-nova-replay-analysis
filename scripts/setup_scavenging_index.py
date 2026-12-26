"""Build the small table the random search of Scavenging reads (`live/scavenging.py` `BigQueryFinder`, env `BQ_SCAVENGING_TABLE`).

    python scripts/setup_scavenging_index.py [--dry-run] [--table freestyle-190711.ark_nova.scavenging_index]

One row per finished game of two players that nobody conceded: the lower Elo of the two, the point difference, the expansion, the date and the two players in seat order (name, Elo, map, score, turns). It is partitioned
by the lower Elo and clustered, so a search reads a small part of it (the view `all_games_stat` would be billed in full for every search). It replaces the table: run it as a
BigQuery scheduled query (since 2026-12-26 "ark_nova scavenging_index daily" does, 04:30 UTC, with a copy of the SQL below: change it there too). `--dry-run` checks the query and reports what a run reads, nothing is written.
Needs credentials (`gcloud auth application-default login`). Then set `BQ_SCAVENGING_TABLE` on Cloud Run (`--update-env-vars BQ_SCAVENGING_TABLE=<the table>`).
"""
import argparse

SOURCE = "freestyle-190711.ark_nova.all_games_stat"
FIRST_DAY = "2024-11-26"          # BGA changed the format of its logs between 2024-10-11 and this day; the parser does not read the older ones, so such a game could not start
SQL = """
CREATE OR REPLACE TABLE `{table}`
PARTITION BY RANGE_BUCKET(elo_low, GENERATE_ARRAY(-200, 1200, 50))
CLUSTER BY marine_worlds, score_diff AS
SELECT
  table_id,
  DATE(MAX(game_ended_at)) AS played_on,
  LOGICAL_OR(is_mw = 1) AS marine_worlds,
  CAST(ROUND(MIN(elo)) AS INT64) AS elo_low,
  CAST(MAX(Score) - MIN(Score) AS INT64) AS score_diff,
  ARRAY_AGG(STRUCT(CAST(player_id AS STRING) AS id, player AS name, CAST(ROUND(elo) AS INT64) AS elo, Map AS map, CAST(Score AS INT64) AS score, CAST(Number_of_turns AS INT64) AS turns) ORDER BY Starting_position_in_first_round) AS players
FROM `{source}`
WHERE num_players = 2
GROUP BY table_id
HAVING COUNT(*) = 2 AND COUNT(elo) = 2 AND COUNT(Score) = 2 AND MAX(COALESCE(concede, 0)) = 0 AND DATE(MIN(game_ended_at)) >= '{first_day}'
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default="freestyle-190711.ark_nova.scavenging_index")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    from google.cloud import bigquery

    client = bigquery.Client()
    job = client.query(SQL.format(table=a.table, source=SOURCE, first_day=FIRST_DAY), job_config=bigquery.QueryJobConfig(dry_run=a.dry_run))
    if a.dry_run:
        print(f"the query is valid; a run reads {job.total_bytes_processed / 1e9:.2f} GB")
        return
    job.result()
    t = client.get_table(a.table)
    print(f"{a.table}: {t.num_rows:,} games, {t.num_bytes / 1e6:,.0f} MB")


if __name__ == "__main__":
    main()
