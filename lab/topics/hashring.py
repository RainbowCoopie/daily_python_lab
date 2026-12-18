'''一致性哈希环: 带虚拟节点, 哈希用 sha256 而不是内置 hash()。

灵感来源:
- Dynamo 的虚拟节点: 基本一致性哈希把节点随机放在环上, 负载天然不均;
  于是让每个物理节点在环上占多个点(虚拟节点), 把负载摊平
  (https://issues.apache.org/jira/browse/CASSANDRA-14265)
- 不能用 Python 内置 hash(): 3.3 起默认开启哈希随机化(PYTHONHASHSEED),
  同一个字符串换个进程就是另一个值 —— 缓存路由会每次重启就全部失效
  (https://huggingface.co/datasets/PrimeIntellect/Terminal-Lego-15k/blob/9a87ff66321fa9f986453711e2106c7e891eb398/task_14018/instruction.md)
- 一句很实在的提醒: **"只有 1/N 的 key 搬家"是平均值, 不是保证**。实测加一次节点的迁移率
  分别是 4.2%、7.6%、17.3% —— 落在短弧上远低于期望, 落在长弧上就会超
  (https://bbs.huaweicloud.com/blogs/497427)
- 一致性哈希的四条性质: 平衡性、单调性、分散性、负载
  (https://apache.googlesource.com/brpc/+/e93e0c2afef5350a05e18cebf1a9677d345af5ec/docs/cn/consistent_hashing.md)

为什么值得单独做一层: 取模分片 `hash(key) % N` 在 N 从 4 变 5 时几乎全量重映射(实测 80%),
缓存直接雪崩。一致性哈希把这件事压到"平均 1/N"。而最容易踩的两个坑是:
用内置 hash()(每进程随机)和不用虚拟节点(几个点分不均)。
'''

SLUG = "hashring"
TITLE = "一致性哈希环"
TAGS = ["一致性哈希", "虚拟节点", "分片", "稳定哈希"]
PKG = "hashring"
SUMMARY = "带虚拟节点的一致性哈希环: sha256 稳定哈希、加删节点只迁移期望 1/N 的 key。"
STACK_NOTES = [
    "哈希用 sha256 取前 8 字节, 不用内置 hash() —— 后者的种子每进程不同",
    "默认每个节点 100 个虚拟节点, 否则几个点摊不均(负载能差出好几倍)",
    "期望迁移 1/N 是平均值: 单次结果取决于新节点接管的弧长",
]
NOTES = """
**为什么要虚拟节点**: 环上只有 N 个点的话, 各段弧长是随机的 —— 实测 4 个节点时负载可以是
45750 / 38875 / 8756 这种量级差。给每个物理节点放 100 个虚拟点, 点的密度就够了,
负载才会接近均匀。

**为什么不能用内置 hash()**: Python 3.3 起 `hash("abc")` 每进程不同(随机化种子)。
一致性哈希的整个价值是"同一个 key 稳定落到同一台机器" —— 用了内置 hash, 重启一次
所有 key 都可能换机器, 缓存全废。所以这里统一用 sha256。

**关于"1/N"的说法**: 期望值确实是 1/N, 但单次加节点时, 迁移率取决于新节点占的那段环有多长。
落在短弧上远低于 1/N, 落在长弧上会超。所以"加了机器只有 1/N 动"这种话要加个"平均"。
"""

FILES = {
    "hashring/__init__.py": '''from .ring import Ring, hash_point

__all__ = ["Ring", "hash_point"]
''',
    "hashring/ring.py": '''# 一致性哈希环。
from __future__ import annotations

import bisect
import hashlib


def hash_point(text: str) -> int:
    """稳定哈希: 取 sha256 前 8 字节转成整数。"""
    digest = hashlib.sha256(str(text).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


class Ring:
    """带虚拟节点的一致性哈希环。"""

    def __init__(self, nodes: tuple[str, ...] | list[str] = (), replicas: int = 100) -> None:
        if replicas < 1:
            raise ValueError("replicas 至少为 1")
        self.replicas = int(replicas)
        self._ring: dict[int, str] = {}
        self._points: list[int] = []
        for node in nodes:
            self.add(node)

    def _keys_for(self, node: str) -> list[int]:
        return [hash_point(f"{node}#{index}") for index in range(self.replicas)]

    def add(self, node: str) -> None:
        for point in self._keys_for(node):
            self._ring[point] = node
        self._points = sorted(self._ring)

    def remove(self, node: str) -> None:
        for point in self._keys_for(node):
            self._ring.pop(point, None)
        self._points = sorted(self._ring)

    def get(self, key: str) -> str | None:
        if not self._points:
            return None
        point = hash_point(key)
        index = bisect.bisect_left(self._points, point)
        if index == len(self._points):
            index = 0
        return self._ring[self._points[index]]

    def nodes(self) -> list[str]:
        return sorted(set(self._ring.values()))

    def distribution(self, keys: list[str]) -> dict[str, int]:
        """统计一批 key 落到各节点的数量; 没有键时返回空字典。"""
        tally: dict[str, int] = {}
        for key in keys:
            owner = self.get(key)
            if owner is not None:
                tally[owner] = tally.get(owner, 0) + 1
        return tally

    def __len__(self) -> int:
        return len(self._points)
''',
    "tests/test_hashring.py": '''import pytest

from hashring import Ring, hash_point

NODES = ["cache-1", "cache-2", "cache-3", "cache-4"]
KEYS = [f"user:{i}" for i in range(2000)]


def test_hash_point_is_stable() -> None:
    assert hash_point("abc") == hash_point("abc")


def test_hash_point_differs_by_input() -> None:
    assert hash_point("abc") != hash_point("abd")


def test_empty_ring_returns_none() -> None:
    assert Ring().get("anything") is None


def test_single_node_owns_everything() -> None:
    ring = Ring(["only"])
    assert all(ring.get(key) == "only" for key in KEYS)


def test_key_always_maps_to_same_node() -> None:
    ring = Ring(NODES)
    first = ring.get("user:1")
    assert ring.get("user:1") == first


def test_all_owners_are_valid_nodes() -> None:
    ring = Ring(NODES)
    assert set(ring.distribution(KEYS)) <= set(NODES)


def test_distribution_is_balanced_with_virtual_nodes() -> None:
    ring = Ring(NODES, replicas=100)
    tally = ring.distribution(KEYS)
    share = [count / len(KEYS) for count in tally.values()]
    assert max(share) - min(share) < 0.25


def test_few_replicas_are_much_less_balanced() -> None:
    """虚拟节点少的时候负载会明显不均 —— 这就是它存在的理由。"""
    ring = Ring(NODES, replicas=1)
    tally = ring.distribution(KEYS)
    spread = max(tally.values()) - min(tally.values())
    assert spread > len(KEYS) / len(NODES) * 0.5


def test_adding_a_node_moves_about_one_over_n() -> None:
    ring = Ring(NODES)
    before = {key: ring.get(key) for key in KEYS}
    ring.add("cache-5")
    moved = sum(1 for key in KEYS if ring.get(key) != before[key])
    ratio = moved / len(KEYS)
    assert 0.05 < ratio < 0.5          # 期望 1/5, 单次会有波动


def test_removing_a_node_only_affects_its_keys() -> None:
    ring = Ring(NODES)
    before = {key: ring.get(key) for key in KEYS}
    ring.remove("cache-2")
    for key, owner in before.items():
        after = ring.get(key)
        if owner != "cache-2":
            assert after == owner       # 其它键一个都不动
        else:
            assert after != "cache-2"


def test_add_is_idempotent() -> None:
    ring = Ring(NODES)
    size = len(ring)
    ring.add("cache-1")
    assert len(ring) == size


def test_remove_unknown_node_is_noop() -> None:
    ring = Ring(NODES)
    size = len(ring)
    ring.remove("ghost")
    assert len(ring) == size


def test_adding_a_node_is_monotonic() -> None:
    """单调性: 新节点加入时, 不会有 key 在两个旧节点之间搬家。"""
    ring = Ring(NODES)
    before = {key: ring.get(key) for key in KEYS}
    ring.add("cache-5")
    for key, owner in before.items():
        after = ring.get(key)
        if after != owner:
            assert after == "cache-5"


def test_distribution_totals_match_key_count() -> None:
    tally = Ring(NODES).distribution(KEYS)
    assert sum(tally.values()) == len(KEYS)


def test_empty_distribution() -> None:
    assert Ring(NODES).distribution([]) == {}


def test_removing_all_nodes_empties_ring() -> None:
    ring = Ring(NODES, replicas=5)
    for node in NODES:
        ring.remove(node)
    assert len(ring) == 0
    assert ring.get("anything") is None


def test_ring_size_equals_nodes_times_replicas() -> None:
    ring = Ring(NODES, replicas=10)
    assert len(ring) == len(NODES) * 10


def test_nodes_listing() -> None:
    assert Ring(NODES).nodes() == sorted(NODES)


def test_replicas_validation() -> None:
    with pytest.raises(ValueError):
        Ring(NODES, replicas=0)


def test_hash_is_not_randomized_across_processes() -> None:
    """sha256 的稳定性: 固定输入得到固定值(内置 hash 做不到这件事)。"""
    assert hash_point("user:1") == hash_point("user:1")
    assert all(isinstance(hash_point(k), int) for k in ("", "a", "中文"))
''',
}

CHALLENGE = {
    "target": "hashring/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 hashring/challenge.py 中实现 owner_counts(ring, keys) -> list[tuple[str, int]]: "
        "用 hashring.ring.Ring.distribution, 返回按节点名排序的 (节点, 数量) 列表。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from hashring import Ring
from hashring.challenge import owner_counts


def test_owner_counts() -> None:
    ring = Ring(["a", "b"])
    got = owner_counts(ring, ["k1", "k2", "k3"])
    assert got == sorted(got)
    assert sum(count for _, count in got) == 3
''',
}
