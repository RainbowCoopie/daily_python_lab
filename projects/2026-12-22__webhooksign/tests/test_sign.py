import hashlib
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
