"""Requests for tables that are not logged yet."""
import logging

log = logging.getLogger(__name__)


def request_log(table_id: int) -> None:
    """Only a line in the server log (nothing reads it automatically): the answer to the page says so and points to the extension and the upload guide,
    which bring the log themselves. A real queue (a BigQuery table, Pub/Sub or Cloud Tasks for a downloader job) does not exist yet."""
    log.info("log asked for table %s, which is not indexed (not queued anywhere)", table_id)
