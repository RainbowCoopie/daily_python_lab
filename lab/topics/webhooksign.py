'''Webhook 签名校验: HMAC-SHA256 覆盖 "时间戳.原始body", 常量时间比较, 带重放容差。

灵感来源:
- Stripe 的签名方案: 对 `str(时间戳) + "." + 原始请求体` 算 HMAC-SHA256,
  头部形如 `t=<unix>,v1=<hex>`, 密钥轮换时会有多个 v1
  (https://pypi.org/project/tai42-webhook-verifier-stripe/1.2.2/)
- 最常见的一种失败: 框架在验签之前把 body 解析成 JSON 再序列化回去 ——
  键序、空白、编码一变, 签名就对不上。必须拿**原始字节**来算
  (https://docs.stripe.com/events/manage-webhook-endpoints.md)
- OWASP 的 Webhook 备忘: 用 `hmac.compare_digest` 这类常量时间函数比较, **绝不能用 `==`**,
  否则会泄露时序信息
  (https://cheatsheetseries.owasp.org/cheatsheets/Webhook_Security_Cheat_Sheet.html)
- 重放: GitHub 的签名不包含时间戳, 只能靠 delivery UUID 去重; 而带时间戳的方案
  必须检查时间窗
  (https://github.com/Hookwarden/hookwarden/blob/main/apps/docs/src/content/docs/rules/github.mdx)

为什么值得单独做一层: 验签代码写错时**不会报错**, 只会默默返回 401 或者更糟 —— 永远通过。
而它保护的是一条真金白银的入口: 支付回调、CI 触发、消息推送。
'''

SLUG = "webhooksign"
TITLE = "Webhook 签名校验"
TAGS = ["HMAC", "webhook", "重放防护", "常量时间比较"]
PKG = "webhooksign"
SUMMARY = '对 "时间戳.原始body" 做 HMAC-SHA256; 验签含时间容差、多签名轮换、常量时间比较。'
STACK_NOTES = [
    "签名覆盖时间戳和原始 body, 中间用点号分隔 —— 和 Stripe 的做法一致",
    "比较用 hmac.compare_digest, 不用 == —— 后者泄露时序",
    "头部可以有多个 v1(密钥轮换), 任意一个匹配即通过",
]
NOTES = """
三个容易写错的点:

1. **必须对原始 body 验签**。用 `json.loads` 之后再 `json.dumps` 回去, 键序或空白一变就对不上。
   本模块接受 bytes 或 str, 不做任何解析 —— 验签是"拿到字节就立刻做"的事。
2. **时间戳也是被签名的**。攻击者改不了签名覆盖的时间戳, 所以只能原样重放旧请求;
   这时容差窗口负责挡住: `|now - t| > tolerance` 直接拒绝。
   边界取 `>`: 正好等于 tolerance 仍然接受。
3. **比较用常量时间**。`==` 在第一个不同字节就返回, 理论上能让攻击者逐字节猜出签名。
   `hmac.compare_digest` 不会。多签名轮换时也对每个候选都做常量时间比较。

还有一个不在本模块范围内的点: 如果对方签名不包含时间戳(比如 GitHub), 重放防护要靠
delivery id 去重 —— 签名本身挡不住重放。
"""

FILES = {
    "webhooksign/__init__.py": '''from .verify import DEFAULT_TOLERANCE, build_header, parse_header, sign, verify

__all__ = ["DEFAULT_TOLERANCE", "sign", "build_header", "parse_header", "verify"]
''',
    "webhooksign/verify.py": '''# Webhook 签名: HMAC-SHA256 / 时间戳 / 常量时间比较。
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
''',
    "tests/test_sign.py": '''import hashlib
import hmac

from webhooksign import build_header, parse_header, sign

SECRET = "whsec_test"
BODY = b'{"id":"evt_1","amount":100}'


def test_sign_matches_manual_hmac() -> None:
    expected = hmac.new(SECRET.encode(), b"1700000000." + BODY, hashlib.sha256).hexdigest()
    assert sign(SECRET, 1700000000, BODY) == expected


def test_signature_is_64_hex_chars() -> None:
    signature = sign(SECRET, 1, BODY)
    assert len(signature) == 64
    assert all(ch in "0123456789abcdef" for ch in signature)


def test_sign_is_deterministic() -> None:
    assert sign(SECRET, 1, BODY) == sign(SECRET, 1, BODY)


def test_timestamp_changes_signature() -> None:
    assert sign(SECRET, 1, BODY) != sign(SECRET, 2, BODY)


def test_body_changes_signature() -> None:
    assert sign(SECRET, 1, BODY) != sign(SECRET, 1, BODY + b" ")


def test_secret_changes_signature() -> None:
    assert sign("a", 1, BODY) != sign("b", 1, BODY)


def test_accepts_bytes_and_str_interchangeably() -> None:
    assert sign(SECRET.encode(), 1, BODY.decode()) == sign(SECRET, 1, BODY)


def test_header_format() -> None:
    header = build_header(SECRET, 1700000000, BODY)
    assert header == "t=1700000000,v1=" + sign(SECRET, 1700000000, BODY)


def test_parse_header() -> None:
    ts, sigs = parse_header("t=123,v1=abc")
    assert ts == "123" and sigs == ["abc"]


def test_parse_header_multiple_signatures() -> None:
    ts, sigs = parse_header("t=123,v1=abc,v1=def")
    assert sigs == ["abc", "def"]


def test_parse_header_ignores_unknown_keys() -> None:
    ts, sigs = parse_header("t=123,v0=old,v1=abc")
    assert ts == "123" and sigs == ["abc"]


def test_parse_header_without_separator() -> None:
    assert parse_header("garbage") == (None, [])
''',
    "tests/test_verify.py": '''import time

import pytest

from webhooksign import build_header, sign, verify

SECRET = "whsec_test"
BODY = b'{"id":"evt_1"}'
TS = 1_700_000_000


def _header(timestamp: int = TS, secret: str = SECRET, body: bytes = BODY) -> str:
    return build_header(secret, timestamp, body)


def test_valid_signature_passes() -> None:
    assert verify(SECRET, _header(), BODY, now=TS) is True


def test_tampered_body_fails() -> None:
    assert verify(SECRET, _header(), BODY + b" ", now=TS) is False


def test_wrong_secret_fails() -> None:
    assert verify("other", _header(), BODY, now=TS) is False


def test_stale_timestamp_rejected() -> None:
    assert verify(SECRET, _header(), BODY, now=TS + 301) is False


def test_future_timestamp_rejected() -> None:
    assert verify(SECRET, _header(), BODY, now=TS - 301) is False


def test_boundary_is_inclusive() -> None:
    assert verify(SECRET, _header(), BODY, now=TS + 300) is True
    assert verify(SECRET, _header(), BODY, now=TS + 301) is False


def test_timestamp_tampering_fails() -> None:
    """时间戳被签名覆盖: 改成别的值后签名不再匹配。"""
    header = _header().replace(f"t={TS}", f"t={TS - 5}")
    assert verify(SECRET, header, BODY, now=TS - 5) is False


def test_multiple_signatures_any_match_passes() -> None:
    """密钥轮换: 旧密钥签的 v1 还在, 新密钥的也在, 任一匹配即可。"""
    old = sign("old-secret", TS, BODY)
    new = sign("new-secret", TS, BODY)
    header = f"t={TS},v1={old},v1={new}"
    assert verify("old-secret", header, BODY, now=TS) is True
    assert verify("new-secret", header, BODY, now=TS) is True
    assert verify("third-secret", header, BODY, now=TS) is False


def test_uppercase_signature_accepted() -> None:
    header = _header().upper().replace("T=", "t=").replace("V1=", "v1=")
    assert verify(SECRET, header, BODY, now=TS) is True


@pytest.mark.parametrize("bad", ["", "t=abc,v1=xyz", "t=1234", "v1=abc", "t=1234,v1="])
def test_malformed_headers_rejected(bad: str) -> None:
    assert verify(SECRET, bad, BODY, now=TS) is False


def test_accepts_str_body() -> None:
    header = build_header(SECRET, TS, BODY.decode())
    assert verify(SECRET, header, BODY.decode(), now=TS) is True


def test_tolerance_validation() -> None:
    with pytest.raises(ValueError):
        verify(SECRET, _header(), BODY, tolerance=-1)


def test_empty_body_is_signable() -> None:
    header = build_header(SECRET, TS, b"")
    assert verify(SECRET, header, b"", now=TS) is True


def test_default_now_uses_wall_clock() -> None:
    header = build_header(SECRET, int(time.time()), BODY)
    assert verify(SECRET, header, BODY) is True
''',
}

CHALLENGE = {
    "target": "webhooksign/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 webhooksign/challenge.py 中实现 check(secret, header, body, now) -> str: "
        "用 webhooksign.verify.verify, 通过返回 'ok', 否则返回 'rejected'。不得修改其他模块。"
    ),
    "tests_content": '''from webhooksign import build_header
from webhooksign.challenge import check


def test_check() -> None:
    header = build_header("s", 100, b"x")
    assert check("s", header, b"x", now=100) == "ok"
    assert check("s", header, b"y", now=100) == "rejected"
''',
}
