import random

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
