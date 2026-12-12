"""Casting C7: no spectator / seat payload or log line holds a card that role may not see, and the caster view is both seats'
views (scripts/cast_audit.py, a random tournament game through LiveService + FakeKeeper)."""
import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("cast_audit", Path(__file__).resolve().parents[1] / "scripts" / "cast_audit.py")
cast_audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cast_audit)


@pytest.mark.parametrize("seed,mw", [(1, True), (2, False)])
def test_cast_audit_clean(seed, mw):
    out = cast_audit.audit(seed, "random-mirrored", mw, 250)
    assert out["problems"] == {}, out
