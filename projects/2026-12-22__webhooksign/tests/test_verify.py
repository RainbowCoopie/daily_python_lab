import time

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
