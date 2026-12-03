# 幂等键状态机: 不存在 / 处理中 / 完成 / 失败。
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
