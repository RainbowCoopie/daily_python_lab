import pytest

from timeago import time_ago, time_until


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (0, "刚刚"),
        (44, "刚刚"),
        (45, "1 分钟前"),
        (89, "1 分钟前"),
        (90, "2 分钟前"),
        (44 * 60, "44 分钟前"),
        (45 * 60, "1 小时前"),
        (89 * 60, "1 小时前"),
        (90 * 60, "2 小时前"),
        (21 * 3600, "21 小时前"),
        (22 * 3600, "1 天前"),
        (35 * 3600, "1 天前"),
        (36 * 3600, "2 天前"),
        (25 * 86400, "25 天前"),
        (26 * 86400, "1 个月前"),
        (45 * 86400, "1 个月前"),
        (46 * 86400, "2 个月前"),
        (320 * 86400, "1 年前"),
        (547 * 86400, "1 年前"),
        (548 * 86400, "2 年前"),
    ],
)
def test_threshold_table(seconds: int, expected: str) -> None:
    assert time_ago(seconds) == expected


def test_future_uses_prefix() -> None:
    assert time_until(90) == "还要 2 分钟"
    assert time_until(22 * 3600) == "还要 1 天"


def test_future_small_is_immediate() -> None:
    assert time_until(10) == "马上"


def test_negative_switches_direction() -> None:
    assert time_ago(-90) == "还要 2 分钟"
    assert time_until(-90) == "2 分钟前"
