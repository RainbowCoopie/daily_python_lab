import pytest

from b64x import Base64Error, decode, decode_urlsafe, encode, encode_urlsafe, is_canonical


def test_roundtrip_standard() -> None:
    for raw in (b"", b"f", b"fo", b"foo", b"hello world", bytes(range(256))):
        assert decode(encode(raw)) == raw


def test_roundtrip_urlsafe() -> None:
    raw = b"\xfb\xff\xfe\x00"
    assert decode_urlsafe(encode_urlsafe(raw)) == raw


def test_decode_accepts_unpadded() -> None:
    assert decode("Zg") == b"f"
    assert decode("Zm8") == b"fo"


def test_decode_accepts_padded() -> None:
    assert decode("Zg==") == b"f"


def test_decode_rejects_nonzero_pad_bits() -> None:
    """AB== 与 AA== 解出同一字节, 但填充位非零 —— 必须拒绝。"""
    assert decode("AA==") == b"\x00"
    with pytest.raises(Base64Error):
        decode("AB==")


def test_decode_rejects_noncanonical_three_char_tail() -> None:
    assert decode("AAA=") == b"\x00\x00"
    with pytest.raises(Base64Error):
        decode("AAB=")


def test_decode_rejects_bad_padding_form() -> None:
    with pytest.raises(Base64Error):
        decode("Zg=")


def test_decode_rejects_invalid_characters() -> None:
    with pytest.raises(Base64Error):
        decode("!!!!")


def test_decode_rejects_impossible_length() -> None:
    with pytest.raises(Base64Error):
        decode("A")


def test_standard_decode_rejects_urlsafe_chars() -> None:
    with pytest.raises(Base64Error):
        decode("ab-_")


def test_urlsafe_decode_rejects_standard_chars() -> None:
    with pytest.raises(Base64Error):
        decode_urlsafe("ab+/")


def test_decode_urlsafe_accepts_padded_and_unpadded() -> None:
    raw = b"\xfb\xff"
    padded = encode_urlsafe(raw) + "="
    assert decode_urlsafe(encode_urlsafe(raw)) == raw
    assert decode_urlsafe(padded) == raw


def test_is_canonical() -> None:
    assert is_canonical("AA==") is True
    assert is_canonical("AA") is True
    assert is_canonical("AB==") is False
    assert is_canonical("not base64", urlsafe=False) is False


def test_is_canonical_urlsafe() -> None:
    assert is_canonical("-_8", urlsafe=True) is True
    assert is_canonical("-_8", urlsafe=False) is False


def test_empty_roundtrip() -> None:
    assert encode(b"") == ""
    assert decode("") == b""
    assert encode_urlsafe(b"") == ""
    assert decode_urlsafe("") == b""


def test_whitespace_is_stripped() -> None:
    assert decode("  Zg==  ") == b"f"


def test_two_byte_tail_padding() -> None:
    assert decode("Zm8=") == b"fo"
    assert decode("Zm8") == b"fo"
    with pytest.raises(Base64Error):
        decode("Zm9=")
