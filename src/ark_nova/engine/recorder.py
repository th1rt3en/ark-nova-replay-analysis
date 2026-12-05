"""Snapshots of the state while one action is applied: the fork and the sandbox show a board per log line, like the replay (owner, 2026-12-02).

Off unless a caller wraps `apply` in `recording()`; then `mark(state, tag)` keeps a copy of the state at that point (after a change the log names: the break
token moved, a gain, the action card went back to slot 1, the display was refilled). It only reads: a mark never changes the state or the RNG, so the rules and
every replay are the same with or without it. The marks are in the order the engine made the changes.
"""
import contextlib
import contextvars
import copy

_current: contextvars.ContextVar = contextvars.ContextVar("ark_nova_recorder", default=None)


class Recording:
    def __init__(self):
        self.marks: list = []                                  # (tag, a copy of the state)


def mark(state, tag: str) -> None:
    rec = _current.get()
    if rec is not None:
        rec.marks.append((tag, copy.deepcopy(state)))


@contextlib.contextmanager
def recording():
    rec = Recording()
    token = _current.set(rec)
    try:
        yield rec
    finally:
        _current.reset(token)
