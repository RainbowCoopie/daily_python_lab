import math

import pytest

from bloom import BloomFilter


def test_sizing_matches_formula() -> None:
    bf = BloomFilter(capacity=1000, error_rate=0.01)
    expected_m = math.ceil(-1000 * math.log(0.01) / (math.log(2) ** 2))
    assert bf.bit_count == expected_m          # 9586
    assert bf.hash_count == round(expected_m / 1000 * math.log(2))   # 7


def test_default_error_rate() -> None:
    assert BloomFilter(100).error_rate == 0.01


def test_empty_filter_contains_nothing() -> None:
    bf = BloomFilter(100)
    assert "anything" not in bf


def test_add_then_contains() -> None:
    bf = BloomFilter(100)
    bf.add("hello")
    assert "hello" in bf


def test_no_false_negatives() -> None:
    bf = BloomFilter(1000, 0.01)
    items = [f"user:{i}" for i in range(500)]
    for item in items:
        bf.add(item)
    assert all(item in bf for item in items)


def test_count_tracks_distinct_items() -> None:
    bf = BloomFilter(100)
    bf.add("a")
    bf.add("a")
    bf.add("b")
    assert bf.count == 2


def test_len_matches_count() -> None:
    bf = BloomFilter(100)
    for i in range(10):
        bf.add(i)
    assert len(bf) == 10


def test_deterministic_across_instances() -> None:
    first = BloomFilter(capacity=100)
    second = BloomFilter(capacity=100)
    for word in ("a", "b", "c"):
        first.add(word)
        second.add(word)
    for probe in ("a", "b", "c", "d"):
        assert (probe in first) == (probe in second)


def test_accepts_bytes() -> None:
    bf = BloomFilter(100)
    bf.add(b"\x00\x01")
    assert b"\x00\x01" in bf


def test_accepts_non_string_objects() -> None:
    bf = BloomFilter(100)
    bf.add(12345)
    assert 12345 in bf


def test_estimated_rate_zero_when_empty() -> None:
    assert BloomFilter(100).estimated_false_positive_rate() == 0.0


def test_estimated_rate_grows_with_count() -> None:
    bf = BloomFilter(capacity=1000, error_rate=0.01)
    early = None
    for i in range(1000):
        bf.add(f"k{i}")
        if i == 99:
            early = bf.estimated_false_positive_rate()
    assert early is not None
    assert bf.estimated_false_positive_rate() > early


def test_estimated_rate_near_target_at_capacity() -> None:
    bf = BloomFilter(capacity=1000, error_rate=0.01)
    for i in range(1000):
        bf.add(f"k{i}")
    assert 0.005 < bf.estimated_false_positive_rate() < 0.02


def test_validation() -> None:
    with pytest.raises(ValueError):
        BloomFilter(capacity=0)
    with pytest.raises(ValueError):
        BloomFilter(capacity=10, error_rate=0.0)
    with pytest.raises(ValueError):
        BloomFilter(capacity=10, error_rate=1.0)


def test_small_error_rate_needs_more_bits() -> None:
    tight = BloomFilter(capacity=100, error_rate=0.001)
    loose = BloomFilter(capacity=100, error_rate=0.1)
    assert tight.bit_count > loose.bit_count


def test_bit_array_size_in_bytes() -> None:
    bf = BloomFilter(capacity=1000, error_rate=0.01)
    assert len(bf._bits) == math.ceil(bf.bit_count / 8)


def test_empirical_false_positive_rate_is_bounded() -> None:
    """实测一下: 1000 个已插入, 再拿 3000 个没插入的去问, 误报应当不多。"""
    bf = BloomFilter(capacity=1000, error_rate=0.01)
    for i in range(1000):
        bf.add(f"in:{i}")
    false_positives = sum(1 for i in range(3000) if f"out:{i}" in bf)
    assert false_positives / 3000 < 0.05


def test_membership_is_stable_after_many_adds() -> None:
    bf = BloomFilter(capacity=2000, error_rate=0.01)
    for i in range(1500):
        bf.add(f"x{i}")
    assert "x0" in bf and "x1499" in bf


def test_hash_count_at_least_one() -> None:
    bf = BloomFilter(capacity=10, error_rate=0.5)
    assert bf.hash_count >= 1


def test_still_no_false_negatives_beyond_capacity() -> None:
    """超过容量只会让误报变多, 但绝不漏报 —— 这是布隆过滤器的硬保证。"""
    bf = BloomFilter(capacity=100, error_rate=0.01)
    items = [f"v{i}" for i in range(300)]
    for item in items:
        bf.add(item)
    assert all(item in bf for item in items)


def test_str_and_bytes_are_the_same_item() -> None:
    bf = BloomFilter(100)
    bf.add("abc")
    assert b"abc" in bf


def test_estimated_rate_matches_formula() -> None:
    bf = BloomFilter(capacity=1000, error_rate=0.01)
    for i in range(100):
        bf.add(f"k{i}")
    expected = (1 - math.exp(-bf.hash_count * bf.count / bf.bit_count)) ** bf.hash_count
    assert bf.estimated_false_positive_rate() == pytest.approx(expected)


def test_cjk_items() -> None:
    bf = BloomFilter(100)
    bf.add("中文条目")
    assert "中文条目" in bf
