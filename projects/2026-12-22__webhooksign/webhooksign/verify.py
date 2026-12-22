# Webhook 签名: HMAC-SHA256 / 时间戳 / 常量时间比较。
from __future__ import annotations

import hashlib
import hmac
import time

DEFAULT_TOLERANCE = 300


def _as_bytes(value: bytes | str) -> bytes:
    return value.encode("utf-8") if isinstance(value, str) else bytes(value)


def sign(secret: bytes | str, timestamp: int | str, body: bytes | str) -> str:
    """对 "时间戳.原始body" 算十六进制 HMAC-SHA256。"""
    message = str(timestamp).encode("ascii") + b"." + _as_bytes(body)
    return hmac.new(_as_bytes(secret), message, hashlib.sha256).hexdigest()


def build_header(secret: bytes | str, timestamp: int | str, body: bytes | str) -> str:
    """生成 `t=<时间戳>,v1=<签名>` 形式的头部。"""
    return f"t={timestamp},v1={sign(secret, timestamp, body)}"


def parse_header(header: str) -> tuple[str | None, list[str]]:
    """拆出时间戳与所有 v1 签名; 未知键忽略。"""
    timestamp: str | None = None
    signatures: list[str] = []
    for item in str(header).split(","):
        key, sep, value = item.strip().partition("=")
        if not sep:
            continue
        if key == "t":
            timestamp = value
        elif key == "v1":
            signatures.append(value)
    return timestamp, signatures


def verify(
    secret: bytes | str,
    header: str,
    body: bytes | str,
    *,
    tolerance: int = DEFAULT_TOLERANCE,
    now: float | None = None,
) -> bool:
    """验签: 时间戳在容差内且任意一个 v1 匹配即通过。"""
    if tolerance < 0:
        raise ValueError("tolerance 不能为负")
    timestamp, signatures = parse_header(header)
    if timestamp is None or not timestamp.isdigit() or not signatures:
        return False
    current = time.time() if now is None else now
    if abs(current - int(timestamp)) > tolerance:
        return False
    expected = sign(secret, timestamp, body)
    matched = False
    for candidate in signatures:
        if hmac.compare_digest(expected, candidate.lower()):
            matched = True
    return matched
