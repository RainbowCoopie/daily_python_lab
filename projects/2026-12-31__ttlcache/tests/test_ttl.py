import pytest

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
