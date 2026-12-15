# logfmt 读写。
from __future__ import annotations

from typing import Any

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


class SyntaxError_(ValueError):
    """logfmt 行畸形(未闭合引号或闭合后紧跟非空白)。"""


def _needs_quote(text: str) -> bool:
    if text == "":
        return False
    for char in text:
        if char in " =\"" or ord(char) < 0x20 or ord(char) == 0x7F:
            return True
    return False


def quote(text: str) -> str:
    """按需加引号并转义。注意: 先判断原文要不要引号, 再决定转义 —— 顺序反了会漏。"""
    if not _needs_quote(text):
        return text
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
    )
    return '"' + escaped + '"'


def format_line(fields: dict[str, Any]) -> str:
    parts: list[str] = []
    for key, value in fields.items():
        name = str(key)
        if name == "" or any(ch in " =\"" or ord(ch) < 0x20 for ch in name):
            raise ValueError("键不合法: " + repr(key))
        if value is True and not isinstance(value, str):
            parts.append(name + "=true")
            continue
        text = "" if value is None else str(value)
        quoted = quote(text)
        parts.append(name + "=" + quoted if quoted != "" or text == "" else name)
    return " ".join(parts)


def _unescape(text: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            nxt = text[index + 1]
            if nxt in _ESCAPES:
                out.append(_ESCAPES[nxt])
                index += 2
                continue
        out.append(char)
        index += 1
    return "".join(out)


def parse_line(line: str) -> dict[str, str]:
    """解析一行; 裸值不解转义, 引号值才解。"""
    text = str(line)
    result: dict[str, str] = {}
    index = 0
    length = len(text)

    while index < length:
        while index < length and text[index] <= " ":
            index += 1
        if index >= length:
            break

        key_start = index
        while index < length and text[index] != "=" and text[index] > " " and text[index] != '"':
            index += 1
        key = text[key_start:index]
        if not key:
            index += 1
            continue

        if index >= length or text[index] != "=":
            result[key] = "true"
            continue

        index += 1
        if index < length and text[index] == '"':
            index += 1
            chars: list[str] = []
            closed = False
            while index < length:
                char = text[index]
                if char == "\\" and index + 1 < length:
                    chars.append(char)
                    chars.append(text[index + 1])
                    index += 2
                    continue
                if char == '"':
                    closed = True
                    index += 1
                    break
                chars.append(char)
                index += 1
            if not closed:
                raise SyntaxError_("引号没有闭合: " + repr(line))
            if index < length and text[index] > " ":
                raise SyntaxError_("闭合引号后面跟了非空白字符: " + repr(line))
            result[key] = _unescape("".join(chars))
            continue

        value_start = index
        while index < length and text[index] > " " and text[index] != '"':
            index += 1
        result[key] = text[value_start:index]

    return result
