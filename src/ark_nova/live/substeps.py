"""Live play: the lines of a move one by one, each with its board, for every viewer (the fork's sub-steps, replay/fork.py `sub_steps`, in live play).

A move is played inside `engine.recorder.recording()`; its marks are the boards between the lines. `bgalog.rows` gives every line as each viewer reads it, `fork.line_boards`
which board each line shows (matched on the record's words, so every viewer's line has the board of the same moment). Every board goes through the same hiding as the
move's own view (`projection.project`): what a viewer may not see is never in an in-between board either. A viewer's lines before its last become `subs`, each board a
patch against the move's own view of that viewer, which travels in the same message (the page rebuilds the board from that view alone); `sub_label` is the text of the
move's own step (its last line). The record keeps the full lines as an exported fork does (`fork_export.sub_patches`, read by `replay/from_record.py`).

The boards are for the eye only: anything that goes wrong here leaves the move without lines, as before, and never stops it.
"""
import json
import logging

from ark_nova.engine.actions import Action
from ark_nova.engine.state import GameState
from ark_nova.live import bgalog, jsonpatch, projection
from ark_nova.replay import fork as forking

log = logging.getLogger(__name__)
MAX_BYTES = 200_000                     # (the lines of one viewer for one move, as JSON; far above what a move needs, 3 KB at most in the sample games: past it the move has no lines)


def viewer_subs(old: GameState, act: Action, new: GameState, names: list, marks: list, views: dict) -> dict:
    """{role: {"subs": [{label, patch}], "sub_label": text}} for the viewers of `views` (projection.views of `new`) that read two lines or more; {} when none does."""
    if not marks:
        return {}
    try:
        rows = bgalog.rows(old, act, new, names)
        if not rows:
            return {}
        boards = forking.line_boards([r["full"] for r in rows], marks)
        out = {}
        for role, item in views.items():
            mine = [(r[role], k) for r, k in zip(rows, boards) if r.get(role)]
            if len(mine) < 2:
                continue
            base = item["view"]
            subs = []
            for text, k in mine[:-1]:
                board = projection.project(old if k is None else marks[k][1], role)
                for key, value in base.items():                          # (what the service adds to the move's view after the projection, `to_act` and the clocks, stays as it is)
                    board.setdefault(key, value)
                subs.append({"label": text, "patch": jsonpatch.diff(base, board)})
            if len(json.dumps(subs, separators=(",", ":"))) > MAX_BYTES:
                return {}                                                    # (all viewers or none: the same move must not look different in length for one of them)
            out[role] = {"subs": subs, "sub_label": mine[-1][0]}
        return out
    except Exception:                                                        # noqa: BLE001
        log.exception("the lines of a live move could not be built")
        return {}


def record_subs(old: GameState, marks: list, full_label: str) -> list:
    """The full lines of the move with their boards for the record ([{label, patch}], patches chained from the position before the move); [] when there are none."""
    if not marks:
        return []
    from ark_nova.replay import fork_export
    return fork_export.sub_patches(old, marks, full_label)
