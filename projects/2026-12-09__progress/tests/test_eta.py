import pytest

from progress import Estimator


def test_first_sample_has_no_rate() -> None:
    estimator = Estimator()
    assert estimator.update(0, now=0.0) is None
    assert estimator.rate is None


def test_rate_from_two_samples_with_alpha_one() -> None:
    """alpha=1 时不平滑, 直接取瞬时值, 便于验证公式。"""
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    assert estimator.update(10, now=2.0) == pytest.approx(5.0)


def test_ema_weights_recent_samples() -> None:
    estimator = Estimator(alpha=0.5)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)          # 瞬时 10
    assert estimator.update(30, now=2.0) == pytest.approx(0.5 * 20 + 0.5 * 10)


def test_eta_uses_smoothed_rate() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)          # 每秒 10 个
    assert estimator.eta(total=100, done=10) == pytest.approx(9.0)


def test_eta_is_none_before_samples() -> None:
    assert Estimator().eta(total=100, done=0) is None


def test_eta_is_zero_when_finished() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)
    assert estimator.eta(total=10, done=10) == 0.0


def test_eta_is_none_when_rate_is_zero() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(5, now=0.0)
    estimator.update(5, now=1.0)           # 一秒内没有进展
    assert estimator.rate == 0.0
    assert estimator.eta(total=100, done=5) is None


def test_stale_gap_resets_estimate() -> None:
    """断了一段之后不能跨空隙平均, 否则 ETA 会被一次长暂停带偏。"""
    estimator = Estimator(alpha=1.0, stale_after=60)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)
    assert estimator.rate == pytest.approx(10.0)
    estimator.update(60, now=1000.0)       # 隔了 999 秒
    assert estimator.rate is None


def test_sample_without_time_progress_is_ignored() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)
    assert estimator.update(20, now=1.0) == pytest.approx(10.0)


def test_validation() -> None:
    with pytest.raises(ValueError):
        Estimator(alpha=0)
    with pytest.raises(ValueError):
        Estimator(alpha=1.5)
    with pytest.raises(ValueError):
        Estimator(stale_after=0)
