import pytest

from ratelimit import TokenBucket


def test_burst_up_to_capacity() -> None:
    bucket = TokenBucket(rate=1, capacity=3)
    assert [bucket.allow(now=0) for _ in range(4)] == [True, True, True, False]


def test_refill_over_time() -> None:
    bucket = TokenBucket(rate=2, capacity=2)
    bucket.allow(now=0)
    bucket.allow(now=0)
    assert bucket.allow(now=0) is False
    assert bucket.allow(now=1) is True      # 1 秒补 2 个


def test_refill_capped_at_capacity() -> None:
    bucket = TokenBucket(rate=1, capacity=2)
    bucket.allow(now=0)
    bucket.allow(now=0)
    bucket.allow(now=100)                   # 长时间空闲后仍有补充
    assert bucket.tokens <= 2


def test_take_multiple_tokens() -> None:
    bucket = TokenBucket(rate=1, capacity=10)
    assert bucket.allow(n=5, now=0) is True
    assert bucket.allow(n=6, now=0) is False
    assert bucket.allow(n=5, now=0) is True


def test_partial_refill_is_kept() -> None:
    bucket = TokenBucket(rate=1, capacity=2)
    bucket.allow(now=0)
    bucket.allow(now=0)
    assert bucket.allow(now=0.5) is False
    assert bucket.allow(now=1.0) is True    # 累计 1 个令牌


def test_validation() -> None:
    with pytest.raises(ValueError):
        TokenBucket(rate=0, capacity=1)
    with pytest.raises(ValueError):
        TokenBucket(rate=1, capacity=0)
    bucket = TokenBucket(rate=1, capacity=2)
    with pytest.raises(ValueError):
        bucket.allow(n=3)
    with pytest.raises(ValueError):
        bucket.allow(n=0)


def test_time_must_not_go_backwards() -> None:
    bucket = TokenBucket(rate=1, capacity=2)
    bucket.allow(now=5)
    with pytest.raises(ValueError):
        bucket.allow(now=1)


def test_long_idle_releases_full_capacity_burst() -> None:
    """空闲一小时之后会一次放出整个容量 —— 下游扛不住脉冲就别这么配。"""
    bucket = TokenBucket(rate=1, capacity=5)
    for _ in range(5):
        bucket.allow(now=0)
    passed = sum(bucket.allow(now=3600) for _ in range(6))
    assert passed == 5
