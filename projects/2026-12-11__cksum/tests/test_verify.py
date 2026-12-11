from pathlib import Path

import pytest

from cksum import digest_file, format_line, parse_manifest, verify


def test_skips_blank_and_comment_lines() -> None:
    text = "# 这是注释\n\n" + "a" * 64 + "  a.txt\n"
    assert len(parse_manifest(text)) == 1


def test_parse_multiple_entries() -> None:
    text = "a" * 64 + "  a.txt\n" + "b" * 64 + "  b.txt\n"
    assert [entry.path for entry in parse_manifest(text)] == ["a.txt", "b.txt"]


def test_verify_ok(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_text("hello", encoding="utf-8")
    manifest = format_line(digest_file(target), "a.txt")
    assert verify(manifest, tmp_path) == [{"path": "a.txt", "status": "ok"}]


def test_verify_mismatch(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_text("hello", encoding="utf-8")
    manifest = format_line("b" * 64, "a.txt")
    assert verify(manifest, tmp_path)[0]["status"] == "mismatch"


def test_verify_missing(tmp_path: Path) -> None:
    manifest = format_line("c" * 64, "ghost.txt")
    assert verify(manifest, tmp_path)[0]["status"] == "missing"


def test_digest_file_matches_hashlib(tmp_path: Path) -> None:
    import hashlib

    target = tmp_path / "a.bin"
    payload = bytes(range(256)) * 10
    target.write_bytes(payload)
    assert digest_file(target) == hashlib.sha256(payload).hexdigest()


def test_verify_roundtrip_with_odd_name(tmp_path: Path) -> None:
    """带空格的文件名也要能原样校验通过。"""
    target = tmp_path / "带 空格 的名字.txt"
    target.write_text("x", encoding="utf-8")
    manifest = format_line(digest_file(target), target.name)
    assert verify(manifest, tmp_path)[0]["status"] == "ok"
