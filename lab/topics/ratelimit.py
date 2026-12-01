'''限流器三种: 固定窗口、滑动窗口、令牌桶。时钟全部由调用方传入, 结果可复现。

灵感来源:
- Redis 那篇限流算法对比的结论: 没有单一最佳算法 —— 滑动窗口在精度与开销间平衡最好,
  令牌桶用于"允许受控突发", 漏桶用于"严格不许突发"
  (https://redis.io/tutorials/howtos/ratelimiting/)
- Redisson 的对比表点出固定窗口的经典缺陷: 窗口边界处最多可以放过 **2 倍** 配额。
  这是所有限流实现里最容易漏测的一处
  (https://redisson.pro/glossary/rate-limiting-algorithms.html)
- 令牌桶与漏桶的差别在"允不允许突发": 令牌桶积攒令牌, 漏桶把请求整流成恒定速率
  (https://patents.google.com/patent/US7760641#3)

为什么值得单独做一层: 限流出错的方式很隐蔽 —— 它不会报错, 只会在流量高峰时
要么放进来 2 倍的请求(固定窗口), 要么把正常用户误杀(滑窗实现写错)。
把三种算法放在一起、用同一组时间线跑一遍, 才能看清"同样的配额, 三种算法行为完全不同"。
本模块把时钟作为参数传入, 所以这些差异都能写成确定性的测试。
'''

SLUG = "ratelimit"
TITLE = "限流器（固定窗口 / 滑动窗口 / 令牌桶）"
TAGS = ["限流", "边界尖峰", "令牌桶", "可注入时钟"]
PKG = "ratelimit"
SUMMARY = "三种限流算法放在一起对比: 固定窗口的边界尖峰、滑动窗口的精确、令牌桶的受控突发。"
STACK_NOTES = [
    "时间全部由调用方传入, 不读系统时钟 —— 同样时间线永远得到同样结果",
    "把固定窗口「边界处放过 2 倍」的缺陷写成测试, 而不是当它不存在",
    "令牌桶支持一次取多个令牌, 也支持长期速率收敛",
]
NOTES = """
三种算法放在一起, 差的不是实现细节, 而是**语义**:

| 算法 | 允许突发 | 边界尖峰 | 状态开销 |
|---|---|---|---|
| 固定窗口 | 会 | 有, 最多 2× | 一个计数 |
| 滑动窗口(日志) | 不会 | 没有 | 每次放行一条记录 |
| 令牌桶 | 受容量限制 | 没有(持续回补) | 令牌数 + 上次时间 |

固定窗口的 2× 尖峰不是 bug, 是这个算法的性质: 窗口按整点切, 59 秒时放满配额、
60 秒一到计数清零, 又能在 1 秒内放满第二份。知道了就能选: 要粗粒度配额用它最省,
要严格就用滑动窗口。

令牌桶的"突发"是优点也是坑: 容量设成 100、速率为 1/秒, 那么空闲一分钟后会立刻
放出 100 个请求 —— 下游如果扛不住这种脉冲, 就该用漏桶或把容量调小。
"""

FILES = {
    "ratelimit/__init__.py": '''from .windows import FixedWindow, SlidingWindow
from .token import TokenBucket

__all__ = ["FixedWindow", "SlidingWindow", "TokenBucket"]
''',
    "ratelimit/windows.py": '''# 固定窗口与滑动窗口。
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
''',
    "ratelimit/token.py": '''# 令牌桶: 允许受控突发。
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
''',
    "tests/test_windows.py": '''import pytest

from ratelimit import FixedWindow, SlidingWindow


def test_fixed_window_allows_up_to_limit() -> None:
    limiter = FixedWindow(limit=3, window=10)
    assert [limiter.allow(now=0) for _ in range(4)] == [True, True, True, False]


def test_fixed_window_resets_on_new_window() -> None:
    limiter = FixedWindow(limit=2, window=10)
    assert limiter.allow(now=9) is True
    assert limiter.allow(now=9) is True
    assert limiter.allow(now=9) is False
    assert limiter.allow(now=10) is True


def test_fixed_window_boundary_spike_is_two_times_limit() -> None:
    """固定窗口的性质: 59 秒放满, 60 秒清零再放满 —— 1 秒内过了 2 倍配额。"""
    limiter = FixedWindow(limit=10, window=60)
    passed = 0
    for _ in range(10):
        passed += limiter.allow(now=59)
    for _ in range(10):
        passed += limiter.allow(now=60)
    assert passed == 20
    assert limiter.allow(now=60) is False


def test_sliding_window_has_no_boundary_spike() -> None:
    """同样的时间线, 滑动窗口拒绝第二份 —— 因为它看的是"最近 60 秒"。"""
    limiter = SlidingWindow(limit=10, window=60)
    for _ in range(10):
        assert limiter.allow(now=59) is True
    assert limiter.allow(now=60) is False


def test_sliding_window_frees_slots_after_window_passes() -> None:
    limiter = SlidingWindow(limit=2, window=10)
    assert limiter.allow(now=0) is True
    assert limiter.allow(now=0) is True
    assert limiter.allow(now=5) is False
    assert limiter.allow(now=10) is True     # t=0 那条已经滑出窗口


def test_sliding_window_retry_after() -> None:
    limiter = SlidingWindow(limit=1, window=10)
    assert limiter.retry_after(now=0) == 0.0
    assert limiter.allow(now=0) is True
    assert limiter.retry_after(now=3) == pytest.approx(7.0)
    assert limiter.retry_after(now=10) == 0.0


def test_validation() -> None:
    with pytest.raises(ValueError):
        FixedWindow(limit=0, window=1)
    with pytest.raises(ValueError):
        FixedWindow(limit=1, window=0)
    with pytest.raises(ValueError):
        SlidingWindow(limit=0, window=1)
    with pytest.raises(ValueError):
        SlidingWindow(limit=1, window=-1)


def test_independent_instances() -> None:
    first, second = FixedWindow(limit=1, window=10), FixedWindow(limit=1, window=10)
    assert first.allow(now=0) is True
    assert second.allow(now=0) is True
    assert first.allow(now=0) is False
''',
    "tests/test_token.py": '''import pytest

from ratelimit import TokenBucket


def test_burst_up_to_capacity() -> None:
    bucket = TokenBucket(rate=1, capacity=3)
    assert [bucket.allow(now=0) for _ in range(4)] == [True, True, True, False]


def test_refill_over_time() -> None:
    bucket = TokenBucket(rate=2, capacity=2)
    bucket.allow(now=0)
    bucket.allow(now=0)
    assert bucket.allow(now=0) is False
    assert bucket.allow(now=1) is True      # 1 秒补 2 个


def test_refill_capped_at_capacity() -> None:
    bucket = TokenBucket(rate=1, capacity=2)
    bucket.allow(now=0)
    bucket.allow(now=0)
    bucket.allow(now=100)                   # 长时间空闲后仍有补充
    assert bucket.tokens <= 2


def test_take_multiple_tokens() -> None:
    bucket = TokenBucket(rate=1, capacity=10)
    assert bucket.allow(n=5, now=0) is True
    assert bucket.allow(n=6, now=0) is False
    assert bucket.allow(n=5, now=0) is True


def test_partial_refill_is_kept() -> None:
    bucket = TokenBucket(rate=1, capacity=2)
    bucket.allow(now=0)
    bucket.allow(now=0)
    assert bucket.allow(now=0.5) is False
    assert bucket.allow(now=1.0) is True    # 累计 1 个令牌


def test_validation() -> None:
    with pytest.raises(ValueError):
        TokenBucket(rate=0, capacity=1)
    with pytest.raises(ValueError):
        TokenBucket(rate=1, capacity=0)
    bucket = TokenBucket(rate=1, capacity=2)
    with pytest.raises(ValueError):
        bucket.allow(n=3)
    with pytest.raises(ValueError):
        bucket.allow(n=0)


def test_time_must_not_go_backwards() -> None:
    bucket = TokenBucket(rate=1, capacity=2)
    bucket.allow(now=5)
    with pytest.raises(ValueError):
        bucket.allow(now=1)


def test_long_idle_releases_full_capacity_burst() -> None:
    """空闲一小时之后会一次放出整个容量 —— 下游扛不住脉冲就别这么配。"""
    bucket = TokenBucket(rate=1, capacity=5)
    for _ in range(5):
        bucket.allow(now=0)
    passed = sum(bucket.allow(now=3600) for _ in range(6))
    assert passed == 5
''',
}

CHALLENGE = {
    "target": "ratelimit/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 ratelimit/challenge.py 中实现 simulate(limiter, times: list[float]) -> list[bool]: "
        "按顺序把每个时间点喂给 limiter.allow(now=t), 返回每次是否放行。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from ratelimit import FixedWindow
from ratelimit.challenge import simulate


def test_simulate() -> None:
    limiter = FixedWindow(limit=2, window=10)
    assert simulate(limiter, [0, 0, 0, 10]) == [True, True, False, True]
''',
}
