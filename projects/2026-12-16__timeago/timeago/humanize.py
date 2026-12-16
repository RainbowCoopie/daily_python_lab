# 相对时间与时长。
from __future__ import annotations

SECOND = 1
MINUTE = 60
HOUR = 3600
DAY = 86400

MONTH_DAYS = 30.5


def _units(seconds: float) -> tuple[str, int]:
    """把秒数换算成(单位, 数值), 用于比较与显示。"""
    if seconds < 45:
        return "秒", int(round(seconds))
    if seconds < 90:
        return "分钟", 1
    if seconds < 45 * MINUTE:
        return "分钟", int(round(seconds / MINUTE))
    if seconds < 90 * MINUTE:
        return "小时", 1
    if seconds < 22 * HOUR:
        return "小时", int(round(seconds / HOUR))
    if seconds < 36 * HOUR:
        return "天", 1
    if seconds < 26 * DAY:
        return "天", int(round(seconds / DAY))
    if seconds < 46 * DAY:
        return "个月", 1
    if seconds < 320 * DAY:
        return "个月", int(round(seconds / (MONTH_DAYS * DAY)))
    if seconds < 548 * DAY:
        return "年", 1
    return "年", int(round(seconds / (365 * DAY)))


def time_ago(seconds: float) -> str:
    """过去的时间怎么说。"""
    if seconds < 0:
        return time_until(-seconds)
    unit, value = _units(seconds)
    if unit == "秒":
        return "刚刚"
    return f"{value} {unit}前"


def time_until(seconds: float) -> str:
    """未来的时间怎么说。"""
    if seconds < 0:
        return time_ago(-seconds)
    unit, value = _units(seconds)
    if unit == "秒":
        return "马上"
    return f"还要 {value} {unit}"


def humanize_duration(seconds: float, *, parts: int = 2) -> str:
    """多单位时长, 默认只保留前两档。"""
    if seconds < 0:
        raise ValueError("时长不能为负")
    if parts < 1:
        raise ValueError("parts 至少为 1")

    remaining = int(round(seconds))
    pieces: list[str] = []
    for unit_name, unit_seconds in (("天", DAY), ("小时", HOUR), ("分钟", MINUTE), ("秒", SECOND)):
        if remaining >= unit_seconds and len(pieces) < parts:
            count, remaining = divmod(remaining, unit_seconds)
            pieces.append(f"{count} {unit_name}")
        elif len(pieces) >= parts:
            break
    if not pieces:
        return "0 秒"
    return " ".join(pieces)
