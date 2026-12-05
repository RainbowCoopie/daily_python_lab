import pytest

from paging import decode_cursor, encode_cursor


def test_roundtrip() -> None:
    payload = {"after": 42, "note": "对账"}
    assert decode_cursor(encode_cursor(payload)) == payload


def test_cursor_is_url_safe_and_unpadded() -> None:
    token = encode_cursor({"after": "a/b+c"})
    assert "=" not in token
    assert "+" not in token and "/" not in token


def test_decode_rejects_padding() -> None:
    """同一个游标只允许一种拼法: 带填充的直接拒绝。"""
    token = encode_cursor({"after": 1})
    with pytest.raises(ValueError):
        decode_cursor(token + "=")


def test_decode_rejects_standard_base64_chars() -> None:
    with pytest.raises(ValueError):
        decode_cursor("abc+def")


def test_decode_rejects_empty() -> None:
    with pytest.raises(ValueError):
        decode_cursor("")


def test_decode_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        decode_cursor("!!!not-base64!!!")


def test_cursor_is_deterministic() -> None:
    assert encode_cursor({"b": 2, "a": 1}) == encode_cursor({"a": 1, "b": 2})
