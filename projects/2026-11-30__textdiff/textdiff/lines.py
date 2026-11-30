# 行级比对与统一格式输出。
from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class LineOp:
    kind: str                 # equal / delete / insert
    old_no: int | None
    new_no: int | None
    text: str


def diff_lines(old: Sequence[str], new: Sequence[str]) -> list[LineOp]:
    matcher = difflib.SequenceMatcher(None, list(old), list(new), autojunk=False)
    ops: list[LineOp] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                ops.append(LineOp("equal", i1 + offset + 1, j1 + offset + 1, old[i1 + offset]))
        elif tag == "delete":
            for offset in range(i2 - i1):
                ops.append(LineOp("delete", i1 + offset + 1, None, old[i1 + offset]))
        elif tag == "insert":
            for offset in range(j2 - j1):
                ops.append(LineOp("insert", None, j1 + offset + 1, new[j1 + offset]))
        else:
            for offset in range(i2 - i1):
                ops.append(LineOp("delete", i1 + offset + 1, None, old[i1 + offset]))
            for offset in range(j2 - j1):
                ops.append(LineOp("insert", None, j1 + offset + 1, new[j1 + offset]))
    return ops


def _hunks(ops: list[LineOp], context: int) -> list[list[int]]:
    """把改动位置分组: 相邻改动的间距不超过 2*context 就并成一个块。"""
    changed = [index for index, op in enumerate(ops) if op.kind != "equal"]
    groups: list[list[int]] = []
    for index in changed:
        if groups and index - groups[-1][-1] <= 2 * context:
            groups[-1].append(index)
        else:
            groups.append([index])
    return groups


def format_unified(
    old: Sequence[str],
    new: Sequence[str],
    *,
    name_a: str = "a",
    name_b: str = "b",
    context: int = 3,
) -> str:
    """输出统一 diff; 没有差异时返回空字符串。"""
    if context < 0:
        raise ValueError("context 不能为负")
    ops = diff_lines(old, new)
    groups = _hunks(ops, context)
    if not groups:
        return ""

    lines = [f"--- {name_a}", f"+++ {name_b}"]
    for group in groups:
        start = max(0, group[0] - context)
        end = min(len(ops), group[-1] + context + 1)
        chunk = ops[start:end]

        old_numbers = [op.old_no for op in chunk if op.old_no is not None]
        new_numbers = [op.new_no for op in chunk if op.new_no is not None]
        old_start = old_numbers[0] if old_numbers else _previous_old(ops, start)
        new_start = new_numbers[0] if new_numbers else _previous_new(ops, start)
        lines.append(f"@@ -{old_start},{len(old_numbers)} +{new_start},{len(new_numbers)} @@")
        for op in chunk:
            prefix = {"equal": " ", "delete": "-", "insert": "+"}[op.kind]
            lines.append(prefix + op.text)
    return "\n".join(lines)


def _previous_old(ops: list[LineOp], start: int) -> int:
    for index in range(start - 1, -1, -1):
        if ops[index].old_no is not None:
            return ops[index].old_no
    return 0


def _previous_new(ops: list[LineOp], start: int) -> int:
    for index in range(start - 1, -1, -1):
        if ops[index].new_no is not None:
            return ops[index].new_no
    return 0
