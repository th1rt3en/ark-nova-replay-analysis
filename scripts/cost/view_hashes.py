"""A hash of the whole replay view and of the engine states kept for forks, per log, and the build time: run it before and after a speed change, the hashes must not move.

    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/cost/view_hashes.py out.json 25          # every 120th log of log_examples/, 25 of them
    PYTHONHASHSEED=0 PYTHONPATH=src python scripts/cost/view_hashes.py out.json 642364722 650308990
    python scripts/cost/view_hashes.py --compare before.json after.json

Run both sides from the same folder (the code reads data_manual/, web/ ... next to src/: a copy of src/ elsewhere builds other replays): keep the changed files aside,
`git checkout HEAD -- <files>`, hash, put them back, hash again.
"""
import hashlib
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]


def main(argv: list) -> None:
    if argv[0] == "--compare":
        a, b = (json.loads(pathlib.Path(f).read_text()) for f in argv[1:3])
        same = [t for t in a if t in b and a[t]["view"] == b[t]["view"] and a[t]["states"] == b[t]["states"]]
        print(f"identical {len(same)} of {len(a)}; differ: {[t for t in a if t not in same]}")
        ta, tb = sum(a[t]["s"] for t in a), sum(b[t]["s"] for t in b if t in a)
        print(f"build time {ta:.1f} s -> {tb:.1f} s ({tb / ta:.0%})")
        return
    sys.path.insert(0, str(ROOT / "scripts"))
    import dev_server
    from ark_nova.replay.view import build_replay_view
    out_file, ids = argv[0], argv[1:]
    if len(ids) == 1 and len(ids[0]) < 4:
        logs = sorted(p.stem for p in (ROOT / "log_examples").glob("*.json"))
        ids = logs[::max(1, len(logs) // int(ids[0]))][:int(ids[0])]
    idx, out = dev_server.LocalIndex(None), {}
    for t in ids:
        raw = json.loads((ROOT / "log_examples" / f"{t}.json").read_text(encoding="utf8"))
        t0 = time.perf_counter()
        try:
            view, states = build_replay_view(raw, idx.find(int(t)), with_states=True)
            h = hashlib.sha1(json.dumps(view, sort_keys=True, default=str).encode()).hexdigest()
            hs = hashlib.sha1(json.dumps([None if s is None else s.to_dict() for s in states], sort_keys=True, default=str).encode()).hexdigest()
        except Exception as ex:  # noqa: BLE001 - a log that does not build is a result too (it must fail the same way on both sides)
            h = hs = f"error {type(ex).__name__}: {ex}"
        out[t] = {"view": h, "states": hs, "s": round(time.perf_counter() - t0, 2)}
        print(t, out[t], flush=True)
    pathlib.Path(out_file).write_text(json.dumps(out, indent=4))


if __name__ == "__main__":
    main(sys.argv[1:])
