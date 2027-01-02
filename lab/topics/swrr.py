'''平滑加权轮询(Smooth Weighted Round-Robin): nginx 的 upstream 算法, 权重按比例又能打散。

灵感来源:
- nginx 变更说明里的算法: 每次选择时, 每个节点把自己的权重加到"当前权重"上;
  选出当前权重最大的那个; 然后被选中的节点把自己的当前权重减去所有权重之和。
  权重 { 5, 1, 1 } 得到序列 a a b a c a a, 而朴素权重轮询会给出 a a a a a b c
  (https://trac.nginx.org/nginx/changeset/4621/nginx/)
- 朴素 WRR 的问题: 高权重节点在周期开头连续吃满流量, 容易造成瞬间毛刺
  (https://www.cnblogs.com/yangbodong/p/15344807.html)
- 同权重时的平局: 用严格大于比较, 先列出的节点先被选中(所以等权时就是严格交替)

为什么值得单独做一层: 轮询调度看起来简单 —— 按比例发就行 —— 但"按比例"和"均匀地按比例"
是两回事。手写调度器时最常见的写法就是朴素 WRR, 结果高权重的 key/节点在周期开头被打爆。
本模块是确定性的(没有随机数), 给定初始状态序列完全可复现, 因而可以写精确断言。
'''

SLUG = "swrr"
TITLE = "平滑加权轮询调度"
TAGS = ["负载均衡", "加权轮询", "SWRR", "nginx 算法"]
PKG = "swrr"
SUMMARY = "nginx 的平滑加权轮询: 按权重比例分配, 同时把同一节点的选中时刻打散, 序列完全确定。"
STACK_NOTES = [
    "每轮: current[i] += weight[i]; 选 current 最大者; 该节点 current -= 总权重",
    "对 {5,1,1}: 得到 a a b a c a a 而不是 a a a a a b c —— 比例相同, 但不再突发",
    "平局用严格大于比较, 先列出的先中; 所以等权时严格交替",
]
NOTES = """
**为什么需要"平滑"**: 朴素加权轮询按 `a×5, b×1, c×1` 排, 比例是对的, 但 a 在周期开头连吃 5 个,
后面 2 个才轮到别人 —— 流量在时间上堆成了一个尖峰。平滑版保持同样的总比例, 但让每个节点的
被选时刻尽量均匀分布。

**算法三步**(每一轮):
1. 每个有正权重的节点: `current += weight`;
2. 选出 `current` 最大的节点(平局取先列出的);
3. 被选中的节点: `current -= 总权重`。

**一段周期后状态回到原点**: 对整数权重, 做 `总权重 / gcd` 轮之后 current 全部归零,
序列开始重复。这也是为什么可以精确断言"前 7 次是 a a b a c a a"。

**零权重**: 不参与(既不加 current 也不被选), 用来临时"摘掉"某个节点。
"""

FILES = {
    "swrr/__init__.py": '''from .scheduler import SmoothWRR

__all__ = ["SmoothWRR"]
''',
    "swrr/scheduler.py": '''# nginx smooth weighted round-robin.
from __future__ import annotations

from typing import Mapping, Sequence


class SmoothWRR:
    """确定性平滑加权轮询; 不给随机数, 序列可复现。"""

    def __init__(self, weights: Mapping[str, int] | Sequence[tuple[str, int]]) -> None:
        items = list(weights.items()) if isinstance(weights, Mapping) else list(weights)
        if not items:
            raise ValueError("至少需要一个节点")
        state: list[list] = []
        for entry in items:
            name, weight = entry
            if isinstance(weight, bool) or not isinstance(weight, int):
                raise TypeError("权重必须是整数: " + repr(weight))
            if weight < 0:
                raise ValueError("权重不能为负: " + repr(name))
            state.append([name, weight, 0])
        if sum(row[1] for row in state) <= 0:
            raise ValueError("权重之和必须为正")
        self._state = state
        self._total = sum(row[1] for row in state)

    @property
    def total_weight(self) -> int:
        return self._total

    def nodes(self) -> list[str]:
        return [row[0] for row in self._state]

    def weights(self) -> dict[str, int]:
        return {row[0]: row[1] for row in self._state}

    def pick(self) -> str:
        """选下一个节点。"""
        best = None
        for row in self._state:
            if row[1] <= 0:
                continue
            row[2] += row[1]
            if best is None or row[2] > best[2]:
                best = row
        if best is None:
            raise ValueError("没有可用的节点(权重全为 0)")
        best[2] -= self._total
        return best[0]

    def pick_many(self, count: int) -> list[str]:
        if count < 0:
            raise ValueError("count 不能为负")
        return [self.pick() for _ in range(count)]
''',
    "tests/test_swrr.py": '''import pytest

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
''',
}

CHALLENGE = {
    "target": "swrr/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 swrr/challenge.py 中实现 distribution(weights, picks) -> dict[str, int]: "
        "用 swrr.scheduler.SmoothWRR, 返回每个节点被选中的次数。不得修改其他模块。"
    ),
    "tests_content": '''from swrr.challenge import distribution


def test_distribution() -> None:
    got = distribution({"a": 5, "b": 1, "c": 1}, 70)
    assert got == {"a": 50, "b": 10, "c": 10}
''',
}
