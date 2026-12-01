# 固定窗口与滑动窗口。
from __future__ import annotations

from collections import deque


class FixedWindow:
    """按整点切窗口: 省内存, 但窗口边界处最多放过 2 倍配额。"""

    def __init__(self, limit: int, window: float) -> None:
        if limit <= 0:
            raise ValueError("limit 必须为正")
        if window <= 0:
            raise ValueError("window 必须为正")
        self.limit = limit
        self.window = float(window)
        self._index: int | None = None
        self._count = 0

    def allow(self, now: float = 0.0) -> bool:
        index = int(now // self.window)
        if index != self._index:
            self._index = index
            self._count = 0
        if self._count < self.limit:
            self._count += 1
            return True
        return False


class SlidingWindow:
    """滑动窗口日志: 精确, 代价是每次放行都要留一条时间戳。"""

    def __init__(self, limit: int, window: float) -> None:
        if limit <= 0:
            raise ValueError("limit 必须为正")
        if window <= 0:
            raise ValueError("window 必须为正")
        self.limit = limit
        self.window = float(window)
        self._hits: deque[float] = deque()

    def allow(self, now: float = 0.0) -> bool:
        while self._hits and now - self._hits[0] >= self.window:
            self._hits.popleft()
        if len(self._hits) < self.limit:
            self._hits.append(now)
            return True
        return False

    def retry_after(self, now: float = 0.0) -> float:
        """还要等多久才会有名额; 现在就有名额时返回 0。"""
        while self._hits and now - self._hits[0] >= self.window:
            self._hits.popleft()
        if len(self._hits) < self.limit:
            return 0.0
        return self._hits[0] + self.window - now
