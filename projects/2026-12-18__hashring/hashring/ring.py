# 一致性哈希环。
from __future__ import annotations

import bisect
import hashlib


def hash_point(text: str) -> int:
    """稳定哈希: 取 sha256 前 8 字节转成整数。"""
    digest = hashlib.sha256(str(text).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


class Ring:
    """带虚拟节点的一致性哈希环。"""

    def __init__(self, nodes: tuple[str, ...] | list[str] = (), replicas: int = 100) -> None:
        if replicas < 1:
            raise ValueError("replicas 至少为 1")
        self.replicas = int(replicas)
        self._ring: dict[int, str] = {}
        self._points: list[int] = []
        for node in nodes:
            self.add(node)

    def _keys_for(self, node: str) -> list[int]:
        return [hash_point(f"{node}#{index}") for index in range(self.replicas)]

    def add(self, node: str) -> None:
        for point in self._keys_for(node):
            self._ring[point] = node
        self._points = sorted(self._ring)

    def remove(self, node: str) -> None:
        for point in self._keys_for(node):
            self._ring.pop(point, None)
        self._points = sorted(self._ring)

    def get(self, key: str) -> str | None:
        if not self._points:
            return None
        point = hash_point(key)
        index = bisect.bisect_left(self._points, point)
        if index == len(self._points):
            index = 0
        return self._ring[self._points[index]]

    def nodes(self) -> list[str]:
        return sorted(set(self._ring.values()))

    def distribution(self, keys: list[str]) -> dict[str, int]:
        """统计一批 key 落到各节点的数量; 没有键时返回空字典。"""
        tally: dict[str, int] = {}
        for key in keys:
            owner = self.get(key)
            if owner is not None:
                tally[owner] = tally.get(owner, 0) + 1
        return tally

    def __len__(self) -> int:
        return len(self._points)
