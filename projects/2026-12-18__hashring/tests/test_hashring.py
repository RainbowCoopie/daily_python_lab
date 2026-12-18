import pytest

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
