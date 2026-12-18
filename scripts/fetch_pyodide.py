"""Pyodide, the Python of the play page's engine worker (web/js/engine-worker.js, docs/live_local_moves_plan.md), served by our own site.

`python scripts/fetch_pyodide.py` downloads the five core files of the pinned version once into build/pyodide-<version>/ (git-ignored) and checks
their SHA-256; `deploy_pages.py` copies them to `py/pyodide/` of the site, the local server serves them from build/ (`api/main.py`).
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

VERSION = "0.29.0"
BASE = f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/"
FILES = {
    "pyodide.js": "4b189b200cd62705bded5c3982e8ea9edfb4757aae03308f13f7431009992554",
    "pyodide.asm.js": "f1e70077bd701757b2798fc57f540fe39cf23d36ee5cd7c1a9b3a6f35cf500a7",
    "pyodide.asm.wasm": "615172c6b2f5efe53e41d0201a98eb37c1f3aa7675d11cb06b6079b3a6b2bef5",
    "python_stdlib.zip": "e389fbdc394a00d31ff0624386c9e3e52e04727130ac73597a99c477afe4f1ca",
    "pyodide-lock.json": "701557726114e9a968d2088153414b2f126b8631aa734ed98eaf1797d4e4d087",
}
ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "build" / f"pyodide-{VERSION}"


def _ok(path: Path, sha: str) -> bool:
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha


def ensure() -> Path:
    """The folder with the checked files (downloaded the first time)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, sha in FILES.items():
        path = CACHE / name
        if _ok(path, sha):
            continue
        req = urllib.request.Request(BASE + name, headers={"User-Agent": "park-nova-build"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit(f"{name}: the download does not have the pinned SHA-256")
        path.write_bytes(data)
    return CACHE


if __name__ == "__main__":
    print(ensure())
    sys.exit(0)
