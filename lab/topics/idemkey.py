'''幂等键存储: 三态 + 租约 + 载荷指纹, 让"重试"和"重复提交"分得开。

灵感来源:
- idemkit 规范里最要紧的一句: **键是状态机, 不是缓存里的存在标记**。没有显式的"进行中"状态,
  两个并发的重复请求会同时看到"不存在", 然后同时执行副作用 —— 这正是幂等键要防的事
  (https://raw.githubusercontent.com/idemkit/idemkit/spec/idemkit-unified-spec.md)
- 同一份规范还禁止"认领记录 + 结果记录"两键布局, 因为它会开出一个"读到中间态"的窗口;
  一个键必须对应单条记录, 并且认领必须是原子的
- dotnet-idempotency 的状态机图: 不存在 → 处理中 → 完成/失败, 租约过期可被回收, 失败可重新认领
  (https://github.com/ericksonlopezf/dotnet-idempotency/blob/v1.0.0/docs/state-machine.md)
- 指纹的口径: 方法 + 规范化路径 + 排序后的查询参数 + 请求体的 SHA-256; 指纹不匹配的判定
  优先级高于"正在处理中", 因为前者说明客户端拿同一个键换了另一件事, 必须立刻报错
  (https://www.npmjs.com/package/@nestarc/idempotency)

为什么值得单独做一层: 幂等键最常见的错误实现是"用一张表记 key, 存在就跳过"。
这种写法在两个请求真并发时会双双通过, 于是重复下单。本模块把 CLAIMED 这个中间态显式建模,
并给每个认领一个租约 —— 进程崩了租约到期, 后来者可以接手, 而不是永远卡住。
'''

SLUG = "idemkey"
TITLE = "幂等键状态机"
TAGS = ["幂等键", "三态与租约", "载荷指纹", "重复提交"]
PKG = "idemkey"
SUMMARY = "幂等键的单条记录状态机: 处理中/完成/失败三态 + 租约回收 + 载荷指纹校验, 挡住并发重复。"
STACK_NOTES = [
    "认领是原子动作: 要么拿到, 要么得到明确原因(处理中/可重放/指纹不符)",
    "指纹不匹配优先级最高 —— 同一个键换了另一件事必须立刻报错, 而不是等它跑完",
    "租约到期可以回收, 进程崩溃不会让这个键永远卡在「处理中」",
]
NOTES = """
状态机只有三态, 但每个转换都有用:

```
不存在 --认领--> 处理中 --成功--> 完成 --(完成 TTL)--> 不存在
                   |                    \\
                   +--失败--> 失败 --重新认领--> 处理中
                   |
                   +--(租约到期)--> 可被回收 --> 处理中
```

几个刻意的决定:

1. **指纹优先**。同一个键带着不同载荷再进来, 不管当时是"处理中"还是"已完成", 一律报
   `payload_mismatch`。如果先看状态再看指纹, 就会把一个明确的客户端错误伪装成"稍后重试"。
2. **完成态也有 TTL**。Stripe 保留 24 小时, 之后同键视为新请求。没有这个, 存储会无限增长。
3. **失败会释放键**。失败不缓存结果, 允许用同一个键重试 —— 否则一次瞬时故障就把这个键废了。
4. **指纹用稳定序列化**。`json.dumps(..., sort_keys=True)` 保证字段顺序不同但语义相同的载荷
   得到同一个指纹, 否则客户端改一下字段顺序就会误报冲突。
"""

FILES = {
    "idemkey/__init__.py": '''from .fingerprint import canonical_json, fingerprint
from .store import CLAIMED, COMPLETED, FAILED, Claim, Record, Store

__all__ = [
    "canonical_json",
    "fingerprint",
    "CLAIMED",
    "COMPLETED",
    "FAILED",
    "Record",
    "Claim",
    "Store",
]
''',
    "idemkey/fingerprint.py": '''# 载荷指纹: 稳定序列化后再哈希。
from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(payload: Any) -> str:
    """按键排序、无多余空白的序列化 —— 字段顺序不同但语义相同应得到同一串。"""
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def fingerprint(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
''',
    "idemkey/store.py": '''# 幂等键状态机: 不存在 / 处理中 / 完成 / 失败。
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .fingerprint import fingerprint

CLAIMED = "claimed"
COMPLETED = "completed"
FAILED = "failed"

DEFAULT_TTL = 86400.0
DEFAULT_LEASE = 30.0

REASON_NEW = "new"
REASON_IN_PROGRESS = "in_progress"
REASON_REPLAY = "replay"
REASON_MISMATCH = "payload_mismatch"
REASON_RECLAIMED = "reclaimed"


@dataclass
class Record:
    key: str
    fingerprint: str
    state: str = CLAIMED
    lease_until: float = 0.0
    finished_at: float | None = None
    result: Any = None


@dataclass(frozen=True)
class Claim:
    acquired: bool
    state: str
    reason: str
    record: Record

    @property
    def replay_result(self) -> Any:
        """只有"完成且指纹相同"的重复请求才拿得到缓存结果。"""
        return self.record.result if self.reason == REASON_REPLAY else None


class Store:
    """内存版幂等键存储。真实后端用 SET NX / INSERT ON CONFLICT 实现同样的语义。"""

    def __init__(self, ttl: float = DEFAULT_TTL, lease: float = DEFAULT_LEASE) -> None:
        if ttl <= 0:
            raise ValueError("ttl 必须为正")
        if lease <= 0:
            raise ValueError("lease 必须为正")
        self.ttl = float(ttl)
        self.lease = float(lease)
        self._records: dict[str, Record] = {}

    def get(self, key: str) -> Record | None:
        return self._records.get(key)

    def claim(self, key: str, payload: Any, now: float) -> Claim:
        stamp = fingerprint(payload)
        record = self._records.get(key)

        if record is not None:
            # 指纹优先: 同一个键换了另一件事, 不管当前什么状态都直接拒
            if record.fingerprint != stamp:
                return Claim(False, record.state, REASON_MISMATCH, record)

            if record.state == COMPLETED:
                if record.finished_at is not None and now - record.finished_at < self.ttl:
                    return Claim(False, COMPLETED, REASON_REPLAY, record)
                # 完成态过期, 视为新请求
            elif record.state == CLAIMED and now < record.lease_until:
                return Claim(False, CLAIMED, REASON_IN_PROGRESS, record)

        reclaimed = record is not None and record.state != COMPLETED
        fresh = Record(key=key, fingerprint=stamp, state=CLAIMED, lease_until=now + self.lease)
        self._records[key] = fresh
        # 过期完成态被覆盖属于"新请求", 处理中/失败被覆盖才算回收
        reason = REASON_RECLAIMED if reclaimed else REASON_NEW
        return Claim(True, CLAIMED, reason, fresh)

    def complete(self, key: str, result: Any, now: float) -> None:
        record = self._records.get(key)
        if record is None or record.state != CLAIMED:
            raise KeyError("没有可完成的处理中记录: " + repr(key))
        record.state = COMPLETED
        record.result = result
        record.finished_at = now

    def fail(self, key: str) -> None:
        record = self._records.get(key)
        if record is None or record.state != CLAIMED:
            raise KeyError("没有可标记失败的处理中记录: " + repr(key))
        record.state = FAILED

    def purge(self, now: float) -> int:
        """清掉超过完成 TTL 的记录, 返回清理数量。"""
        expired = [
            key
            for key, record in self._records.items()
            if record.state == COMPLETED
            and record.finished_at is not None
            and now - record.finished_at >= self.ttl
        ]
        for key in expired:
            del self._records[key]
        return len(expired)
''',
    "tests/test_fingerprint.py": '''from idemkey import canonical_json, fingerprint


def test_canonical_json_sorts_keys() -> None:
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'


def test_canonical_json_is_compact() -> None:
    assert canonical_json({"a": [1, 2]}) == '{"a":[1,2]}'


def test_fingerprint_ignores_key_order() -> None:
    assert fingerprint({"a": 1, "b": 2}) == fingerprint({"b": 2, "a": 1})


def test_fingerprint_ignores_nested_key_order() -> None:
    assert fingerprint({"x": {"a": 1, "b": 2}}) == fingerprint({"x": {"b": 2, "a": 1}})


def test_fingerprint_differs_on_value_change() -> None:
    assert fingerprint({"amount": 100}) != fingerprint({"amount": 101})


def test_fingerprint_differs_on_type_change() -> None:
    assert fingerprint({"amount": 100}) != fingerprint({"amount": "100"})


def test_fingerprint_is_stable() -> None:
    payload = {"order": 42, "items": ["a", "b"]}
    assert fingerprint(payload) == fingerprint(payload)


def test_fingerprint_handles_cjk() -> None:
    assert fingerprint({"备注": "对账"}) == fingerprint({"备注": "对账"})
''',
    "tests/test_store.py": '''import pytest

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
''',
}

CHALLENGE = {
    "target": "idemkey/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 idemkey/challenge.py 中实现 describe(claim) -> str: "
        "把 idemkey.store.Claim 翻译成一句人话, 例如 "
        "'新请求, 已获得认领' / '重复请求, 正在处理中' / '重复请求, 返回已缓存结果' / '载荷与首次请求不一致'。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from idemkey import Store
from idemkey.challenge import describe


def test_new() -> None:
    store = Store()
    assert describe(store.claim("k", {}, now=0)) == "新请求, 已获得认领"


def test_in_progress() -> None:
    store = Store()
    store.claim("k", {}, now=0)
    assert describe(store.claim("k", {}, now=1)) == "重复请求, 正在处理中"


def test_mismatch() -> None:
    store = Store()
    store.claim("k", {"a": 1}, now=0)
    assert describe(store.claim("k", {"a": 2}, now=1)) == "载荷与首次请求不一致"
''',
}
