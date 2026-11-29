import pytest

from ctxbudget import MESSAGE_OVERHEAD, Message, cost, estimate_tokens, fit


def test_estimate_empty_is_zero() -> None:
    assert estimate_tokens("") == 0


def test_estimate_cjk_heavier_than_ascii() -> None:
    """同样字符数, 中文吃掉 4 倍以上 token —— 这正是字符数估算法翻车的地方。"""
    chinese = estimate_tokens("\u4f60\u597d\u4e16\u754c\u6d4b\u8bd5")
    ascii_text = estimate_tokens("abcdef")
    assert chinese > ascii_text * 3


def test_estimate_ascii_four_chars_per_token() -> None:
    assert estimate_tokens("abcdefgh") == 2          # 8/4
    assert estimate_tokens("abcdefg") == 2           # 向上取整


def test_estimate_cjk_one_point_three_per_char() -> None:
    assert estimate_tokens("\u4f60\u597d") == 3      # ceil(2 * 1.3)
    assert estimate_tokens("\u4f60\u597d\u4e16\u754c") == 6  # ceil(5.2)


def test_estimate_punctuation_cheaper_than_cjk() -> None:
    assert estimate_tokens("!!!!") == 2               # 4/2
    assert estimate_tokens("\u3002\u3002") == 3       # 全角标点按 CJK 算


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
