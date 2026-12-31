# LRU + TTL。
from __future__ import annotations

import time
from collections import OrderedDict
from typing import Any, Callable


class TTLCache:
    """带每键过期时间的 LRU 缓存; 时钟可注入。"""

    def __init__(self, maxsize: int = 128, ttl: float | None = None, *, clock: Callable[[], float] = time.monotonic) -> None:
        if maxsize < 1:
            raise ValueError("maxsize 至少为 1")
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl 必须为正, 或 None 表示不过期")
        self.maxsize = int(maxsize)
        self.ttl = ttl
        self._clock = clock
        self._data: "OrderedDict[Any, list]" = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._expirations = 0
        self._evictions = 0

    @staticmethod
    def _expired(entry: list, now: float) -> bool:
        return entry[1] is not None and now >= entry[1]

    def set(self, key: Any, value: Any, *, ttl: float | None = None) -> None:
        life = self.ttl if ttl is None else ttl
        if life is not None and life <= 0:
            raise ValueError("ttl 必须为正, 或 None 表示不过期")
        now = self._clock()
        expires = None if life is None else now + life

        if key in self._data:
            self._data[key] = [value, expires]
            self._data.move_to_end(key)
            return

        for stale in [k for k, entry in self._data.items() if self._expired(entry, now)]:
            del self._data[stale]
            self._expirations += 1
        while len(self._data) >= self.maxsize:
            self._data.popitem(last=False)
            self._evictions += 1
        self._data[key] = [value, expires]

    def get(self, key: Any, default: Any = None) -> Any:
        entry = self._data.get(key)
        if entry is None:
            self._misses += 1
            return default
        if self._expired(entry, self._clock()):
            del self._data[key]
            self._expirations += 1
            self._misses += 1
            return default
        self._data.move_to_end(key)
        self._hits += 1
        return entry[0]

    def __contains__(self, key: Any) -> bool:
        entry = self._data.get(key)
        if entry is None:
            return False
        if self._expired(entry, self._clock()):
            del self._data[key]
            self._expirations += 1
            return False
        return True

    def delete(self, key: Any) -> bool:
        return self._data.pop(key, None) is not None

    def clear(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        now = self._clock()
        for stale in [k for k, entry in self._data.items() if self._expired(entry, now)]:
            del self._data[stale]
            self._expirations += 1
        return len(self._data)

    def stats(self) -> dict[str, int]:
        return {
            "hits": self._hits,
            "misses": self._misses,
            "expirations": self._expirations,
            "evictions": self._evictions,
        }
