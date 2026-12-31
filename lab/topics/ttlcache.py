'''LRU + TTL 缓存: 容量淘汰与过期是两种顺序, 过期条目要先于容量淘汰被清理。

灵感来源:
- `functools.lru_cache` 只有 LRU 没有 TTL: 只要容量没满, 半小时前的旧数据就会一直返回 ——
  拿它缓存配置、汇率、外部接口结果就是 bug 温床
  (https://bbs.huaweicloud.com/blogs/536455)
- 过期是惰性的: 没有后台清扫线程, 过期条目在被访问之前一直占着内存;
  而且**过期条目要在容量淘汰之前先清掉**, 两者用不同的计数器
  (https://github.com/ujjwalbhatiaa/ttlru)
- 边界约定: `now >= expires_at` 即过期(年龄恰好等于 TTL 时已经失效); 注入的时钟应当是单调时钟
  (https://github.com/taosin/ai-engineering-interview-handbook/blob/main/learning/answers/lru-ttl-concurrency.md)

为什么值得单独做一层: 缓存有两个独立的"什么时候该走"的理由 —— 太久没用(容量淘汰)和太旧(过期)。
把两者混成一个计数器就没法排查"为什么这个值不见了"。另外 TTL 必须用**可注入的单调时钟**,
否则测试就得 sleep, 或者用 `time.time()` 遇到系统改时间就乱套。
'''

SLUG = "ttlcache"
TITLE = "LRU + TTL 缓存"
TAGS = ["LRU", "TTL", "缓存淘汰", "可注入时钟"]
PKG = "ttlcache"
SUMMARY = "带过期时间的 LRU 缓存: 容量淘汰与过期分开计数, 过期条目先清理, 时钟可注入。"
STACK_NOTES = [
    "过期判定用 now >= expires_at: 年龄恰好等于 TTL 时已经失效",
    "插入新键时先清过期条目, 不够再按 LRU 淘汰 —— 两种淘汰分别计数",
    "get 会刷新 LRU 顺序但不续期 TTL; 时钟默认 time.monotonic, 可注入用于测试",
]
NOTES = """
**两个独立维度**:
- **LRU(容量)**: 超过 maxsize 时, 淘汰最久没被访问的那条;
- **TTL(时间)**: 超过存活时间就失效, 哪怕它刚被访问过。

**几条定死的语义**(写测试时逐条覆盖):
1. `get` 命中会把它挪到"最近使用"的位置, 但**不续期 TTL** —— 过期时间从 `set` 那一刻算。
2. `get` 遇到过期条目: 删掉它, 记一次过期、一次未命中, 返回默认值。
3. `set` 一个新键时, 先清理所有过期条目; 如果还是满的, 再按 LRU 淘汰。
   这样"过期"和"被挤出"不会混为一谈。
4. `set` 已存在的键: 覆盖值与过期时间, 并标记为最近使用(不增加条目数)。
5. `now >= expires_at` 即过期(边界算过期)。
6. `in` 不改变 LRU 顺序(与字典直觉一致), 但会顺手清掉已过期的键。

**惰性**: 没有后台线程, 过期条目在被访问或被清理之前占着内存。长跑进程如果键很多且 TTL 很长,
需要的是主动清扫 —— 本模块刻意不做。
"""

FILES = {
    "ttlcache/__init__.py": '''from .cache import TTLCache

__all__ = ["TTLCache"]
''',
    "ttlcache/cache.py": '''# LRU + TTL。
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
''',
    "tests/test_basic.py": '''import pytest

from ttlcache import TTLCache


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_set_and_get() -> None:
    cache = TTLCache()
    cache.set("a", 1)
    assert cache.get("a") == 1


def test_missing_key_returns_default() -> None:
    cache = TTLCache()
    assert cache.get("nope") is None
    assert cache.get("nope", "fallback") == "fallback"


def test_get_counts_hit_and_miss() -> None:
    cache = TTLCache()
    cache.set("a", 1)
    cache.get("a")
    cache.get("b")
    assert cache.stats() == {"hits": 1, "misses": 1, "expirations": 0, "evictions": 0}


def test_overwrite_updates_value() -> None:
    cache = TTLCache()
    cache.set("a", 1)
    cache.set("a", 2)
    assert cache.get("a") == 2
    assert len(cache) == 1


def test_delete() -> None:
    cache = TTLCache()
    cache.set("a", 1)
    assert cache.delete("a") is True
    assert cache.delete("a") is False
    assert cache.get("a") is None


def test_contains() -> None:
    cache = TTLCache()
    cache.set("a", 1)
    assert "a" in cache
    assert "b" not in cache


def test_clear_keeps_stats() -> None:
    cache = TTLCache()
    cache.set("a", 1)
    cache.get("a")
    cache.clear()
    assert len(cache) == 0
    assert cache.stats()["hits"] == 1


def test_invalid_constructor_arguments() -> None:
    with pytest.raises(ValueError):
        TTLCache(maxsize=0)
    with pytest.raises(ValueError):
        TTLCache(ttl=0)
    with pytest.raises(ValueError):
        TTLCache(ttl=-1)


def test_falsy_values_are_cached() -> None:
    """0 / "" / None 这样的值是合法缓存内容, 不能和"没有"混淆。"""
    cache = TTLCache()
    cache.set("zero", 0)
    cache.set("none", None)
    assert cache.get("zero", "missing") == 0
    assert cache.get("none", "missing") is None
''',
    "tests/test_ttl.py": '''import pytest

from ttlcache import TTLCache


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_entry_alive_before_ttl() -> None:
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    clock.advance(9.9)
    assert cache.get("a") == 1


def test_entry_expires_exactly_at_ttl() -> None:
    """边界算过期: now >= expires_at。"""
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    clock.advance(10)
    assert cache.get("a") is None


def test_expired_get_counts_as_miss_and_expiration() -> None:
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    clock.advance(11)
    cache.get("a")
    assert cache.stats()["expirations"] == 1
    assert cache.stats()["misses"] == 1


def test_per_entry_ttl_overrides_default() -> None:
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("short", 1, ttl=1)
    cache.set("long", 2, ttl=100)
    clock.advance(5)
    assert cache.get("short") is None
    assert cache.get("long") == 2


def test_no_default_ttl_never_expires() -> None:
    clock = FakeClock()
    cache = TTLCache(clock=clock)
    cache.set("a", 1)
    clock.advance(10**9)
    assert cache.get("a") == 1


def test_get_does_not_extend_ttl() -> None:
    """命中会刷新 LRU, 但不续期 TTL —— 存活时间从 set 算起。"""
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    clock.advance(9)
    assert cache.get("a") == 1
    clock.advance(1)
    assert cache.get("a") is None


def test_contains_respects_expiry() -> None:
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    assert "a" in cache
    clock.advance(10)
    assert "a" not in cache


def test_set_again_refreshes_expiry() -> None:
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    clock.advance(6)
    cache.set("a", 2)
    clock.advance(6)
    assert cache.get("a") == 2


def test_len_counts_only_live_entries() -> None:
    clock = FakeClock()
    cache = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    cache.set("b", 2, ttl=100)
    clock.advance(10)
    assert len(cache) == 1


def test_invalid_per_entry_ttl() -> None:
    cache = TTLCache()
    with pytest.raises(ValueError):
        cache.set("a", 1, ttl=0)
    with pytest.raises(ValueError):
        cache.set("a", 1, ttl=-5)
''',
    "tests/test_lru.py": '''from ttlcache import TTLCache


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_evicts_least_recently_used() -> None:
    cache = TTLCache(maxsize=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")                 # a 变成最近使用
    cache.set("c", 3)              # 淘汰 b
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3


def test_eviction_counter() -> None:
    cache = TTLCache(maxsize=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("c", 3)
    assert cache.stats()["evictions"] == 1


def test_overwrite_existing_does_not_evict() -> None:
    cache = TTLCache(maxsize=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("a", 10)
    assert cache.stats()["evictions"] == 0
    assert len(cache) == 2


def test_overwrite_moves_to_most_recent() -> None:
    cache = TTLCache(maxsize=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("a", 10)             # a 变成最近使用
    cache.set("c", 3)              # 淘汰 b
    assert cache.get("b") is None
    assert cache.get("a") == 10


def test_expired_entries_removed_before_eviction() -> None:
    """过期与淘汰是两回事: 过期条目先被清理, 不占淘汰名额。"""
    clock = FakeClock()
    cache = TTLCache(maxsize=2, clock=clock)
    cache.set("a", 1, ttl=5)
    cache.set("b", 2, ttl=100)
    clock.advance(6)
    cache.set("c", 3)
    stats = cache.stats()
    assert stats["expirations"] == 1
    assert stats["evictions"] == 0
    assert cache.get("b") == 2
    assert cache.get("c") == 3


def test_maxsize_one() -> None:
    cache = TTLCache(maxsize=1)
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") is None
    assert cache.get("b") == 2


def test_contains_does_not_refresh_lru_order() -> None:
    cache = TTLCache(maxsize=2)
    cache.set("a", 1)
    cache.set("b", 2)
    "a" in cache                   # 只是查询, 不改变顺序
    cache.set("c", 3)              # 淘汰 a
    assert cache.get("a") is None
    assert cache.get("b") == 2
''',
}

CHALLENGE = {
    "target": "ttlcache/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 ttlcache/challenge.py 中实现 summary(cache) -> str: "
        "用 TTLCache.stats(), 返回 'hits=2 misses=1 expirations=0 evictions=1' 这种按字典序拼接的摘要。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from ttlcache import TTLCache
from ttlcache.challenge import summary


def test_summary() -> None:
    cache = TTLCache(maxsize=2)
    cache.set("a", 1); cache.set("b", 2); cache.get("a"); cache.get("zzz"); cache.set("c", 3)
    assert summary(cache) == "evictions=1 expirations=0 hits=1 misses=1"
''',
}
