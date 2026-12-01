import pytest

from ratelimit import FixedWindow, SlidingWindow


def test_fixed_window_allows_up_to_limit() -> None:
    limiter = FixedWindow(limit=3, window=10)
    assert [limiter.allow(now=0) for _ in range(4)] == [True, True, True, False]


def test_fixed_window_resets_on_new_window() -> None:
    limiter = FixedWindow(limit=2, window=10)
    assert limiter.allow(now=9) is True
    assert limiter.allow(now=9) is True
    assert limiter.allow(now=9) is False
    assert limiter.allow(now=10) is True


def test_fixed_window_boundary_spike_is_two_times_limit() -> None:
    """固定窗口的性质: 59 秒放满, 60 秒清零再放满 —— 1 秒内过了 2 倍配额。"""
    limiter = FixedWindow(limit=10, window=60)
    passed = 0
    for _ in range(10):
        passed += limiter.allow(now=59)
    for _ in range(10):
        passed += limiter.allow(now=60)
    assert passed == 20
    assert limiter.allow(now=60) is False


def test_sliding_window_has_no_boundary_spike() -> None:
    """同样的时间线, 滑动窗口拒绝第二份 —— 因为它看的是"最近 60 秒"。"""
    limiter = SlidingWindow(limit=10, window=60)
    for _ in range(10):
        assert limiter.allow(now=59) is True
    assert limiter.allow(now=60) is False


def test_sliding_window_frees_slots_after_window_passes() -> None:
    limiter = SlidingWindow(limit=2, window=10)
    assert limiter.allow(now=0) is True
    assert limiter.allow(now=0) is True
    assert limiter.allow(now=5) is False
    assert limiter.allow(now=10) is True     # t=0 那条已经滑出窗口


def test_sliding_window_retry_after() -> None:
    limiter = SlidingWindow(limit=1, window=10)
    assert limiter.retry_after(now=0) == 0.0
    assert limiter.allow(now=0) is True
    assert limiter.retry_after(now=3) == pytest.approx(7.0)
    assert limiter.retry_after(now=10) == 0.0


def test_validation() -> None:
    with pytest.raises(ValueError):
        FixedWindow(limit=0, window=1)
    with pytest.raises(ValueError):
        FixedWindow(limit=1, window=0)
    with pytest.raises(ValueError):
        SlidingWindow(limit=0, window=1)
    with pytest.raises(ValueError):
        SlidingWindow(limit=1, window=-1)


def test_independent_instances() -> None:
    first, second = FixedWindow(limit=1, window=10), FixedWindow(limit=1, window=10)
    assert first.allow(now=0) is True
    assert second.allow(now=0) is True
    assert first.allow(now=0) is False
