import base64

from b64x import encode, encode_urlsafe


def test_encode_matches_stdlib() -> None:
    assert encode(b"hello") == base64.b64encode(b"hello").decode()


def test_known_vectors() -> None:
    assert encode(b"") == ""
    assert encode(b"f") == "Zg=="
    assert encode(b"fo") == "Zm8="
    assert encode(b"foo") == "Zm9v"


def test_encode_bytes_with_non_ascii() -> None:
    assert encode("中文".encode("utf-8")) == base64.b64encode("中文".encode()).decode()


def test_urlsafe_uses_dash_and_underscore() -> None:
    raw = b"\xfb\xff\xfe"
    encoded = encode_urlsafe(raw)
    assert "-" in encoded or "_" in encoded
    assert "+" not in encoded and "/" not in encoded


def test_urlsafe_has_no_padding() -> None:
    assert encode_urlsafe(b"f") == "Zg"
    assert "=" not in encode_urlsafe(b"foob")


def test_standard_and_urlsafe_differ_only_in_alphabet() -> None:
    raw = bytes(range(256))
    standard = encode(raw).rstrip("=")
    urlsafe = encode_urlsafe(raw)
    assert standard.replace("+", "-").replace("/", "_") == urlsafe


def test_encode_rejects_str() -> None:
    try:
        encode("text")      # type: ignore[arg-type]
    except TypeError:
        return
    raise AssertionError("str 应当被拒绝")
