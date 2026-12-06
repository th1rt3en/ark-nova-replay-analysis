"""GCS_USER_PROJECT: off = the calls are unchanged; on = every bucket is opened with the billing project (Requester Pays).

Checked with the real storage client (anonymous, no request is sent: a listing only goes out when it is iterated). A fake client that accepted any argument hid
that `Client.list_blobs` takes no `user_project` (2026-12-06)."""
import pytest

storage = pytest.importorskip("google.cloud.storage")

from ark_nova.storage import gcs


def _client():
    return storage.Client.create_anonymous_client()


def test_off_sends_nothing(monkeypatch):
    monkeypatch.delenv("GCS_USER_PROJECT", raising=False)
    c = _client()
    assert gcs.bucket(c, "b").user_project is None
    it = gcs.list_blobs(c, "b", prefix="p/")
    assert it.extra_params.get("prefix") == "p/" and "userProject" not in it.extra_params


def test_on_sends_the_billing_project(monkeypatch):
    monkeypatch.setenv("GCS_USER_PROJECT", "my-project")
    c = _client()
    assert gcs.bucket(c, "b").user_project == "my-project"
    it = gcs.list_blobs(c, "b", prefix="p/")
    assert it.extra_params.get("prefix") == "p/" and it.extra_params.get("userProject") == "my-project"
