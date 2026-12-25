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
        self.searches: list = []                               # (the cards of the draw pile a targeted draw could have found, the one it found): `searched`


def mark(state, tag: str) -> None:
    rec = _current.get()
    if rec is not None:
        rec.marks.append((tag, copy.deepcopy(state)))


def searched(deck: list, fits, found: str) -> None:
    """A targeted draw takes the first card of `deck` that `fits` (the sandbox asks the player which one it shall be, replay/sandbox.py `draws`). Only read, like `mark`."""
    rec = _current.get()
    if rec is not None:
        rec.searches.append(([k for k in deck if fits(k)], found))


@contextlib.contextmanager
def recording():
    rec = Recording()
    token = _current.set(rec)
    try:
        yield rec
    finally:
        _current.reset(token)
