# 采样: 蓄水池 / 加权 / 洗牌。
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
