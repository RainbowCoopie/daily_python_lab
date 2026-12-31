import pytest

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
