import pytest

from idemkey import CLAIMED, COMPLETED, FAILED, Store


def test_first_claim_acquires() -> None:
    store = Store()
    claim = store.claim("k1", {"amount": 100}, now=0)
    assert claim.acquired is True
    assert claim.reason == "new"
    assert claim.state == CLAIMED


def test_concurrent_duplicate_is_rejected() -> None:
    """关键场景: 两个并发请求都带同一个键, 第二个必须拿到"处理中", 而不是也去执行。"""
    store = Store()
    store.claim("k1", {"amount": 100}, now=0)
    second = store.claim("k1", {"amount": 100}, now=1)
    assert second.acquired is False
    assert second.reason == "in_progress"


def test_completed_replays_cached_result() -> None:
    store = Store()
    store.claim("k1", {"amount": 100}, now=0)
    store.complete("k1", {"id": "order-1"}, now=2)
    replay = store.claim("k1", {"amount": 100}, now=3)
    assert replay.acquired is False
    assert replay.reason == "replay"
    assert replay.replay_result == {"id": "order-1"}


def test_same_key_different_payload_is_mismatch() -> None:
    store = Store()
    store.claim("k1", {"amount": 100}, now=0)
    clash = store.claim("k1", {"amount": 999}, now=1)
    assert clash.acquired is False
    assert clash.reason == "payload_mismatch"


def test_mismatch_beats_in_progress() -> None:
    """指纹不符的优先级高于"处理中": 客户端换了另一件事, 应该立刻报错而不是等它跑完。"""
    store = Store()
    store.claim("k1", {"amount": 100}, now=0)
    clash = store.claim("k1", {"amount": 999}, now=0.1)
    assert clash.reason == "payload_mismatch"


def test_mismatch_after_completion() -> None:
    store = Store()
    store.claim("k1", {"amount": 100}, now=0)
    store.complete("k1", {"id": "x"}, now=1)
    clash = store.claim("k1", {"amount": 999}, now=2)
    assert clash.reason == "payload_mismatch"


def test_lease_expiry_allows_reclaim() -> None:
    """进程崩了之后租约到期, 后来者能接手, 而不是永远卡在处理中。"""
    store = Store(lease=30)
    store.claim("k1", {"amount": 100}, now=0)
    assert store.claim("k1", {"amount": 100}, now=29).acquired is False
    reclaimed = store.claim("k1", {"amount": 100}, now=31)
    assert reclaimed.acquired is True
    assert reclaimed.reason == "reclaimed"


def test_failure_releases_the_key() -> None:
    store = Store()
    store.claim("k1", {"amount": 100}, now=0)
    store.fail("k1")
    assert store.get("k1").state == FAILED
    retry = store.claim("k1", {"amount": 100}, now=1)
    assert retry.acquired is True
    assert retry.reason == "reclaimed"


def test_completed_expires_after_ttl() -> None:
    store = Store(ttl=100)
    store.claim("k1", {"amount": 100}, now=0)
    store.complete("k1", {"id": "x"}, now=0)
    assert store.claim("k1", {"amount": 100}, now=99).reason == "replay"
    fresh = store.claim("k1", {"amount": 100}, now=100)
    assert fresh.acquired is True


def test_complete_requires_in_progress_record() -> None:
    store = Store()
    with pytest.raises(KeyError):
        store.complete("missing", {}, now=0)


def test_fail_requires_in_progress_record() -> None:
    store = Store()
    with pytest.raises(KeyError):
        store.fail("missing")


def test_cannot_complete_twice() -> None:
    store = Store()
    store.claim("k1", {}, now=0)
    store.complete("k1", {"id": 1}, now=1)
    with pytest.raises(KeyError):
        store.complete("k1", {"id": 2}, now=2)


def test_purge_expired_records() -> None:
    store = Store(ttl=10)
    store.claim("a", {}, now=0)
    store.complete("a", {"id": 1}, now=0)
    store.claim("b", {}, now=0)
    assert store.purge(now=11) == 1
    assert store.get("a") is None
    assert store.get("b") is not None


def test_different_keys_are_independent() -> None:
    store = Store()
    assert store.claim("a", {"n": 1}, now=0).acquired is True
    assert store.claim("b", {"n": 1}, now=0).acquired is True


def test_record_state_transitions() -> None:
    store = Store()
    store.claim("k", {}, now=0)
    assert store.get("k").state == CLAIMED
    store.complete("k", {"ok": True}, now=1)
    assert store.get("k").state == COMPLETED
    assert store.get("k").result == {"ok": True}


def test_validation() -> None:
    with pytest.raises(ValueError):
        Store(ttl=0)
    with pytest.raises(ValueError):
        Store(lease=-1)
