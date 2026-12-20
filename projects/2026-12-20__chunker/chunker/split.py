# 分块: 按句子切, 超长硬切, 可选按句子回退重叠。
from __future__ import annotations

SENTENCE_END = "。！？；.!?\n"


def split_units(text: str, max_len: int) -> list[str]:
    """切成句子级单元; 任何超过 max_len 的单元会被硬切成若干段。"""
    if max_len < 1:
        raise ValueError("max_len 必须为正")
    units: list[str] = []
    buffer = ""
    for char in text:
        buffer += char
        if char in SENTENCE_END:
            units.append(buffer)
            buffer = ""
    if buffer.strip():
        units.append(buffer)

    result: list[str] = []
    for unit in units:
        while len(unit) > max_len:
            result.append(unit[:max_len])
            unit = unit[max_len:]
        if unit:
            result.append(unit)
    return result


def split_chunks(text: str, max_len: int, overlap: int = 0) -> list[str]:
    """把文本切成不超过 max_len 的块; overlap 按整句回退。"""
    if max_len < 1:
        raise ValueError("max_len 必须为正")
    if overlap < 0:
        raise ValueError("overlap 不能为负")
    if overlap >= max_len:
        raise ValueError("overlap 必须小于 max_len, 否则步长为 0 会死循环")

    body = str(text).strip()
    if not body:
        return []
    units = split_units(body, max_len)

    chunks: list[str] = []
    start = 0
    total_units = len(units)
    while start < total_units:
        current: list[str] = []
        size = 0
        index = start
        while index < total_units and size + len(units[index]) <= max_len:
            current.append(units[index])
            size += len(units[index])
            index += 1
        if not current:
            current = [units[index]]
            index += 1
        chunks.append("".join(current))

        if index >= total_units:
            break

        next_start = index
        if overlap > 0:
            back = 0
            taken = 0
            cursor = index - 1
            while cursor >= start and taken + len(units[cursor]) <= overlap:
                taken += len(units[cursor])
                back += 1
                cursor -= 1
            # 不能把起点退回到本次的起点甚至更前, 否则会无限循环
            if back and index - back > start:
                next_start = index - back
        start = next_start

    return chunks
