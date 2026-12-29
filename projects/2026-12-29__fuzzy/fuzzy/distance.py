# 编辑距离与模糊匹配。
from __future__ import annotations

from typing import Sequence


def levenshtein(a: str, b: str, *, max_distance: int | None = None) -> int:
    """编辑距离; 传 max_distance 时超限就提前返回 max_distance + 1 作为哨兵。"""
    first, second = str(a), str(b)
    if first == second:
        return 0
    if len(first) < len(second):
        first, second = second, first
    if max_distance is not None and abs(len(first) - len(second)) > max_distance:
        return max_distance + 1

    previous = list(range(len(second) + 1))
    for i, left in enumerate(first, 1):
        current = [i] + [0] * len(second)
        for j, right in enumerate(second, 1):
            cost = 0 if left == right else 1
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
        if max_distance is not None and min(current) > max_distance:
            return max_distance + 1
        previous = current
    return previous[len(second)]


def damerau_levenshtein(a: str, b: str) -> int:
    """受限 Damerau-Levenshtein(OSA): 相邻换位算一次编辑。"""
    first, second = str(a), str(b)
    rows, cols = len(first), len(second)
    table = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows + 1):
        table[i][0] = i
    for j in range(cols + 1):
        table[0][j] = j

    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            cost = 0 if first[i - 1] == second[j - 1] else 1
            table[i][j] = min(
                table[i - 1][j] + 1,
                table[i][j - 1] + 1,
                table[i - 1][j - 1] + cost,
            )
            if i > 1 and j > 1 and first[i - 1] == second[j - 2] and first[i - 2] == second[j - 1]:
                table[i][j] = min(table[i][j], table[i - 2][j - 2] + cost)
    return table[rows][cols]


def similarity(a: str, b: str) -> float:
    """1 - 距离 / 较长长度; 两个空串算 1。"""
    first, second = str(a), str(b)
    longest = max(len(first), len(second))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(first, second) / longest


def closest(word: str, candidates: Sequence[str], *, cutoff: float = 0.6, limit: int = 3) -> list[str]:
    """按相似度降序取前 limit 个; 同分保持候选原顺序。"""
    scored = [(similarity(word, candidate), index, candidate) for index, candidate in enumerate(candidates)]
    kept = [item for item in scored if item[0] >= cutoff]
    kept.sort(key=lambda item: (-item[0], item[1]))
    return [candidate for _, _, candidate in kept[: max(limit, 0)]]
