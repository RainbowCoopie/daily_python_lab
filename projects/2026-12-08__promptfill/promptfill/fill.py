# 纯文本替换: 只认 {标识符}, 不求值。
from __future__ import annotations

import re
from typing import Any, Mapping

# 名字只允许标识符; 出现 . [ ! : 之类一律当语法错误
_PLACEHOLDER = re.compile(r"\{\{|\}\}|\{([^{}]*)\}")
_NAME = re.compile(r"^\w+$", re.UNICODE)


class PlaceholderError(ValueError):
    """模板语法非法, 或缺少变量。"""


def _scan(template: str) -> list[tuple[int, int, str | None]]:
    """返回 [(起点, 终点, 名字或 None)]; 转义对的名字为 None。"""
    found: list[tuple[int, int, str | None]] = []
    for match in _PLACEHOLDER.finditer(template):
        token = match.group(0)
        if token in ("{{", "}}"):
            found.append((match.start(), match.end(), None))
            continue
        name = match.group(1)
        if not _NAME.match(name) or name.isdigit():
            # 纯数字是 str.format 的位置参数语法, 一并拒绝, 免得两种语义混在一起
            raise PlaceholderError(
                "占位符只支持 {名字} 形式, 不支持属性/下标/格式说明: " + repr(token)
            )
        found.append((match.start(), match.end(), name))
    return found


def placeholders(template: str) -> list[str]:
    """按出现顺序列出变量名, 重复的只保留一次。"""
    seen: list[str] = []
    for _, _, name in _scan(template):
        if name is not None and name not in seen:
            seen.append(name)
    return seen


def validate(template: str, values: Mapping[str, Any]) -> list[str]:
    """返回缺失的变量名; 一次列全, 不是只报第一个。"""
    return [name for name in placeholders(template) if name not in values]


def render(template: str, values: Mapping[str, Any], *, strict: bool = True) -> str:
    """填充模板。strict=True 时缺变量直接报错; 否则原样保留占位符。"""
    missing = validate(template, values)
    if strict and missing:
        raise PlaceholderError("缺少变量: " + ", ".join(missing))

    pieces: list[str] = []
    cursor = 0
    for start, end, name in _scan(template):
        pieces.append(template[cursor:start])
        if name is None:
            token = template[start:end]
            pieces.append("{" if token == "{{" else "}")
        elif name in values:
            pieces.append(str(values[name]))
        else:
            pieces.append(template[start:end])      # 宽松模式: 原样保留
        cursor = end
    pieces.append(template[cursor:])
    return "".join(pieces)
