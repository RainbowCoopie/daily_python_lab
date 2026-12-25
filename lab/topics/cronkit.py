'''cron 表达式解析与下次触发时间: 含 Vixie cron 对"日/周同时受限"的 OR 规则。

灵感来源:
- POSIX/Vixie 的规则: 当"几号"和"星期几"**都被限制**(不是 `*`)时, 任一匹配就触发;
  vixie 本人在 issue 里确认这就是 POSIX 的定义
  (https://github.com/vixie/cron/issues/29)
- 一个极其反直觉的细节: **以 `*` 开头的字段(比如 `*/2`)在 Vixie 眼里算"未受限"**,
  此时两个字段改成 AND。所以 `0 3 */2 * 1` 是"每两天里逢周一"的那几天,
  不是"每两天，或者每周一"。有实现正好在这里出了 bug
  (https://github.com/gcs8/truenas-jbod-ui/issues/815)
- 字段规则: 分钟 0-59, 小时 0-23, 日 1-31, 月 1-12(可用 jan..dec), 星期 0-7
  (0 或 7 都是周日, 可用 sun..sat); 支持列表、范围、步长 `*/n` 与 `a-b/n`
  (https://manpages.debian.org/experimental/cron/crontab.5.en.html)

为什么值得单独做一层: 定时任务写错一次, 最坏的结果是**永远不触发**或者**天天在你不想要的时候触发**,
而且两者都不报错。本模块把"下一次什么时候触发"变成可测试的纯函数 —— 给定一个时间点,
算出接下来的触发时刻, 不用等一天才知道对不对。
'''

SLUG = "cronkit"
TITLE = "cron 表达式解析与下次触发"
TAGS = ["cron", "定时任务", "Vixie OR 规则", "日期计算"]
PKG = "cronkit"
SUMMARY = "解析五段 cron 表达式并算出接下来的触发时刻; 实现 Vixie 的日/周 OR 规则与 `*/n` 计为未受限。"
STACK_NOTES = [
    "日与周都被限制时是 OR; 但字段以 * 开头(包括 */2)算未受限, 此时改为 AND",
    "星期 0 和 7 都是周日; 月份/星期支持 jan..dec 与 sun..sat",
    "next_times 严格晚于给定时间, 并且有搜索上限 —— 永不触发的表达式(2 月 31 日)返回空列表",
]
NOTES = """
**那个 OR 规则**: 写 `0 0 13 * 5` 的人多半想要"每月 13 号且逢周五", 但 cron 的语义是
**每月的 13 号，再加上每个周五** —— 因为日与周两个字段都被限制了, 规范说是 OR。

**更怪的一条**: 如果其中一个字段以 `*` 开头(哪怕带了步长 `*/2`), Vixie 会把它当作"未受限",
于是两个字段的关系变成 AND。所以 `0 3 */2 * 1` 是"奇数天里恰好是周一的日子",
而不是"奇数天 ∪ 周一"。要表达"13 号或周五之外"的意图, 最稳妥的办法是拆成两条。

**`next_times` 的边界**:
- 严格晚于给定时间(给出 09:00 时, 不会立刻返回 09:00 这一刻);
- 有搜索上限(默认 6 年), 像 `0 0 31 2 *` 这种永不触发的表达式返回空列表而不是死循环;
- 只做本地时间(naive datetime), 不处理夏令时 —— 那是另一层的事。
"""

FILES = {
    "cronkit/__init__.py": '''from .cron import Schedule, next_times, parse

__all__ = ["Schedule", "parse", "next_times"]
''',
    "cronkit/cron.py": '''# cron 五段式解析与触发计算。
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

MONTH_NAMES = {name: i + 1 for i, name in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split()
)}
DOW_NAMES = {name: i for i, name in enumerate("sun mon tue wed thu fri sat".split())}


def _value(token: str, names: dict[str, int] | None, lo: int, hi: int) -> int:
    text = token.strip().lower()
    if names and text in names:
        return names[text]
    if not text.isdigit():
        raise ValueError("无法识别的字段值: " + repr(token))
    number = int(text)
    if number < lo or number > hi:
        raise ValueError(f"字段值 {number} 超出范围 {lo}-{hi}")
    return number


def _field(text: str, lo: int, hi: int, names: dict[str, int] | None = None) -> frozenset[int]:
    values: set[int] = set()
    for item in text.split(","):
        piece = item.strip()
        if not piece:
            raise ValueError("空的列表项")
        if "/" in piece:
            base, _, step_text = piece.partition("/")
            step = int(step_text) if step_text.isdigit() else 0
            if step <= 0:
                raise ValueError("步长必须为正整数: " + repr(piece))
        else:
            base, step = piece, 1

        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            left, _, right = base.partition("-")
            start, end = _value(left, names, lo, hi), _value(right, names, lo, hi)
            if start > end:
                raise ValueError("范围起点大于终点: " + repr(piece))
        else:
            start = end = _value(base, names, lo, hi)
        values.update(range(start, end + 1, step))
    return frozenset(values)


@dataclass(frozen=True)
class Schedule:
    minutes: frozenset[int]
    hours: frozenset[int]
    days: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]
    day_star: bool
    weekday_star: bool

    def day_matches(self, day: date) -> bool:
        day_ok = day.day in self.days
        weekday_ok = (day.isoweekday() % 7) in self.weekdays
        if self.day_star or self.weekday_star:
            return day_ok and weekday_ok
        return day_ok or weekday_ok

    def matches(self, moment: datetime) -> bool:
        return (
            moment.month in self.months
            and moment.hour in self.hours
            and moment.minute in self.minutes
            and self.day_matches(moment.date())
        )


def parse(expression: str) -> Schedule:
    """解析五段式: 分 时 日 月 周。"""
    parts = str(expression).split()
    if len(parts) != 5:
        raise ValueError("cron 表达式需要 5 个字段(分 时 日 月 周), 收到 " + str(len(parts)) + " 个")
    minute, hour, day, month, weekday = parts

    weekdays = _field(weekday, 0, 7, DOW_NAMES)
    weekdays = frozenset(0 if value == 7 else value for value in weekdays)

    return Schedule(
        minutes=_field(minute, 0, 59),
        hours=_field(hour, 0, 23),
        days=_field(day, 1, 31),
        months=_field(month, 1, 12, MONTH_NAMES),
        weekdays=weekdays,
        day_star=day.startswith("*"),
        weekday_star=weekday.startswith("*"),
    )


def next_times(
    schedule: Schedule | str,
    after: datetime,
    count: int = 1,
    *,
    horizon_days: int = 366 * 6,
) -> list[datetime]:
    """严格晚于 after 的接下来 count 次触发时刻; 上限内找不到就返回已有的那些。"""
    if count <= 0:
        return []
    spec = schedule if isinstance(schedule, Schedule) else parse(schedule)
    ordered_hours = sorted(spec.hours)
    ordered_minutes = sorted(spec.minutes)
    limit = after + timedelta(days=horizon_days)

    found: list[datetime] = []
    day = after.date()
    last_day = limit.date()
    while day <= last_day:
        if day.month in spec.months and spec.day_matches(day):
            for hour in ordered_hours:
                for minute in ordered_minutes:
                    moment = datetime.combine(day, time(hour, minute))
                    if moment > after:
                        found.append(moment)
                        if len(found) >= count:
                            return found
        day += timedelta(days=1)
    return found
''',
    "tests/test_parse.py": '''import pytest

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
''',
    "tests/test_next.py": '''from datetime import datetime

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
''',
}

CHALLENGE = {
    "target": "cronkit/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 cronkit/challenge.py 中实现 upcoming(expr, after, count=3) -> list[str]: "
        "用 cronkit.cron.next_times 返回 '%Y-%m-%d %H:%M' 格式的字符串列表。不得修改其他模块。"
    ),
    "tests_content": '''from datetime import datetime

from cronkit.challenge import upcoming


def test_upcoming() -> None:
    got = upcoming("0 9 * * *", datetime(2026, 1, 1, 10, 0), 2)
    assert got == ["2026-01-02 09:00", "2026-01-03 09:00"]
''',
}
