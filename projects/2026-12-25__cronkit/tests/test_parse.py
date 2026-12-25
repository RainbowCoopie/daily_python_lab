import pytest

from cronkit import parse


def test_every_minute() -> None:
    spec = parse("* * * * *")
    assert len(spec.minutes) == 60
    assert len(spec.hours) == 24
    assert len(spec.days) == 31
    assert len(spec.months) == 12
    assert spec.weekdays == frozenset(range(7))


def test_minute_list() -> None:
    assert parse("0,30 * * * *").minutes == frozenset({0, 30})


def test_minute_step() -> None:
    assert parse("*/15 * * * *").minutes == frozenset({0, 15, 30, 45})


def test_range_with_step() -> None:
    assert parse("0-10/3 * * * *").minutes == frozenset({0, 3, 6, 9})


def test_hour_range() -> None:
    assert parse("0 9-17 * * *").hours == frozenset(range(9, 18))


def test_month_names() -> None:
    assert parse("0 0 * jan *").months == frozenset({1})


def test_weekday_names() -> None:
    assert parse("0 0 * * mon").weekdays == frozenset({1})


def test_sunday_as_seven_means_zero() -> None:
    assert parse("0 0 * * 7").weekdays == frozenset({0})


def test_weekday_list_with_seven() -> None:
    assert parse("0 0 * * 5-7").weekdays == frozenset({0, 5, 6})


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "* * * *",              # 只有 4 段
        "* * * * * *",          # 6 段
        "60 * * * *",           # 分钟越界
        "* 24 * * *",           # 小时越界
        "* * 0 * *",            # 日从 1 开始
        "* * 32 * *",           # 日越界
        "* * * 13 *",           # 月越界
        "* * * * 8",            # 星期最大 7
        "*/0 * * * *",          # 步长为 0
        "10-5 * * * *",         # 范围倒序
        "0 0 * foo *",          # 未知月份名
    ],
)
def test_invalid_expressions_rejected(expression: str) -> None:
    with pytest.raises(ValueError):
        parse(expression)
