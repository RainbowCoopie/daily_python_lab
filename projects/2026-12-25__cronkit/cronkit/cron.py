# cron 五段式解析与触发计算。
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
