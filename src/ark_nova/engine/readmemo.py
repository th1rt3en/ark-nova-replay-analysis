"""A memo for the read-only helpers of a state (icon counts, covered spaces, endgame points) while code that changes no state asks for them many times.

The view of one replay step asks for the same endgame points three times (the live count, the lines by sponsor, the appeal lines) and every sponsor asks for
the icon counts and the covered spaces again. Inside `read_memo()` a decorated helper is computed once per state object and arguments; outside it the helpers
run as before. Only for code that changes no state while the memo lives: the memo is keyed by the object (which it keeps, so its id is not reused). The values
are shared between the callers, so a caller must not change what it gets (they only read it).
"""
import contextlib
import contextvars
import functools

_MEMO: contextvars.ContextVar = contextvars.ContextVar("engine_read_memo", default=None)


@contextlib.contextmanager
def read_memo():
    if _MEMO.get() is not None:
        yield
        return
    token = _MEMO.set({})
    try:
        yield
    finally:
        _MEMO.reset(token)


def cached(fn):
    """`fn(state, *args)` computed once per state and args inside `read_memo()`. A raised error is not kept (the next call raises it again)."""
    @functools.wraps(fn)
    def wrapper(state, *args):
        memo = _MEMO.get()
        if memo is None:
            return fn(state, *args)
        key = (fn, id(state), args)
        hit = memo.get(key)
        if hit is None or hit[0] is not state:
            hit = (state, fn(state, *args))
            memo[key] = hit
        return hit[1]
    return wrapper
