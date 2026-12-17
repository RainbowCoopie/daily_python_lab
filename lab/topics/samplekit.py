'''可复现的随机采样: 蓄水池抽样、加权无放回抽样、定种洗牌。

灵感来源:
- Algorithm R 的标准写法: 前 k 个直接进池; 之后第 i 个元素抽 j = randrange(i+1),
  若 j < k 就替换池中第 j 个 —— 于是每个元素被选中的概率恒为 k/n, 不需要知道总量
  (https://ciatgit.ciat.cgiar.org/Data_driven_sustainability_public/terra-i/rasterop/-/blob/8a0cbe1414c76f37c9a73000fa6f18640e5d0dc2/rasterop/tiled_op/sampling.py)
- 加权无放回抽样的一个漂亮做法: Efraimidis–Spirakis 给每个元素算 key = u^(1/w),
  取 key 最大的 k 个 —— 一次遍历就得到按权重比例的样本, 不用每次重算全部权重
  (https://pub.dev/documentation/saropa_dart_utils/1.6.3/collections_constrained_subset_utils/)
- 定种洗牌: 把种子交给独立的 Random 实例, 跑标准 Fisher–Yates,
  不碰全局随机状态, 于是同样输入永远得到同样排列
  (https://www.volcengine.com/article/3911027)

为什么值得单独做一层: "从十万条日志里抽十条看看"这种事每天都在做, 而随手写的 `random.sample`
在大数据上要么全读进内存, 要么概率不均匀。另外**可复现**很关键 —— 排障时要能从同一个种子
重现出同一批样本, 否则"我再抽一次"就变成了换一批数据看。
'''

SLUG = "samplekit"
TITLE = "可复现随机采样"
TAGS = ["蓄水池抽样", "加权抽样", "定种洗牌", "算法"]
PKG = "samplekit"
SUMMARY = "蓄水池抽样(单遍、常数内存)、加权无放回抽样、定种 Fisher-Yates 洗牌, 结果可复现。"
STACK_NOTES = [
    "蓄水池抽样用 Algorithm R: 第 i 个元素的替换概率是 randrange(i+1) < k",
    "加权抽样用 Efraimidis-Spirakis: key = u^(1/w), 取最大的 k 个",
    "随机数生成器一律注入, 不碰全局 random 状态, 同样种子永远同样结果",
]
NOTES = """
三个算法, 各自的坑:

**蓄水池抽样**的边界在 `randrange(i + 1)`。写成 `randrange(i)` 会让第 i 个元素永远替换不了自己,
概率就不均匀了 —— 而且这种偏差肉眼看不出来, 只有跑几千次统计才发现。
另一个容易忽略的点: k=0 时也要返回空列表, 而不是让循环里的 `j < 0` 恒假却仍在消耗随机数。

**加权无放回**如果"每次按权重抽一个再删掉", 复杂度是 O(n·k), 而且每轮都要重算权重和。
Efraimidis–Spirakis 的做法是给每个元素一个 key = u^(1/w) 然后取最大的 k 个:
权重越大, key 越接近 1, 越容易胜出。一次遍历, 结果也天然无放回。

**定种可复现**的关键是"不碰全局 random 状态"。用 `random.seed()` 设置全局种子会污染调用方;
这里所有函数都接受注入的 `Random` 实例, 不传就用默认的(不可复现)——**可复现是显式选择的**。
"""

FILES = {
    "samplekit/__init__.py": '''from .sample import reservoir, shuffle, weighted_choice, weighted_sample

__all__ = ["reservoir", "weighted_sample", "weighted_choice", "shuffle"]
''',
    "samplekit/sample.py": '''# 采样: 蓄水池 / 加权 / 洗牌。
from __future__ import annotations

import random
from typing import Iterable, Sequence, TypeVar

T = TypeVar("T")


def reservoir(stream: Iterable[T], k: int, rng: random.Random | None = None) -> list[T]:
    """单遍蓄水池抽样(Algorithm R): 只存 k 个元素, 无需知道总量。"""
    if k < 0:
        raise ValueError("k 不能为负")
    if k == 0:
        return []
    generator = rng or random.Random()
    pool: list[T] = []
    for index, item in enumerate(stream):
        if index < k:
            pool.append(item)
            continue
        j = generator.randrange(index + 1)
        if j < k:
            pool[j] = item
    return pool


def _check_weights(weights: Sequence[float]) -> None:
    if any(weight < 0 for weight in weights):
        raise ValueError("权重不能为负")
    if sum(weights) <= 0:
        raise ValueError("权重之和必须为正")


def weighted_sample(
    items: Sequence[T],
    weights: Sequence[float],
    k: int,
    rng: random.Random | None = None,
) -> list[T]:
    """加权无放回抽样(Efraimidis-Spirakis): key = u^(1/w), 取最大的 k 个。"""
    if len(items) != len(weights):
        raise ValueError("items 与 weights 长度必须一致")
    if k < 0:
        raise ValueError("k 不能为负")
    _check_weights(weights)
    if k == 0:
        return []

    generator = rng or random.Random()
    scored: list[tuple[float, int, T]] = []
    for position, (item, weight) in enumerate(zip(items, weights)):
        if weight <= 0:
            continue
        key = generator.random() ** (1.0 / weight)
        scored.append((key, position, item))
    scored.sort(key=lambda entry: entry[0], reverse=True)
    return [entry[2] for entry in scored[:k]]


def weighted_choice(items: Sequence[T], weights: Sequence[float], rng: random.Random | None = None) -> T:
    """按权重抽一个(允许重复调用, 这里单次不放回无意义)。"""
    if not items:
        raise ValueError("候选不能为空")
    if len(items) != len(weights):
        raise ValueError("items 与 weights 长度必须一致")
    _check_weights(weights)
    generator = rng or random.Random()
    target = generator.random() * sum(weights)
    cumulative = 0.0
    for item, weight in zip(items, weights):
        cumulative += weight
        if target <= cumulative:
            return item
    return items[-1]


def shuffle(items: Sequence[T], seed: int | random.Random | None = None) -> list[T]:
    """定种 Fisher-Yates 洗牌; 返回新列表, 不改动入参。"""
    generator = seed if isinstance(seed, random.Random) else random.Random(seed)
    out = list(items)
    for index in range(len(out) - 1, 0, -1):
        swap = generator.randrange(index + 1)
        out[index], out[swap] = out[swap], out[index]
    return out
''',
    "tests/test_reservoir.py": '''import random

import pytest

from samplekit import reservoir

STREAM = [f"v{i}" for i in range(1000)]


def test_fills_up_to_capacity() -> None:
    assert sorted(reservoir(["a", "b", "c"], 5)) == ["a", "b", "c"]


def test_capacity_exactly() -> None:
    assert sorted(reservoir(["a", "b", "c"], 3)) == ["a", "b", "c"]


def test_oversized_stream_keeps_k() -> None:
    assert len(reservoir(STREAM, 10, rng=random.Random(0))) == 10


def test_empty_stream() -> None:
    assert reservoir([], 5) == []


def test_zero_capacity() -> None:
    assert reservoir(STREAM, 0) == []


def test_negative_capacity_rejected() -> None:
    with pytest.raises(ValueError):
        reservoir(STREAM, -1)


def test_deterministic_with_seed() -> None:
    first = reservoir(STREAM, 10, rng=random.Random(42))
    second = reservoir(STREAM, 10, rng=random.Random(42))
    assert first == second


def test_different_seed_gives_different_sample() -> None:
    assert reservoir(STREAM, 10, rng=random.Random(1)) != reservoir(STREAM, 10, rng=random.Random(2))


def test_sample_items_are_from_stream() -> None:
    assert all(item in STREAM for item in reservoir(STREAM, 10, rng=random.Random(3)))


def test_no_duplicates_in_sample() -> None:
    sample = reservoir(STREAM, 20, rng=random.Random(4))
    assert len(set(sample)) == len(sample)


def test_consume_generator_stream() -> None:
    """流式输入也要能用: 不要求是 list。"""
    stream = (f"v{i}" for i in range(500))
    assert len(reservoir(stream, 5, rng=random.Random(9))) == 5


def test_roughly_uniform_distribution() -> None:
    """跑 2000 次, 每个元素被选中的次数应当接近均值(固定种子, 结果稳定)。"""
    counts = {i: 0 for i in range(10)}
    for trial in range(2000):
        sample = reservoir(range(10), 3, rng=random.Random(trial))
        for item in sample:
            counts[item] += 1
    expected = 2000 * 3 / 10
    for count in counts.values():
        assert 0.7 * expected < count < 1.3 * expected
''',
    "tests/test_weighted.py": '''import random

import pytest

from samplekit import shuffle, weighted_choice, weighted_sample


def test_weighted_sample_returns_k_distinct() -> None:
    items = list("abcdef")
    got = weighted_sample(items, [1, 1, 1, 1, 1, 1], 3, rng=random.Random(0))
    assert len(got) == 3 and len(set(got)) == 3


def test_heavy_items_favoured() -> None:
    items = ["heavy", "light"]
    picks = [weighted_sample(items, [100, 1], 1, rng=random.Random(trial))[0] for trial in range(200)]
    assert picks.count("heavy") > picks.count("light") * 5


def test_zero_weight_items_never_picked() -> None:
    got = weighted_sample(["a", "b", "c"], [0, 1, 0], 2, rng=random.Random(0))
    assert got == ["b"]


def test_k_larger_than_positive_items() -> None:
    got = weighted_sample(["a", "b"], [1, 1], 5, rng=random.Random(0))
    assert sorted(got) == ["a", "b"]


def test_deterministic_weighted() -> None:
    args = (list("abcde"), [1, 2, 3, 4, 5], 2)
    assert weighted_sample(*args, rng=random.Random(7)) == weighted_sample(*args, rng=random.Random(7))


def test_weight_validation() -> None:
    with pytest.raises(ValueError):
        weighted_sample(["a"], [-1], 1)
    with pytest.raises(ValueError):
        weighted_sample(["a"], [0], 1)
    with pytest.raises(ValueError):
        weighted_sample(["a", "b"], [1], 1)


def test_weighted_choice_respects_weights() -> None:
    picks = [weighted_choice(["x", "y"], [9, 1], rng=random.Random(i)) for i in range(500)]
    assert picks.count("x") > picks.count("y") * 3


def test_weighted_choice_empty() -> None:
    with pytest.raises(ValueError):
        weighted_choice([], [])


def test_shuffle_is_a_permutation() -> None:
    items = list(range(20))
    assert sorted(shuffle(items, seed=1)) == items


def test_shuffle_does_not_mutate_input() -> None:
    items = [1, 2, 3]
    shuffle(items, seed=1)
    assert items == [1, 2, 3]


def test_shuffle_deterministic() -> None:
    assert shuffle(list(range(30)), seed=5) == shuffle(list(range(30)), seed=5)


def test_shuffle_different_seeds_differ() -> None:
    assert shuffle(list(range(30)), seed=1) != shuffle(list(range(30)), seed=2)


def test_shuffle_accepts_rng_object() -> None:
    assert shuffle(list(range(10)), seed=random.Random(3)) == shuffle(list(range(10)), seed=3)


def test_shuffle_empty_and_single() -> None:
    assert shuffle([], seed=1) == []
    assert shuffle([7], seed=1) == [7]
''',
}

CHALLENGE = {
    "target": "samplekit/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 samplekit/challenge.py 中实现 sample_ids(ids, k, seed=0) -> list[str]: "
        "用 samplekit.sample.reservoir 从 ids 里抽样, 结果按字典序排序返回。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from samplekit.challenge import sample_ids


def test_sample_ids() -> None:
    got = sample_ids([f"id{i}" for i in range(100)], 3, seed=1)
    assert len(got) == 3
    assert got == sorted(got)
''',
}
