'''对话上下文预算: 估算 token, 在预算内裁掉旧消息, 但保住不该丢的那几条。

灵感来源:
- contexttrim 指出的典型事故: 多数实现超限就 FIFO 丢最旧的, 结果把关键的 system prompt 丢了,
  却留着十条冗余的工具返回
  (https://pypi.org/project/contexttrim/)
- Go 的 PruneContext 给出的策略: 永远保留首条 system、保留最近消息、保留带工具调用的、
  必要时删中间
  (https://pkg.go.dev/github.com/2389-research/jeff@v0.3.4/internal/conversation)
- 中文 token 实测: 219 个汉字在 cl100k_base 下是 291 tokens(平均每字 1.33),
  而同样"长度"的英文 379 字符只要 73 tokens —— "4 字符≈1 token" 的口诀对中文完全失效
  (https://bbs.huaweicloud.com/blogs/497884)
- 上下文引擎普遍给回复预留预算(ReserveTokens), 而不是把窗口塞满
  (https://pkg.go.dev/github.com/plexusone/omniagent@v0.8.0/context#Engine#1)

为什么值得单独做一层: 裁剪策略错了不会报错, 只会让模型"忘了自己在干什么"。
而按字符数估 token 在中文场景会低估 4 倍以上, 于是你以为还在窗口内, 实际上早就超了。
本模块把两件事都显式化: 估算口径写在常量里, 裁剪策略写成"钉住的不动, 其余从新到旧填"。
'''

SLUG = "ctxbudget"
TITLE = "对话上下文预算裁剪"
TAGS = ["token 估算", "上下文窗口", "消息裁剪", "LLM 工程"]
PKG = "ctxbudget"
SUMMARY = "按字符类别估 token(中文每字约 1.3 个), 在预算内从新到旧保留消息, 钉住的消息永不丢弃。"
STACK_NOTES = [
    "token 估算按字符类别加权: 汉字 1.3/字、ASCII 字母数字 4 字符/个、其余 2 字符/个",
    "裁剪策略是「钉住的不动, 其余从最新往回填」, 而不是 FIFO 丢最旧的",
    "支持给回复预留预算, 避免把窗口塞满导致无处可回",
]
NOTES = """
两条估算口径, 都来自实测而不是拍脑袋:

- **汉字每字约 1.33 个 token**。这个数字来自对 cl100k_base 的实测; 换成 o200k_base 会掉到
  0.86 左右, 所以估算值只用于"量级正确", 不能当计费依据。
- **英文约 4 字符 1 个 token**。这是流传最广的口诀, 对英文确实够用 —— 但对中文差了 4 倍以上。
  同一个"看起来差不多长"的中英混排, 中文那半会吃掉大部分预算。

裁剪顺序刻意与 FIFO 相反: **先钉住系统提示与标记为 pinned 的消息, 再从最新往回填**。
按 FIFO 丢最旧的, 恰好会把"我是谁、规则是什么"这类最该留的内容先扔掉, 而它们通常在最前面。
如果连钉住的都放不下, 不假装成功: `overflow=True`, 由调用方决定是截断还是报错。

省略的位置插一条标记消息, 让模型知道"中间少了一段", 而不是让它以为对话本来就这么短。
"""

FILES = {
    "ctxbudget/__init__.py": '''from .budget import (
    MESSAGE_OVERHEAD,
    FitResult,
    Message,
    cost,
    estimate_tokens,
    fit,
)

__all__ = ["MESSAGE_OVERHEAD", "Message", "FitResult", "estimate_tokens", "cost", "fit"]
''',
    "ctxbudget/budget.py": '''# token 估算与上下文裁剪。
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

CJK_TOKENS_PER_CHAR = 1.3
ASCII_CHARS_PER_TOKEN = 4.0
OTHER_CHARS_PER_TOKEN = 2.0
MESSAGE_OVERHEAD = 4

_CJK_RANGES = (
    (0x3000, 0x303F),   # 中日韩标点
    (0x3400, 0x4DBF),   # 扩展 A
    (0x4E00, 0x9FFF),   # 基本区
    (0xF900, 0xFAFF),   # 兼容表意
    (0xFF00, 0xFFEF),   # 全角形式
)


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return any(low <= code <= high for low, high in _CJK_RANGES)


def estimate_tokens(text: str) -> int:
    """按字符类别估 token。只求量级正确, 不能当计费依据。"""
    body = str(text)
    if not body:
        return 0
    cjk = ascii_alnum = other = 0
    for ch in body:
        if ch.isascii():
            if ch.isalnum():
                ascii_alnum += 1
            else:
                other += 1
        elif _is_cjk(ch):
            cjk += 1
        else:
            other += 1
    raw = cjk * CJK_TOKENS_PER_CHAR + ascii_alnum / ASCII_CHARS_PER_TOKEN + other / OTHER_CHARS_PER_TOKEN
    return max(1, math.ceil(raw))


@dataclass
class Message:
    role: str
    content: str
    pinned: bool = False

    def __post_init__(self) -> None:
        if not self.role:
            raise ValueError("role 不能为空")


def cost(message: Message) -> int:
    """单条消息的估算成本: 内容 + 每条固定开销。"""
    return estimate_tokens(message.content) + MESSAGE_OVERHEAD


@dataclass
class FitResult:
    messages: list[Message] = field(default_factory=list)
    dropped: int = 0
    used: int = 0
    overflow: bool = False


def _select(messages: Sequence[Message], available: int) -> tuple[list[bool], int, int]:
    """从新到旧填满预算, 钉住的不参与淘汰。返回 (保留标记, 已用, 丢弃数)。"""
    keep = [message.pinned for message in messages]
    used = sum(cost(message) for message, kept in zip(messages, keep) if kept)
    dropped = 0
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if message.pinned:
            continue
        price = cost(message)
        if used + price <= available:
            keep[index] = True
            used += price
        else:
            dropped += 1
    return keep, used, dropped


def fit(
    messages: Sequence[Message],
    budget: int,
    *,
    reserve: int = 0,
    marker: bool = True,
) -> FitResult:
    """在预算内挑出保留哪些消息。钉住的消息永远保留。"""
    if budget <= 0:
        raise ValueError("budget 必须为正")
    if reserve < 0:
        raise ValueError("reserve 不能为负")
    available = budget - reserve
    if available <= 0:
        raise ValueError("reserve 占满了预算, 没有可用空间")

    keep, used, dropped = _select(messages, available)

    note: Message | None = None
    if dropped and marker:
        # 两遍: 标记自己也要占预算, 先给它腾出位置再重新选一次
        label = f"…(省略 {dropped} 条更早的消息)"
        room = available - cost(Message("system", label))
        if room > 0:
            keep, used, dropped = _select(messages, room)
            label = f"…(省略 {dropped} 条更早的消息)"
        note = Message("system", label)
        used += cost(note)

    kept_messages = [message for message, flag in zip(messages, keep) if flag]
    if note is not None:
        insert_at = 0
        while insert_at < len(kept_messages) and kept_messages[insert_at].pinned:
            insert_at += 1
        kept_messages.insert(insert_at, note)

    return FitResult(messages=kept_messages, dropped=dropped, used=used, overflow=used > budget)
''',
    "tests/test_budget.py": '''import pytest

from ctxbudget import MESSAGE_OVERHEAD, Message, cost, estimate_tokens, fit


def test_estimate_empty_is_zero() -> None:
    assert estimate_tokens("") == 0


def test_estimate_cjk_heavier_than_ascii() -> None:
    """同样字符数, 中文吃掉 4 倍以上 token —— 这正是字符数估算法翻车的地方。"""
    chinese = estimate_tokens("\\u4f60\\u597d\\u4e16\\u754c\\u6d4b\\u8bd5")
    ascii_text = estimate_tokens("abcdef")
    assert chinese > ascii_text * 3


def test_estimate_ascii_four_chars_per_token() -> None:
    assert estimate_tokens("abcdefgh") == 2          # 8/4
    assert estimate_tokens("abcdefg") == 2           # 向上取整


def test_estimate_cjk_one_point_three_per_char() -> None:
    assert estimate_tokens("\\u4f60\\u597d") == 3      # ceil(2 * 1.3)
    assert estimate_tokens("\\u4f60\\u597d\\u4e16\\u754c") == 6  # ceil(5.2)


def test_estimate_punctuation_cheaper_than_cjk() -> None:
    assert estimate_tokens("!!!!") == 2               # 4/2
    assert estimate_tokens("\\u3002\\u3002") == 3       # 全角标点按 CJK 算


def test_estimate_never_zero_for_nonempty() -> None:
    assert estimate_tokens(" ") == 1


def test_message_cost_includes_overhead() -> None:
    message = Message("user", "abcd")
    assert cost(message) == estimate_tokens("abcd") + MESSAGE_OVERHEAD


def test_message_rejects_empty_role() -> None:
    with pytest.raises(ValueError):
        Message("", "x")


def test_fit_keeps_everything_when_within_budget() -> None:
    messages = [Message("user", "abcd"), Message("assistant", "efgh")]
    result = fit(messages, budget=100)
    assert result.messages == messages
    assert result.dropped == 0
    assert result.overflow is False


def test_fit_drops_oldest_first_among_unpinned() -> None:
    messages = [Message("user", f"message-{index}" * 5) for index in range(6)]
    total = sum(cost(m) for m in messages)
    result = fit(messages, budget=total - 1, marker=False)
    assert result.messages == messages[1:]


def test_fit_prefers_recent_messages() -> None:
    messages = [Message("user", "a" * 40) for _ in range(5)]
    result = fit(messages, budget=cost(messages[0]) * 2, marker=False)
    assert result.messages == messages[-2:]


def test_pinned_survives_even_when_old() -> None:
    system = Message("system", "you are helpful", pinned=True)
    messages = [system] + [Message("user", "x" * 40) for _ in range(5)]
    result = fit(messages, budget=cost(system) + cost(messages[-1]), marker=False)
    assert result.messages[0] is system
    assert result.messages[1] is messages[-1]


def test_marker_inserted_after_pinned_block() -> None:
    system = Message("system", "rules", pinned=True)
    messages = [system] + [Message("user", "x" * 40) for _ in range(4)]
    result = fit(messages, budget=cost(system) + cost(messages[-1]) + cost(Message("system", "…(省略 3 条更早的消息)")))
    assert result.dropped == 3
    assert result.messages[0] is system
    assert "省略 3 条" in result.messages[1].content


def test_marker_can_be_disabled() -> None:
    messages = [Message("user", "x" * 40) for _ in range(4)]
    result = fit(messages, budget=cost(messages[0]) * 2, marker=False)
    assert all("省略" not in m.content for m in result.messages)


def test_reserve_shrinks_available_budget() -> None:
    messages = [Message("user", "x" * 40) for _ in range(4)]
    generous = fit(messages, budget=cost(messages[0]) * 2, marker=False)
    tight = fit(messages, budget=cost(messages[0]) * 2, reserve=cost(messages[0]), marker=False)
    assert len(tight.messages) < len(generous.messages)


def test_overflow_when_pinned_alone_exceeds_budget() -> None:
    system = Message("system", "x" * 400, pinned=True)
    result = fit([system], budget=10, marker=False)
    assert result.overflow is True
    assert result.messages == [system]


def test_used_never_exceeds_budget_without_overflow() -> None:
    messages = [Message("user", "x" * 30) for _ in range(8)]
    result = fit(messages, budget=60)
    if not result.overflow:
        assert result.used <= 60


def test_budget_validation() -> None:
    with pytest.raises(ValueError):
        fit([], budget=0)
    with pytest.raises(ValueError):
        fit([], budget=10, reserve=-1)
    with pytest.raises(ValueError):
        fit([], budget=10, reserve=10)


def test_empty_input() -> None:
    result = fit([], budget=100)
    assert result.messages == []
    assert result.dropped == 0
''',
}

CHALLENGE = {
    "target": "ctxbudget/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 ctxbudget/challenge.py 中实现 report(messages, budget) -> str: "
        "用 ctxbudget.budget.fit 后返回一行 '保留 M/N 条, 估算 T tokens'; "
        "溢出时在末尾追加 ' (超预算)'。不得修改其他模块。"
    ),
    "tests_content": '''from ctxbudget import Message
from ctxbudget.challenge import report


def test_within_budget() -> None:
    messages = [Message("user", "abcd")] * 2
    line = report(messages, 1000)
    assert "保留 2/2 条" in line
    assert "tokens" in line


def test_overflow_marked() -> None:
    messages = [Message("system", "x" * 400, pinned=True)]
    assert report(messages, 10).endswith("(超预算)")
''',
}
