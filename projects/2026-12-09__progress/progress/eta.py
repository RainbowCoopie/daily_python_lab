# 进度估算: EMA 速率 + 分级 ETA + 进度条渲染。
from __future__ import annotations

DEFAULT_ALPHA = 0.3
DEFAULT_STALE_AFTER = 60.0
FULL_WIDTH = 20


class Estimator:
    """按 (已完成数量, 时间戳) 喂样本, 得到平滑速率与 ETA。"""

    def __init__(self, alpha: float = DEFAULT_ALPHA, stale_after: float = DEFAULT_STALE_AFTER) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha 必须在 (0, 1] 之间")
        if stale_after <= 0:
            raise ValueError("stale_after 必须为正")
        self.alpha = float(alpha)
        self.stale_after = float(stale_after)
        self._last_done: float | None = None
        self._last_now: float | None = None
        self._rate: float | None = None

    @property
    def rate(self) -> float | None:
        """每秒完成多少单位; 还没有足够样本时是 None。"""
        return self._rate

    def update(self, done: float, now: float) -> float | None:
        """喂一个样本, 返回更新后的速率。"""
        if self._last_done is None or self._last_now is None:
            self._last_done, self._last_now = float(done), float(now)
            return self._rate

        elapsed = now - self._last_now
        if elapsed <= 0:
            return self._rate                 # 时间没前进, 忽略这个样本

        if elapsed > self.stale_after:
            # 中间断了一段(睡眠/切后台), 之前的速率没有参考价值
            self._rate = None
        else:
            instant = (done - self._last_done) / elapsed
            if self._rate is None:
                self._rate = instant
            else:
                self._rate = self.alpha * instant + (1 - self.alpha) * self._rate

        self._last_done, self._last_now = float(done), float(now)
        return self._rate

    def eta(self, total: float, done: float) -> float | None:
        """还剩多少秒; 速率未知或已完成时返回 None。"""
        if self._rate is None or self._rate <= 0:
            return None
        remaining = total - done
        if remaining <= 0:
            return 0.0
        return remaining / self._rate


def format_eta(seconds: float | None) -> str:
    """按量级降低精度: 10 分钟内到秒, 1 小时内到分, 再往上到 5 分钟。"""
    if seconds is None:
        return "?"
    if seconds < 0:
        raise ValueError("剩余时间不能为负")

    total = int(round(seconds))
    if total < 600:
        minutes, secs = divmod(total, 60)
        return f"{minutes}m{secs:02d}s" if minutes else f"{secs}s"

    if total < 3600:
        return f"{int(round(total / 60))}m"

    rounded_minutes = int(round(total / 60 / 5)) * 5
    hours, minutes = divmod(rounded_minutes, 60)
    return f"{hours}h{minutes:02d}m" if minutes else f"{hours}h"


def render_bar(done: float, total: float, width: int = FULL_WIDTH, fill: str = "#", empty: str = "-") -> str:
    """纯 ASCII 进度条, 避免依赖终端宽度和 Unicode 支持。"""
    if width < 1:
        raise ValueError("width 必须为正")
    if total < 0:
        raise ValueError("total 不能为负")
    if total == 0:
        return "[" + empty * width + "]"

    fraction = min(1.0, max(0.0, done / total))
    filled = int(round(fraction * width))
    return "[" + fill * filled + empty * (width - filled) + "]"
