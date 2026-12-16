# Partition `all_games_stat_raw` by table id, and fix two columns of `all_games_stat` (done 2026-12-16)

For whoever runs the BigQuery dataset `freestyle-190711.ark_nova`. **Status: both parts were run on 2026-12-16** (owner's approval). The raw table is partitioned and clustered (checked: same rows, same distinct tables, same fingerprint as the backup; the pipeline's next append landed in it and kept the partitioning), a one-table lookup reads ~64 KB (billed the 10 MB minimum), and the view runs `scripts/bq/all_games_stat_view_fixed.sql` (checked against the old view on all 6,634,518 rows: only the two fixed columns changed). Backup: `ark_nova.all_games_stat_raw_backup_20261216` (drop it after 2026-12-23).

## Why

- **Every lookup reads the whole table.** The replay site looks up one table at a time (`WHERE table_id = …`). `all_games_stat_raw` is neither partitioned nor clustered, so BigQuery bills the full columns a query reads, however narrow the filter:
  - checking that a table exists reads the whole `table_id` column, about 60 MB;
  - a lookup through the view `all_games_stat` reads about 625 MB.
- **What partitioning changes.** Partitioned by `table_id`, a lookup reads one partition and is billed BigQuery's minimum, 10 MB. Duplicate rows of a table always carry the same `table_id`, so they all land in the same partition. The lookup still sees every copy and keeps the newest, as now.
- **Two view columns count duplicates.** `total_breaks` and `last_x_games` are computed before the view removes duplicate rows (details in part B).

## A. Partition the raw table

Same ranges as our index copy `ark_nova.table_index`: 250,000 table ids per partition, up to id 2,000,000,000.
- That is 8,000 partitions (BigQuery allows 10,000).
- The newest ids today are about 950 million, so there is room for years.
- Clustering by `table_id, player_id` keeps the rows of a table together inside its partition.

**Before you start, check how the pipeline writes the table.**
- Appending rows (load jobs with `WRITE_APPEND`, streaming, `INSERT`): nothing changes for the writer.
- `WRITE_TRUNCATE` onto the table: keeps the partitioning.
- `CREATE OR REPLACE TABLE … AS …` without the `PARTITION BY` / `CLUSTER BY` lines: drops the partitioning. Add the two lines to that statement.

**Cost of the change.**
- Step 2 reads the whole raw table once: its full size, probably a few GB, a fraction of the 1 TiB free each month. `bq query --dry_run` shows the exact amount first.
- The backup in step 4 is a table copy (free) and costs storage until it is dropped.

**1. Dry run** (free; prints the bytes the copy would read):

```sh
bq query --use_legacy_sql=false --dry_run 'SELECT * FROM `freestyle-190711.ark_nova.all_games_stat_raw`'
```

**2. Build the partitioned copy:**

```sql
CREATE TABLE `freestyle-190711.ark_nova.all_games_stat_raw_v2`
PARTITION BY RANGE_BUCKET(table_id, GENERATE_ARRAY(0, 2000000000, 250000))
CLUSTER BY table_id, player_id
AS SELECT * FROM `freestyle-190711.ark_nova.all_games_stat_raw`;
```

- `table_id` must be INT64 for `RANGE_BUCKET`. The site already queries it with an INT64 parameter, so it is.
- Column descriptions, labels and policy tags are not copied by `CREATE TABLE … AS`. Re-apply any the table has (`bq show --schema --format=prettyjson` lists them).

**3. Check the copy:**

```sql
SELECT 'old' AS t, COUNT(*) AS n, COUNT(DISTINCT table_id) AS tables, BIT_XOR(FARM_FINGERPRINT(TO_JSON_STRING(r))) AS fp
FROM `freestyle-190711.ark_nova.all_games_stat_raw` r
UNION ALL
SELECT 'new', COUNT(*), COUNT(DISTINCT table_id), BIT_XOR(FARM_FINGERPRINT(TO_JSON_STRING(r)))
FROM `freestyle-190711.ark_nova.all_games_stat_raw_v2` r;
```

Both lines must be equal. If the writer added rows in the meantime, the old line is larger; that is fine, step 5 carries them over.

**4. Swap the tables.**
- Do it at a quiet moment. Pausing the writer is best, but not required: step 5 catches up.
- The view and the scheduled query "ark_nova table_index refresh" use the table's name, so they follow the rename.

```sh
bq cp freestyle-190711:ark_nova.all_games_stat_raw freestyle-190711:ark_nova.all_games_stat_raw_backup_20261216
```

```sql
DROP TABLE `freestyle-190711.ark_nova.all_games_stat_raw`;
ALTER TABLE `freestyle-190711.ark_nova.all_games_stat_raw_v2` RENAME TO all_games_stat_raw;
```

Between the DROP and the RENAME (a few seconds), lookups and writes fail. The site retries a failed lookup on the next request.

**5. Carry over rows written between steps 2 and 4.** Any row the writer added after step 2 is in the backup but not in the new table:

```sql
INSERT INTO `freestyle-190711.ark_nova.all_games_stat_raw`
SELECT b.* FROM `freestyle-190711.ark_nova.all_games_stat_raw_backup_20261216` b
WHERE b.processed_at > (SELECT MAX(processed_at) FROM `freestyle-190711.ark_nova.all_games_stat_raw`);
```

Then run the step 3 check again, comparing the backup with the new table.

**6. Confirm a lookup is now cheap** (dry run, free). Expect about 10 MB:

```sh
bq query --use_legacy_sql=false --dry_run 'SELECT table_id, player_id FROM `freestyle-190711.ark_nova.all_games_stat_raw` WHERE table_id = 924000095'
```

**7. Drop the backup after a week** or so, once the writer is known to work with the new table.

**Rollback** (until the backup is dropped): drop the new table and copy the backup back to `all_games_stat_raw`.

**Not chosen: clustering the table in place.** `bq update --clustering_fields=table_id` is simpler. But it clusters only data written after it, and it gives no 10 MB guarantee, so lookups of older tables would stay expensive.

## B. Fix the two view columns

**The bug.** In `final`, the window functions run before the `QUALIFY` that removes duplicate rows:
- `total_breaks` (`SUM(Number of breaks triggered) OVER (PARTITION BY table_id)`) adds up every copy of a row. A table stored twice shows twice the breaks.
- `last_x_games` (`ROW_NUMBER() OVER (PARTITION BY player_id ORDER BY table_id DESC)`) numbers every copy, so a duplicated game takes up two places in a player's history.

`end_game_triggered` (`LOGICAL_OR`) is not affected.

**The fix.** Files: `scripts/bq/all_games_stat_view_current.sql` (the view as it is, read 2026-12-16) and `scripts/bq/all_games_stat_view_fixed.sql` (the fix). Three changes:
1. A first step `latest_raw` removes the duplicates once: one raw row per (`table_id`, `player_id`), the newest `processed_at`, then the highest `elo`. This is the rule `final` used.
2. `latest_players` (the opponents' Elo) reads from `latest_raw`. Before, its tie-break was `processed_at` only, so it could pick a different copy than `final` when two copies have the same `processed_at`.
3. `final` reads `latest_raw` and loses its `QUALIFY`.

**What changes for readers of the view.**
- Same rows, same columns.
- `total_breaks` and `last_x_games` change only for tables with duplicate rows, and players who have such tables.
- `opponent_elo*` changes only in the tie case of change 2.

**Check it before replacing the view.**

1. Create it under a test name:

   ```sql
   CREATE VIEW `freestyle-190711.ark_nova.all_games_stat_fixed` AS <contents of all_games_stat_view_fixed.sql>;
   ```

2. Compare it with the current view. Every row should match except in the columns named above. This reads both views once, about 1–2 GB.

   ```sql
   WITH a AS (SELECT * EXCEPT (total_breaks, last_x_games) FROM `freestyle-190711.ark_nova.all_games_stat`),
        b AS (SELECT * EXCEPT (total_breaks, last_x_games) FROM `freestyle-190711.ark_nova.all_games_stat_fixed`)
   SELECT (SELECT COUNT(*) FROM a) AS rows_old, (SELECT COUNT(*) FROM b) AS rows_new,
          (SELECT COUNT(*) FROM (SELECT TO_JSON_STRING(a) FROM a EXCEPT DISTINCT SELECT TO_JSON_STRING(b) FROM b)) AS differing_rows;
   ```

   - `differing_rows` should be 0, or only rows hit by the opponent tie case.
   - The tables whose `total_breaks` change are the duplicated ones:

     ```sql
     SELECT table_id FROM `freestyle-190711.ark_nova.all_games_stat_raw` GROUP BY table_id, player_id HAVING COUNT(*) > 1
     ```

3. Replace the view: `CREATE OR REPLACE VIEW `freestyle-190711.ark_nova.all_games_stat` AS <the fixed SQL>;`, then drop `all_games_stat_fixed`.

**A lookup through the view stays expensive even after part A.** `last_x_games` numbers a player's games across all tables. BigQuery cannot push a `WHERE table_id = …` below that window, so it still reads every row. That is why the replay site will query the raw table directly instead of the view: the same columns, the same choice of row. In the site's code that change is `storage/index.py`; it is done after part A, by the site's maintainers. Everything else that reads the view works as before.
