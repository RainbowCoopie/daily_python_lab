# nginx smooth weighted round-robin.
from __future__ import annotations

from typing import Mapping, Sequence


class SmoothWRR:
    """确定性平滑加权轮询; 不给随机数, 序列可复现。"""

    def __init__(self, weights: Mapping[str, int] | Sequence[tuple[str, int]]) -> None:
        items = list(weights.items()) if isinstance(weights, Mapping) else list(weights)
        if not items:
            raise ValueError("至少需要一个节点")
        state: list[list] = []
        for entry in items:
            name, weight = entry
            if isinstance(weight, bool) or not isinstance(weight, int):
                raise TypeError("权重必须是整数: " + repr(weight))
            if weight < 0:
                raise ValueError("权重不能为负: " + repr(name))
            state.append([name, weight, 0])
        if sum(row[1] for row in state) <= 0:
            raise ValueError("权重之和必须为正")
        self._state = state
        self._total = sum(row[1] for row in state)

    @property
    def total_weight(self) -> int:
        return self._total

    def nodes(self) -> list[str]:
        return [row[0] for row in self._state]

    def weights(self) -> dict[str, int]:
        return {row[0]: row[1] for row in self._state}

    def pick(self) -> str:
        """选下一个节点。"""
        best = None
        for row in self._state:
            if row[1] <= 0:
                continue
            row[2] += row[1]
            if best is None or row[2] > best[2]:
                best = row
        if best is None:
            raise ValueError("没有可用的节点(权重全为 0)")
        best[2] -= self._total
        return best[0]

    def pick_many(self, count: int) -> list[str]:
        if count < 0:
            raise ValueError("count 不能为负")
        return [self.pick() for _ in range(count)]
