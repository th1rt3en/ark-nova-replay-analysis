"""The engine bundle the play page runs in the browser (Pyodide) to play its own moves at once (docs/live_local_moves_plan.md).

The zip holds the packages `live.local.predict` needs (the engine, its data, the projection and the log lines), their source as it is
now; nothing of the server's own side (settings, storage, keeper, registry: no names of buckets or tables beyond the replay index's docstring).
A module the bundle lacks only makes `predict` answer None (the move goes to the server). Its name carries a hash of that content: `GET /api/live/config` gives the hash of the code the server runs, and the page plays
locally only with the bundle of the same hash, so a page never predicts with other rules than the server applies.
"""
from __future__ import annotations

import functools
import hashlib
import io
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]                                   # src/ark_nova
PACKAGES = ("data", "engine", "live", "parser", "replay", "storage")
MODULES = ("__init__.py", "names.py")
ONLY = {"storage": {"__init__.py", "index.py", "cache.py"}}                  # (replay/view.py reads TableRecord; the rest of storage (GCS, BigQuery, uploads) is the server's)
LEAVE_OUT = {"live/service.py", "live/keeper.py", "live/registry.py", "live/archive.py", "live/lobbies.py", "live/chat.py",
             "live/presence.py", "live/fake.py", "live/offered.py"}                              # the server's side of live play: never imported by predict


def files() -> list[tuple[str, Path]]:
    """(name in the zip, file) of every file of the bundle, in a fixed order."""
    out = [(f"ark_nova/{m}", ROOT / m) for m in MODULES]
    for pkg in PACKAGES:
        for f in sorted((ROOT / pkg).rglob("*")):
            rel = f.relative_to(ROOT).as_posix()
            if pkg in ONLY and f.name not in ONLY[pkg]:
                continue
            if f.is_file() and f.suffix in (".py", ".json") and "__pycache__" not in rel and rel not in LEAVE_OUT:
                out.append((f"ark_nova/{rel}", f))
    return out


@functools.lru_cache(maxsize=1)
def build() -> tuple[str, bytes]:
    """(hash, zip bytes); the zip is the same bytes for the same content (fixed dates), the hash is over the names and contents."""
    h = hashlib.sha1()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, f in files():
            data = f.read_bytes()
            h.update(name.encode() + b"\0" + data + b"\0")
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return h.hexdigest()[:16], buf.getvalue()


def digest() -> str:
    return build()[0]


def file_name() -> str:
    return f"engine-{digest()}.zip"
