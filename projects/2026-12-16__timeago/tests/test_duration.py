import pytest

from timeago import humanize_duration


def test_seconds_only() -> None:
    assert humanize_duration(5) == "5 秒"


def test_two_parts_by_default() -> None:
    assert humanize_duration(90061) == "1 天 1 小时"


def test_one_part() -> None:
    assert humanize_duration(90061, parts=1) == "1 天"


def test_three_parts() -> None:
    assert humanize_duration(90061, parts=3).startswith("1 天 1 小时 1 分钟")


def test_zero() -> None:
    assert humanize_duration(0) == "0 秒"


def test_negative_rejected() -> None:
    with pytest.raises(ValueError):
        humanize_duration(-1)
    with pytest.raises(ValueError):
        humanize_duration(10, parts=0)
