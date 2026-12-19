"""Small in-process TTL cache (per Cloud Run instance)."""
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Hashable

_MISSING = object()


class TTLCache:
    def __init__(self, max_size: int = 4096, clock: Callable[[], float] = time.monotonic):
        self._items: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._max_size = max_size
        self._clock = clock
        self._lock = threading.Lock()
        self._loading: dict[Hashable, threading.Lock] = {}     # one lock per key being loaded

    def _get(self, key: Hashable) -> Any:
        with self._lock:
            hit = self._items.get(key)
            if hit and hit[0] > self._clock():
                self._items.move_to_end(key)
                return hit[1]
        return _MISSING

    def peek(self, key: Hashable, default: Any = None) -> Any:
        """The cached value for `key` if it is still fresh, else `default` (nothing is loaded)."""
        value = self._get(key)
        return default if value is _MISSING else value

    def put(self, key: Hashable, value: Any, seconds: float) -> None:
        """Keeps `value` for `key` for `seconds` (a batch lookup fills one entry per item)."""
        with self._lock:
            self._items[key] = (self._clock() + seconds, value)
            self._items.move_to_end(key)
            while len(self._items) > self._max_size:
                self._items.popitem(last=False)

    def get_or_load(self, key: Hashable, load: Callable[[], Any], ttl: Callable[[Any], float]) -> Any:
        """Cached value for `key`, else `load()` it and keep it for `ttl(value)` seconds (e.g. empty results expire sooner). Requests for the same key that arrive
        while it is loading wait for that load instead of loading it again (a BigQuery lookup is billed per query: the quick and the full replay of a table come together)."""
        if (value := self._get(key)) is not _MISSING:
            return value
        with self._lock:
            gate = self._loading.setdefault(key, threading.Lock())
        with gate:
            if (value := self._get(key)) is not _MISSING:          # (loaded while this one waited)
                return value
            try:
                value = load()
                with self._lock:
                    self._items[key] = (self._clock() + ttl(value), value)
                    self._items.move_to_end(key)
                    while len(self._items) > self._max_size:
                        self._items.popitem(last=False)
            finally:
                with self._lock:
                    if self._loading.get(key) is gate:
                        del self._loading[key]
        return value
