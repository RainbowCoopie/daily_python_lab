'''相对时间与时长的人话表示: 阈值不是整数倍, 这是刻意的。

灵感来源:
- Moment.js 的 fromNow 阈值表: 0~44 秒显示"几秒前", 45~89 秒显示"一分钟前",
  90 秒~44 分钟显示"N 分钟前", 45~89 分钟显示"一小时前", 90 分钟~21 小时显示"N 小时前",
  22~35 小时显示"一天前", 36 小时~25 天显示"N 天前", 26~45 天显示"一个月前"……
  (https://momentjs.com/docs/)
- 相同的表也有中文站点版本, 便于核对各档边界
  (http://momentjs.cn/docs/)
- humanize 的 humanize.naturaltime 把时间圆整到"最近的有意义单位", 月份按月均 30.5 天算是它的做法
  (https://github.com/python-humanize/humanize/blob/main/src/humanize/time.py)

为什么值得单独做一层: 相对时间看起来简单, 但**边界数字写错一次就永远错**。
比如把"45 秒"写成"60 秒", 用户会看到"60 秒前"而不是"1 分钟前", 界面显得很业余;
把"22 小时"写成"24 小时", 跨天提醒就会晚 2 小时出现。这些阈值是有约定的, 不是随手定的。
'''

SLUG = "timeago"
TITLE = "相对时间与时长的人话表示"
TAGS = ["相对时间", "阈值表", "中文文案", "时长格式化"]
PKG = "timeago"
SUMMARY = '把秒数说成人话: "3 分钟前"/"2 天前", 阈值沿用 Moment 的分档; 另有多单位时长 "1 天 3 小时"。'
STACK_NOTES = [
    "阈值不取整数倍: 45 秒升分钟、22 小时升天、26 天升月 —— 边界跳变才不突兀",
    "未来时间用前缀「还要」, 过去用后缀「前」, 两者共用同一套阈值",
    "多单位时长只保留前两档, 再细就是在制造噪声",
]
NOTES = """
**为什么阈值不是整数倍**: 如果在 60 秒整跳到"1 分钟前", 那么 59 秒时显示"59 秒前"、
60 秒时突然显示"1 分钟前", 视觉上很跳。Moment 的做法是提前半档跳:
45 秒就开始说"1 分钟前", 一直持续到 89 秒(也就是 1.5 分钟), 然后交给"2 分钟前"。
这样用户看到的数字变化更平滑。

**中文文案的取舍**: 中文没有单复数, 所以省掉了 "a minute / 2 minutes" 的区分;
但仍然保留"几秒前"这种不报具体秒数的说法 —— 报出"37 秒前"反而显得机械。

**多单位时长**里默认只保留前两档: "1 天 3 小时" 足够了, 再往后加"2 分 5 秒"只是噪声。
"""

FILES = {
    "timeago/__init__.py": '''from .humanize import humanize_duration, time_ago, time_until

__all__ = ["time_ago", "time_until", "humanize_duration"]
''',
    "timeago/humanize.py": '''# 相对时间与时长。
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
''',
    "tests/test_time_ago.py": '''import pytest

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
''',
    "tests/test_duration.py": '''import pytest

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
''',
}

CHALLENGE = {
    "target": "timeago/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 timeago/challenge.py 中实现 describe(seconds) -> str: "
        "用 timeago.humanize.time_ago 生成 '（3 分钟前）'; 不得修改其他模块。"
    ),
    "tests_content": '''from timeago.challenge import describe


def test_describe() -> None:
    assert describe(180) == "（3 分钟前）"
''',
}
