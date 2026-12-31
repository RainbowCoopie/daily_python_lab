from ttlcache import TTLCache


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
