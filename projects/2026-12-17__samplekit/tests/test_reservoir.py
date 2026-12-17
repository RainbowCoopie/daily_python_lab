import random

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
