import os
from pathlib import Path

import pytest

from atomicfile import atomic_write


def test_writes_bytes(tmp_path: Path) -> None:
    target = tmp_path / "a.bin"
    atomic_write(target, b"\x00\x01")
    assert target.read_bytes() == b"\x00\x01"


def test_writes_text(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    atomic_write(target, "对账完成")
    assert target.read_text(encoding="utf-8") == "对账完成"


def test_overwrites_existing(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_text("old", encoding="utf-8")
    atomic_write(target, "new")
    assert target.read_text(encoding="utf-8") == "new"


def test_no_temp_files_left(tmp_path: Path) -> None:
    atomic_write(tmp_path / "a.txt", "x")
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]


def test_temp_file_is_in_target_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """临时文件必须和目标同目录 —— 否则跨文件系统 replace 不原子。"""
    seen: list[tuple[str, str]] = []
    real_replace = os.replace

    def spy(src: str, dst: str) -> None:
        seen.append((str(src), str(dst)))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    target = tmp_path / "sub"
    target.mkdir()
    atomic_write(target / "a.txt", "x")
    source, destination = seen[0]
    assert Path(source).parent == target
    assert Path(destination) == target / "a.txt"


def test_failure_during_replace_keeps_old_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """写到一半失败: 原文件必须原封不动, 临时文件要清理掉。"""
    target = tmp_path / "a.txt"
    target.write_text("old", encoding="utf-8")

    def boom(src: str, dst: str) -> None:
        raise OSError("磁盘满了")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(target, "new content")
    assert target.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]


def test_missing_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        atomic_write(tmp_path / "nope" / "a.txt", "x")


def test_fsync_can_be_disabled(tmp_path: Path) -> None:
    atomic_write(tmp_path / "a.txt", "x", fsync=False)
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "x"


def test_accepts_str_path(tmp_path: Path) -> None:
    target = str(tmp_path / "a.txt")
    atomic_write(target, "x")
    assert Path(target).read_text(encoding="utf-8") == "x"


def test_empty_content(tmp_path: Path) -> None:
    target = tmp_path / "empty.txt"
    atomic_write(target, b"")
    assert target.read_bytes() == b""


def test_fsync_failure_cleans_temp_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "a.txt"
    target.write_text("old", encoding="utf-8")

    def boom(fd: int) -> None:
        raise OSError("fsync 失败")

    monkeypatch.setattr(os, "fsync", boom)
    with pytest.raises(OSError):
        atomic_write(target, "new")
    assert target.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]


def test_large_payload_roundtrip(tmp_path: Path) -> None:
    payload = bytes(range(256)) * 4096
    target = tmp_path / "big.bin"
    atomic_write(target, payload)
    assert target.read_bytes() == payload
