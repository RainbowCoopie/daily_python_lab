'''布隆过滤器: 用固定大小的位数组回答"这东西可能见过吗", 绝不漏报, 但可能误报。

灵感来源:
- 位数组大小的最优公式: m = -n·ln(p) / (ln 2)², 哈希个数 k = (m/n)·ln 2;
  此时假阳性率约为 0.6185^(m/n)
  (https://android.googlesource.com/platform/external/guava/+/2545a3209fb7977bbccd1a9113d9ca7997ef5981/guava/src/com/google/common/hash/BloomFilter.java)
- Kirsch–Mitzenmacher 的双哈希技巧: 只需要两个哈希函数 h1、h2,
  用 g_i(x) = h1(x) + i·h2(x) 就能模拟出 k 个哈希, 假阳性率没有渐近损失
  (https://dl.acm.org/doi/10.1007/11841036_42)
- 基本性质: 返回"不在"时一定不在(没有假阴性); 返回"在"时可能只是哈希撞了
  (https://ar5iv.labs.arxiv.org/html/2301.00754)

为什么值得单独做一层: 爬虫的 URL 去重、缓存穿透防护、恶意域名名单, 都是"集合很大但只问在不在"。
布隆过滤器把内存压到每条约 10 位, 代价是可能误报 —— 而这个代价必须说清楚,
因为它决定了你能不能把"可能见过"当成"见过"。
'''

SLUG = "bloom"
TITLE = "布隆过滤器"
TAGS = ["布隆过滤器", "概率数据结构", "双哈希", "去重"]
PKG = "bloom"
SUMMARY = "按目标容量与误判率自动定尺寸的布隆过滤器: 双哈希模拟 k 个哈希, 绝无假阴性。"
STACK_NOTES = [
    "m = ceil(-n·ln p / (ln2)²), k = max(1, round((m/n)·ln2)) —— 由容量与误判率自动算出",
    "两个哈希就够: g_i = h1 + i·h2 (mod m), 不必真的算 k 次哈希",
    "只保证「说不在就一定不在」; 说在可能是误报 —— 误报率随插入数上升",
]
NOTES = """
**它保证什么、不保证什么**:
- 说"不在" → **一定真的不在**(没有假阴性)。因为插入时把对应的 k 个位都置成了 1,
  查询时只要有一个是 0 就说明没插入过。
- 说"在" → **可能只是哈希撞了**(假阳性)。所以它适合当"快速排除", 不适合当"确证"。

**尺寸从哪来**: `BloomFilter(capacity=1000, error_rate=0.01)` 会自动算出
m ≈ 9586 位(约 1.2 KB)与 k = 7。公式来自把假阳性率对 k 求导取极值。

**双哈希**: 对每个元素用 sha256 取两个 64 位整数 h1、h2, 第 i 个位置就是 `(h1 + i*h2) % m`。
不用真的做 k 次哈希 —— Kirsch 与 Mitzenmacher 证明这样做没有渐近损失。

**误报率是估算**: `estimated_false_positive_rate()` 用公式 (1 − e^(−k·n/m))^k 算,
n 是已插入的不重复元素数。它假定哈希均匀, 所以实际值会有波动。

**为什么不内置 `hash()`**: Python 的内置 hash 每进程随机(哈希种子), 跨进程结果不一致 ——
这种结构一旦要落盘或跨进程共享, 就必须用稳定哈希。

**count 是近似值**: `add()` 时若过滤器已经判定「存在」就不重复计数 —— 而这次判定可能是假阳性,
于是 count 会比实际插入数略小(演示里插 1000 条, count 显示 999)。想要精确计数请自己另记一本账。
"""

FILES = {
    "bloom/__init__.py": '''from .filter import BloomFilter

__all__ = ["BloomFilter"]
''',
    "bloom/filter.py": '''# 布隆过滤器: 自动定尺寸 + 双哈希。
from __future__ import annotations

import hashlib
import math

LN2 = math.log(2.0)


class BloomFilter:
    """固定大小的布隆过滤器; 绝不假阴性, 可能假阳性。"""

    def __init__(self, capacity: int, error_rate: float = 0.01) -> None:
        if capacity < 1:
            raise ValueError("capacity 至少为 1")
        if not (0.0 < error_rate < 1.0):
            raise ValueError("error_rate 必须在 (0, 1) 之间")
        self.capacity = int(capacity)
        self.error_rate = float(error_rate)
        self.bit_count = math.ceil(-self.capacity * math.log(self.error_rate) / (LN2 * LN2))
        self.hash_count = max(1, round(self.bit_count / self.capacity * LN2))
        self._bits = bytearray((self.bit_count + 7) // 8)
        self._added = 0

    @property
    def count(self) -> int:
        """近似计数: add() 时过滤器判定为「已存在」的不重复计入。

        注意这个判定本身可能是假阳性, 所以 count 会略偏小(演示里插 1000 条显示 999)。
        """
        return self._added

    def _positions(self, item: object):
        data = item.encode("utf-8") if isinstance(item, str) else bytes(item)
        digest = hashlib.sha256(data).digest()
        first = int.from_bytes(digest[:16], "big")
        second = int.from_bytes(digest[16:], "big") | 1
        for index in range(self.hash_count):
            yield (first + index * second) % self.bit_count

    def _get(self, position: int) -> bool:
        return bool(self._bits[position >> 3] & (1 << (position & 7)))

    def _set(self, position: int) -> None:
        self._bits[position >> 3] |= 1 << (position & 7)

    def add(self, item: object) -> None:
        fresh = not self.__contains__(item)
        for position in self._positions(item):
            self._set(position)
        if fresh:
            self._added += 1

    def __contains__(self, item: object) -> bool:
        return all(self._get(position) for position in self._positions(item))

    def estimated_false_positive_rate(self) -> float:
        if self._added == 0:
            return 0.0
        exponent = -self.hash_count * self._added / self.bit_count
        return (1.0 - math.exp(exponent)) ** self.hash_count

    def __len__(self) -> int:
        return self._added
''',
    "tests/test_bloom.py": '''import math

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
    bf.add(b"\\x00\\x01")
    assert b"\\x00\\x01" in bf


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
''',
}

CHALLENGE = {
    "target": "bloom/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 bloom/challenge.py 中实现 describe(bf: BloomFilter) -> str: "
        "返回 '9586 位 / 7 个哈希 / 已插入 1000 条'; 用 bit_count、hash_count、count。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from bloom import BloomFilter
from bloom.challenge import describe


def test_describe() -> None:
    bf = BloomFilter(capacity=1000, error_rate=0.01)
    for i in range(1000):
        bf.add(f"k{i}")
    assert describe(bf) == "9586 位 / 7 个哈希 / 已插入 1000 条"
''',
}
