from collections.abc import Callable
from functools import lru_cache
from threading import RLock


class WorkerResource[T]:
    """Serialize cold misses as well as cache updates within one worker."""

    def __init__(self, factory: Callable[[], T]) -> None:
        self._lock = RLock()
        self._cached = lru_cache(maxsize=1)(factory)
        self.cache_info = self._cached.cache_info

    def __call__(self) -> T:
        with self._lock:
            return self._cached()

    def cache_clear(self) -> None:
        with self._lock:
            self._cached.cache_clear()

    def detach(self) -> T | None:
        with self._lock:
            value = self._cached() if self.cache_info().currsize else None
            self.cache_clear()
            return value
