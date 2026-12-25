from datetime import datetime

from cronkit import next_times, parse


def test_matches_weekday_morning() -> None:
    spec = parse("0 9 * * 1-5")
    assert spec.matches(datetime(2026, 1, 5, 9, 0)) is True     # 周一
    assert spec.matches(datetime(2026, 1, 10, 9, 0)) is False    # 周六
    assert spec.matches(datetime(2026, 1, 5, 9, 1)) is False


def test_dom_or_dow_when_both_restricted() -> None:
    """0 0 13 * 5 的语义是「13 号 或 周五」, 不是「13 号且周五」。"""
    spec = parse("0 0 13 * 5")
    assert spec.matches(datetime(2026, 1, 13, 0, 0)) is True     # 13 号, 周二
    assert spec.matches(datetime(2026, 1, 2, 0, 0)) is True      # 周五, 2 号
    assert spec.matches(datetime(2026, 1, 7, 0, 0)) is False     # 周三, 7 号


def test_star_prefixed_day_field_uses_and() -> None:
    """*/2 以 * 开头, 算「未受限」—— 于是变成 AND: 奇数日且周一。"""
    spec = parse("0 3 */2 * 1")
    assert spec.matches(datetime(2026, 1, 19, 3, 0)) is True     # 周一, 19 号(奇数)
    assert spec.matches(datetime(2026, 1, 12, 3, 0)) is False    # 周一, 12 号(偶数)
    assert spec.matches(datetime(2026, 1, 13, 3, 0)) is False    # 周二, 13 号(奇数)


def test_only_one_field_restricted() -> None:
    assert parse("0 0 1 * *").matches(datetime(2026, 2, 1, 0, 0)) is True
    assert parse("0 0 * * 1").matches(datetime(2026, 1, 5, 0, 0)) is True


def test_next_every_day_at_nine() -> None:
    got = next_times("0 9 * * *", datetime(2026, 1, 1, 0, 0), count=3)
    assert got == [
        datetime(2026, 1, 1, 9, 0),
        datetime(2026, 1, 2, 9, 0),
        datetime(2026, 1, 3, 9, 0),
    ]


def test_next_is_strictly_after() -> None:
    got = next_times("0 9 * * *", datetime(2026, 1, 1, 9, 0), count=1)
    assert got == [datetime(2026, 1, 2, 9, 0)]


def test_next_accepts_parsed_schedule() -> None:
    spec = parse("*/30 * * * *")
    assert next_times(spec, datetime(2026, 1, 1, 0, 0), count=2) == [
        datetime(2026, 1, 1, 0, 30),
        datetime(2026, 1, 1, 1, 0),
    ]


def test_count_zero() -> None:
    assert next_times("* * * * *", datetime(2026, 1, 1), count=0) == []


def test_leap_day() -> None:
    got = next_times("0 0 29 2 *", datetime(2026, 1, 1), count=1)
    assert got == [datetime(2028, 2, 29, 0, 0)]


def test_impossible_date_returns_empty() -> None:
    """2 月 31 日永远不存在 —— 要有搜索上限而不是死循环。"""
    assert next_times("0 0 31 2 *", datetime(2026, 1, 1), count=1) == []


def test_weekday_only_runs_on_monday() -> None:
    got = next_times("0 8 * * 1", datetime(2026, 1, 1, 0, 0), count=2)
    assert [moment.weekday() for moment in got] == [0, 0]
    assert got[0] == datetime(2026, 1, 5, 8, 0)


def test_next_with_seconds_is_strict() -> None:
    got = next_times("* * * * *", datetime(2026, 1, 1, 0, 0, 30), count=1)
    assert got == [datetime(2026, 1, 1, 0, 1)]
