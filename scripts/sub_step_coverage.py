"""Which log lines of a fork move still share a board (the board-per-line work, replay/fork.py `sub_steps`): python scripts/sub_step_coverage.py [N games | game ids]

Plays the sample logs with the engine (the differential harness, as tests/test_engine_turn.py), records every engine move (engine/recorder.py) and matches its log lines
(live/bgalog.py, the fork's words) to the boards the way the fork does. Prints how many lines before the last of a move get a board of their own, and the most frequent
kinds of lines that do not: the places where a recorder mark (and a line tag in fork.py `_LINE_TAGS`) would still be needed. The last line of a move is the move's own step
and is not counted.
"""
import glob
import re
import sys
from collections import Counter
from pathlib import Path

import ark_nova.replay.differential as diff
from ark_nova.engine import recorder
from ark_nova.live import bgalog
from ark_nova.parser import parse_log
from ark_nova.replay import fork as forking
from ark_nova.replay.builder import build_replay
from ark_nova.replay.config import _sample_maps, game_from_log

ROOT = Path(__file__).resolve().parents[1]
own, shared, kinds, examples = Counter(), Counter(), Counter(), {}
_plain = diff.apply


def kind(line: str) -> str:
    words = re.sub(r"\d+", "N", re.sub(r"^P[12] ", "", line)).split()
    return " ".join(words[:3])


def recorded(state, act):
    with recorder.recording() as rec:
        new = _plain(state, act)
    try:
        lines = [x for x in bgalog.texts(state, act, new, ["P1", "P2"])["full"].split("\n") if x.strip()]
    except Exception:                                                           # noqa: BLE001
        return new
    cur = -1
    for line in lines[:-1]:
        tag = next((t for t, rx in forking._LINE_TAGS if rx.search(line)), None)
        k = next((k for k in range(cur + 1, len(rec.marks)) if rec.marks[k][0] == tag), None) if tag else None
        if k is not None:
            cur = k
            own[tag] += 1
        else:
            shared[act.kind] += 1
            kinds[kind(line)] += 1
            examples.setdefault(kind(line), line)
    return new


def main(argv):
    diff.apply = recorded
    paths = [p for p in sorted(glob.glob(str(ROOT / "log_examples" / "*.json"))) if Path(p).stem in _sample_maps()]
    ids = [a for a in argv if not a.isdigit() or len(a) > 4]
    if ids:
        paths = [p for p in paths if Path(p).stem in ids]
    elif argv:
        paths = paths[:int(argv[0])]
    for p in paths:
        parsed = parse_log(p)
        setup, cfg, seed = game_from_log(parsed)
        diff.run_differential(parsed, build_replay(parsed, setup, cfg, seed), {pid: i for i, pid in enumerate(setup.seats)})
    n_own, n_shared = sum(own.values()), sum(shared.values())
    print(f"{len(paths)} games: {n_own} lines with a board of their own, {n_shared} sharing the board before them ({n_own * 100 // max(1, n_own + n_shared)} % own)")
    print("own, by kind:", dict(own))
    print("sharing, by engine move:", dict(shared.most_common(12)))
    print("sharing, the most frequent kinds of lines:")
    for k, n in kinds.most_common(25):
        print(f"  {n:5}  {k:40}  e.g. {examples[k][:90]}")


if __name__ == "__main__":
    main(sys.argv[1:])
