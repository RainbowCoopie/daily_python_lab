# 词级比对: 中文按字, 英文按词。
from __future__ import annotations

import difflib
from dataclasses import dataclass

_CJK_RANGES = ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF))


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return any(low <= code <= high for low, high in _CJK_RANGES)


def split_words(text: str) -> list[str]:
    """切成词: 汉字逐字, ASCII 字母数字成词, 其余字符各自成 token。"""
    tokens: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            tokens.append("".join(buffer))
            buffer.clear()

    for ch in str(text):
        if _is_cjk(ch):
            flush()
            tokens.append(ch)
        elif ch.isascii() and ch.isalnum():
            buffer.append(ch)
        else:
            flush()
            tokens.append(ch)
    flush()
    return tokens


@dataclass(frozen=True)
class Segment:
    kind: str   # equal / delete / insert
    text: str


def diff_words(old: str, new: str) -> list[Segment]:
    left, right = split_words(old), split_words(new)
    matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
    segments: list[Segment] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            segments.append(Segment("equal", "".join(left[i1:i2])))
        elif tag == "delete":
            segments.append(Segment("delete", "".join(left[i1:i2])))
        elif tag == "insert":
            segments.append(Segment("insert", "".join(right[j1:j2])))
        else:
            if i1 != i2:
                segments.append(Segment("delete", "".join(left[i1:i2])))
            if j1 != j2:
                segments.append(Segment("insert", "".join(right[j1:j2])))
    return segments


def render_inline(old: str, new: str) -> str:
    """内联渲染: 未变的原样输出, 删除用 [- -] 包, 新增用 {+ +} 包。"""
    parts: list[str] = []
    for segment in diff_words(old, new):
        if segment.kind == "equal":
            parts.append(segment.text)
        elif segment.kind == "delete":
            parts.append("[-" + segment.text + "-]")
        else:
            parts.append("{+" + segment.text + "+}")
    return "".join(parts)


def similarity(old: str, new: str) -> float:
    matcher = difflib.SequenceMatcher(None, str(old), str(new), autojunk=False)
    return matcher.ratio()
