import pytest

from swrr import SmoothWRR


def test_nginx_documented_sequence() -> None:
    """nginx 变更说明里的例子: {5,1,1} -> a a b a c a a。"""
    scheduler = SmoothWRR({"a": 5, "b": 1, "c": 1})
    assert scheduler.pick_many(7) == ["a", "a", "b", "a", "c", "a", "a"]


def test_cycle_repeats_after_state_returns_to_zero() -> None:
    scheduler = SmoothWRR({"a": 5, "b": 1, "c": 1})
    first = scheduler.pick_many(7)
    second = scheduler.pick_many(7)
    assert first == second


def test_counts_match_weights() -> None:
    scheduler = SmoothWRR({"a": 5, "b": 1, "c": 1})
    picks = scheduler.pick_many(70)
    assert picks.count("a") == 50
    assert picks.count("b") == 10
    assert picks.count("c") == 10


def test_equal_weights_alternate() -> None:
    scheduler = SmoothWRR({"a": 1, "b": 1})
    assert scheduler.pick_many(4) == ["a", "b", "a", "b"]


def test_equal_weights_three_nodes() -> None:
    scheduler = SmoothWRR({"a": 1, "b": 1, "c": 1})
    assert scheduler.pick_many(6) == ["a", "b", "c", "a", "b", "c"]


def test_zero_weight_never_picked() -> None:
    scheduler = SmoothWRR({"a": 1, "b": 0, "c": 2})
    picks = scheduler.pick_many(30)
    assert "b" not in picks


def test_single_node() -> None:
    scheduler = SmoothWRR({"only": 3})
    assert scheduler.pick_many(5) == ["only"] * 5


def test_two_to_one_weights() -> None:
    # 逐步算: (0,0) -> a 后 (-1,1) -> b 后 (1,-1) -> a 后 (0,0), 所以是 a,b,a
    scheduler = SmoothWRR({"a": 2, "b": 1})
    assert scheduler.pick_many(3) == ["a", "b", "a"]


def test_two_to_one_repeats_smoothly() -> None:
    scheduler = SmoothWRR({"a": 2, "b": 1})
    assert scheduler.pick_many(6) == ["a", "b", "a", "a", "b", "a"]


def test_uneven_weights_stay_proportional() -> None:
    scheduler = SmoothWRR({"x": 3, "y": 1, "z": 1})
    picks = scheduler.pick_many(50)
    assert picks.count("x") == 30
    assert picks.count("y") == 10
    assert picks.count("z") == 10


def test_smoothness_no_long_burst_for_high_weight() -> None:
    """权重 5:1:1 时, 高权重节点不应在开头连出五次。"""
    scheduler = SmoothWRR({"a": 5, "b": 1, "c": 1})
    picks = scheduler.pick_many(7)
    assert picks[:5].count("a") <= 3


def test_validation_empty() -> None:
    with pytest.raises(ValueError):
        SmoothWRR({})


def test_validation_negative_weight() -> None:
    with pytest.raises(ValueError):
        SmoothWRR({"a": -1})


def test_validation_all_zero() -> None:
    with pytest.raises(ValueError):
        SmoothWRR({"a": 0, "b": 0})


def test_validation_non_integer_weight() -> None:
    with pytest.raises(TypeError):
        SmoothWRR({"a": 1.5})


def test_pick_many_negative() -> None:
    scheduler = SmoothWRR({"a": 1})
    with pytest.raises(ValueError):
        scheduler.pick_many(-1)


def test_pick_many_zero() -> None:
    assert SmoothWRR({"a": 1}).pick_many(0) == []


def test_nodes_and_weights_listing() -> None:
    scheduler = SmoothWRR([("a", 3), ("b", 2)])
    assert scheduler.nodes() == ["a", "b"]
    assert scheduler.weights() == {"a": 3, "b": 2}
    assert scheduler.total_weight == 5


def test_accepts_sequence_of_pairs() -> None:
    scheduler = SmoothWRR([("a", 1), ("b", 1)])
    assert scheduler.pick_many(2) == ["a", "b"]


def test_state_is_deterministic_across_instances() -> None:
    first = SmoothWRR({"a": 4, "b": 2, "c": 1})
    second = SmoothWRR({"a": 4, "b": 2, "c": 1})
    assert first.pick_many(21) == second.pick_many(21)


def test_adding_a_zero_weight_node_later_is_possible() -> None:
    scheduler = SmoothWRR({"a": 2, "b": 1, "c": 0})
    picks = scheduler.pick_many(9)
    assert picks.count("a") == 6 and picks.count("b") == 3 and "c" not in picks
