import pytest

from magic import sniff

VECTORS = [
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * 8, "image/png"),
    (b"\xff\xd8\xff\xe0" + b"\x00" * 8, "image/jpeg"),
    (b"GIF87a" + b"\x00" * 8, "image/gif"),
    (b"GIF89a" + b"\x00" * 8, "image/gif"),
    (b"%PDF-1.7\n", "application/pdf"),
    (b"PK\x03\x04" + b"\x00" * 8, "application/zip"),
    (b"\x1f\x8b\x08\x00", "application/gzip"),
    (b"BZh9\x00\x00", "application/x-bzip2"),
    (b"\xfd7zXZ\x00\x00", "application/x-xz"),
    (b"7z\xbc\xaf\x27\x1c\x00", "application/x-7z-compressed"),
    (b"Rar!\x1a\x07\x00", "application/vnd.rar"),
    (b"\x7fELF\x02\x01", "application/x-executable"),
    (b"SQLite format 3\x00", "application/vnd.sqlite3"),
    (b"OggS\x00\x02", "audio/ogg"),
    (b"fLaC\x00\x00", "audio/flac"),
    (b"\x00asm\x01\x00", "application/wasm"),
]


@pytest.mark.parametrize("head,mime", VECTORS)
def test_signature_table(head: bytes, mime: str) -> None:
    assert sniff(head) == mime


def test_riff_webp() -> None:
    assert sniff(b"RIFF\x20\x00\x00\x00WEBPVP8 ") == "image/webp"


def test_riff_wave() -> None:
    assert sniff(b"RIFF\x20\x00\x00\x00WAVEfmt ") == "audio/wav"


def test_riff_avi() -> None:
    assert sniff(b"RIFF\x20\x00\x00\x00AVI LIST") == "video/x-msvideo"


def test_riff_without_form_is_unknown() -> None:
    assert sniff(b"RIFF\x00\x00\x00\x00JUNK") is None


def test_riff_too_short() -> None:
    assert sniff(b"RIFF") is None


def test_unknown_data_returns_none() -> None:
    assert sniff(b"hello, world") is None


def test_empty_input() -> None:
    assert sniff(b"") is None


def test_mz_weak_signature() -> None:
    assert sniff(b"MZ\x90\x00") == "application/vnd.microsoft.portable-executable"


def test_only_prefix_matters() -> None:
    assert sniff(b"%PDF-" + b"garbage" * 100) == "application/pdf"
