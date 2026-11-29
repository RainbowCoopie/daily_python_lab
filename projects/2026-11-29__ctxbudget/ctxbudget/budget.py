# token 估算与上下文裁剪。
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
