# 布隆过滤器: 自动定尺寸 + 双哈希。
from __future__ import annotations

import hashlib
import math

LN2 = math.log(2.0)


class BloomFilter:
    """固定大小的布隆过滤器; 绝不假阴性, 可能假阳性。"""

    def __init__(self, capacity: int, error_rate: float = 0.01) -> None:
        if capacity < 1:
            raise ValueError("capacity 至少为 1")
        if not (0.0 < error_rate < 1.0):
            raise ValueError("error_rate 必须在 (0, 1) 之间")
        self.capacity = int(capacity)
        self.error_rate = float(error_rate)
        self.bit_count = math.ceil(-self.capacity * math.log(self.error_rate) / (LN2 * LN2))
        self.hash_count = max(1, round(self.bit_count / self.capacity * LN2))
        self._bits = bytearray((self.bit_count + 7) // 8)
        self._added = 0

    @property
    def count(self) -> int:
        """近似计数: add() 时过滤器判定为「已存在」的不重复计入。

        注意这个判定本身可能是假阳性, 所以 count 会略偏小(演示里插 1000 条显示 999)。
        """
        return self._added

    def _positions(self, item: object):
        data = item.encode("utf-8") if isinstance(item, str) else bytes(item)
        digest = hashlib.sha256(data).digest()
        first = int.from_bytes(digest[:16], "big")
        second = int.from_bytes(digest[16:], "big") | 1
        for index in range(self.hash_count):
            yield (first + index * second) % self.bit_count

    def _get(self, position: int) -> bool:
        return bool(self._bits[position >> 3] & (1 << (position & 7)))

    def _set(self, position: int) -> None:
        self._bits[position >> 3] |= 1 << (position & 7)

    def add(self, item: object) -> None:
        fresh = not self.__contains__(item)
        for position in self._positions(item):
            self._set(position)
        if fresh:
            self._added += 1

    def __contains__(self, item: object) -> bool:
        return all(self._get(position) for position in self._positions(item))

    def estimated_false_positive_rate(self) -> float:
        if self._added == 0:
            return 0.0
        exponent = -self.hash_count * self._added / self.bit_count
        return (1.0 - math.exp(exponent)) ** self.hash_count

    def __len__(self) -> int:
        return self._added
