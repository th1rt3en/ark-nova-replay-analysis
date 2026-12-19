"""`BigQueryIndex.logged_among`: one query for every table not cached yet (the tournament pages' Replay links), the answers kept per table."""
import pytest

pytest.importorskip("google.cloud.bigquery")

from ark_nova.storage.index import BigQueryIndex


class _Job:
    def __init__(self, rows):
        self._rows = rows

    def result(self):
        return self._rows


class _Client:
    def __init__(self, logged):
        self.logged, self.queries = logged, []

    def query(self, sql, job_config=None):
        ids = job_config.query_parameters[0].values
        self.queries.append(sorted(ids))
        return _Job([{"table_id": t} for t in ids if t in self.logged])


def test_one_query_for_the_unknown_tables_and_none_for_known_ones():
    index = BigQueryIndex("p.d.stats", "p.d.logs")
    index._client = _Client({"11", "13"})
    assert index.logged_among([11, 12, 13]) == {11, 13}
    assert index._client.queries == [["11", "12", "13"]]
    assert index.logged_among(["13", 12, 14]) == {13}
    assert index._client.queries[1:] == [["14"]]                  # (11-13 are cached, logged or not)
    assert index.logged_among([]) == set() and len(index._client.queries) == 2
