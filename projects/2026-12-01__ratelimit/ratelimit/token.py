# 令牌桶: 允许受控突发。
from __future__ import annotations


class TokenBucket:
    """容量决定能突发多少, 速率决定长期平均。"""

    def __init__(self, rate: float, capacity: float) -> None:
        if rate <= 0:
            raise ValueError("rate 必须为正")
        if capacity <= 0:
            raise ValueError("capacity 必须为正")
        self.rate = float(rate)
        self.capacity = float(capacity)
        self._tokens = float(capacity)
        self._last: float | None = None

    @property
    def tokens(self) -> float:
        return self._tokens

    def allow(self, n: float = 1, now: float = 0.0) -> bool:
        if n <= 0:
            raise ValueError("n 必须为正")
        if n > self.capacity:
            raise ValueError("单次取用不能超过桶容量")

        if self._last is None:
            self._last = now
        else:
            elapsed = now - self._last
            if elapsed < 0:
                raise ValueError("时间不能倒退")
            self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
            self._last = now

        if self._tokens >= n:
            self._tokens -= n
            return True
        return False
