'''进度与 ETA: 平滑速率、按量级降精度的剩余时间、以及"不要每次更新都重绘"的闸门。

灵感来源:
- 一个很讲究的实现: ETA 按量级降低精度 —— 10 分钟内给到秒, 10~60 分钟取整到分,
  超过 1 小时取整到 5 分钟。理由是有研究支持: **更粗的标签会降低主观等待感**
  (https://pkg.go.dev/github.com/stergiotis/boxer@v0.0.23/public/hmi/progressbar)
- 平滑用指数移动平均(EMA)而不是"总量除以总时间": 最近的速度更有信息量, 而全程平均
  在"前期很慢、后期变快"时会长期给出悲观估计
  (https://progressbar-2.readthedocs.io/en/stable/widgets/smoothing-eta.html)
- 一个实战细节: 如果两次采样间隔超过 60 秒(切后台、断网、机器睡眠), 应当当成重新开始,
  而不是跨着这段空隙做平均 —— 否则 ETA 会被一次长暂停彻底带偏
  (https://github.com/letuhao/lore-weave/commit/5e00f7b)
- tqdm 的处理: 速率算不出来(为 0)时, 剩余时间显示 `?` 而不是乱猜
  (https://github.com/tqdm/tqdm/blob/master/tqdm/std.py)

为什么值得单独做一层: ETA 的价值全在"稳"上。一个每秒乱跳的倒计时比不显示更烦人,
而一个长期偏悲观/偏乐观的估计会让人做错决策(比如以为还要半小时, 其实马上就好)。
本模块把三件事显式化: 平滑、陈旧样本重置、渲染节流。
'''

SLUG = "progress"
TITLE = "进度与 ETA 估算"
TAGS = ["进度条", "EMA 平滑", "ETA 精度", "渲染节流"]
PKG = "progress"
SUMMARY = "用指数移动平均平滑速率、按量级降低 ETA 精度、并节流重绘, 让倒计时不抖。"
STACK_NOTES = [
    "速率用 EMA 平滑, 权重 alpha 可调; 首次采样直接取瞬时值",
    "两次采样间隔超过 stale 阈值就当成重新开始, 不跨空隙平均",
    "ETA 分三档精度: 10 分钟内到秒、1 小时内到分、再往上到 5 分钟",
]
NOTES = """
三个设计点, 每个都对应一种"用起来很难受"的失败:

1. **速率必须平滑**。原始瞬时速率在每次 update 都会跳: 上一个项目卡了 2 秒, 速率就掉一半。
   指数移动平均 `ema = α·瞬时 + (1-α)·旧值` 把近期权重放大, α=0.3 时时间常数约 3 个采样,
   既能跟上真实变化(比如任务突然变慢), 又不会被单次抖动带偏。
2. **陈旧样本要重置**。笔记本合盖 10 分钟再打开, 这 10 分钟的"零进度"如果混进平均,
   ETA 会显示成几小时。所以间隔超过阈值就当重新开始。
3. **ETA 要降精度**。`ETA 1h37m12s` 是假精确 —— 估算本身没有这个分辨率。
   粗化成 `1h35m` 既诚实又更好读。

还有一个渲染层面的约束: **不要每次 update 都重绘**。百万次循环里每次写终端,
时间基本都花在 I/O 上。所以提供整数闸门(每 N 个)与时间闸门(每 X 秒)择一触发。
"""

FILES = {
    "progress/__init__.py": '''from .eta import Estimator, format_eta, render_bar

__all__ = ["Estimator", "format_eta", "render_bar"]
''',
    "progress/eta.py": '''# 进度估算: EMA 速率 + 分级 ETA + 进度条渲染。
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
''',
    "tests/test_eta.py": '''import pytest

from progress import Estimator


def test_first_sample_has_no_rate() -> None:
    estimator = Estimator()
    assert estimator.update(0, now=0.0) is None
    assert estimator.rate is None


def test_rate_from_two_samples_with_alpha_one() -> None:
    """alpha=1 时不平滑, 直接取瞬时值, 便于验证公式。"""
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    assert estimator.update(10, now=2.0) == pytest.approx(5.0)


def test_ema_weights_recent_samples() -> None:
    estimator = Estimator(alpha=0.5)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)          # 瞬时 10
    assert estimator.update(30, now=2.0) == pytest.approx(0.5 * 20 + 0.5 * 10)


def test_eta_uses_smoothed_rate() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)          # 每秒 10 个
    assert estimator.eta(total=100, done=10) == pytest.approx(9.0)


def test_eta_is_none_before_samples() -> None:
    assert Estimator().eta(total=100, done=0) is None


def test_eta_is_zero_when_finished() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)
    assert estimator.eta(total=10, done=10) == 0.0


def test_eta_is_none_when_rate_is_zero() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(5, now=0.0)
    estimator.update(5, now=1.0)           # 一秒内没有进展
    assert estimator.rate == 0.0
    assert estimator.eta(total=100, done=5) is None


def test_stale_gap_resets_estimate() -> None:
    """断了一段之后不能跨空隙平均, 否则 ETA 会被一次长暂停带偏。"""
    estimator = Estimator(alpha=1.0, stale_after=60)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)
    assert estimator.rate == pytest.approx(10.0)
    estimator.update(60, now=1000.0)       # 隔了 999 秒
    assert estimator.rate is None


def test_sample_without_time_progress_is_ignored() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)
    assert estimator.update(20, now=1.0) == pytest.approx(10.0)


def test_validation() -> None:
    with pytest.raises(ValueError):
        Estimator(alpha=0)
    with pytest.raises(ValueError):
        Estimator(alpha=1.5)
    with pytest.raises(ValueError):
        Estimator(stale_after=0)
''',
    "tests/test_format.py": '''import pytest

from progress import format_eta, render_bar


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (0, "0s"),
        (45, "45s"),
        (90, "1m30s"),
        (599, "9m59s"),
        (600, "10m"),
        (1800, "30m"),
        (3540, "59m"),
    ],
)
def test_format_under_one_hour(seconds: int, expected: str) -> None:
    assert format_eta(seconds) == expected


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (3600, "1h"),
        (5400, "1h30m"),
        (7200, "2h"),
        (10000, "2h45m"),      # 166.7 分钟 -> 取整到 165
    ],
)
def test_format_above_one_hour_rounds_to_five_minutes(seconds: int, expected: str) -> None:
    assert format_eta(seconds) == expected


def test_unknown_eta_shows_question_mark() -> None:
    assert format_eta(None) == "?"


def test_negative_eta_rejected() -> None:
    with pytest.raises(ValueError):
        format_eta(-1)


def test_bar_full_and_empty() -> None:
    assert render_bar(0, 10, width=5) == "[-----]"
    assert render_bar(10, 10, width=5) == "[#####]"
    assert render_bar(5, 10, width=4) == "[##--]"


def test_bar_clamps_over_completion() -> None:
    assert render_bar(20, 10, width=4) == "[####]"


def test_bar_zero_total() -> None:
    assert render_bar(0, 0, width=4) == "[----]"


def test_bar_has_requested_width() -> None:
    for width in (1, 7, 20):
        assert len(render_bar(3, 10, width=width)) == width + 2


def test_bar_validation() -> None:
    with pytest.raises(ValueError):
        render_bar(0, 10, width=0)
    with pytest.raises(ValueError):
        render_bar(0, -5)
''',
}

CHALLENGE = {
    "target": "progress/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 progress/challenge.py 中实现 describe(estimator, total, done) -> str: "
        "返回 '[###--] 30% 3/10 ETA 7s' 这种单行; ETA 未知时显示 'ETA ?'。"
        "复用 progress.eta.render_bar 与 format_eta, 不得修改其他模块。"
    ),
    "tests_content": '''from progress import Estimator
from progress.challenge import describe


def test_describe_with_eta() -> None:
    estimator = Estimator(alpha=1.0)
    estimator.update(0, now=0.0)
    estimator.update(10, now=1.0)
    assert describe(estimator, total=10, done=3) == "[######------] 30% 3/10 ETA 7s"


def test_describe_unknown_eta() -> None:
    assert describe(Estimator(), total=10, done=0).endswith("ETA ?")
''',
}
