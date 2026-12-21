'''原子写入与文件锁: 临时文件 + fsync + os.replace, 以及一把 O_EXCL 的锁。

灵感来源:
- atomicwrites 的说明: 临时文件必须建在与目标**同一目录**, 这样才保证在同一文件系统;
  而 rename(2) 只在同一文件系统内是原子的
  (https://sources.debian.org/data/main/p/python-atomicwrites/1.4.0-2/README.rst)
- Chromium 的构建脚本里有一句很重的话: **不要把 os.replace 换成 shutil.move** ——
  Windows 上目标已存在时, shutil.move 会退化成复制, 并发读者可能看到写了一半的文件
  (https://chromium.googlesource.com/chromium/src.git/+/HEAD/build/action_helpers.py)
- 完整的持久化序列: 写临时文件 → flush → fsync → os.replace → fsync 所在目录
  (https://pypi.org/project/durablewrite/0.2.0/)
- os.replace 的语义: 成功时是原子操作; 源和目标跨文件系统时可能失败
  (https://mail.python.org/pipermail/python-checkins/2012-January/110662.html)

为什么值得单独做一层: 状态文件、快照、索引这些都是"读方永远希望它完整"的文件。
直接 open(path, "w") 在写到一半时崩溃, 留下的是一个被截断的文件 —— 下次启动读它就会炸,
而且原内容已经没了。原子写入保证读者要么看到旧版本, 要么看到完整的新版本。
'''

SLUG = "atomicfile"
TITLE = "原子写入与文件锁"
TAGS = ["原子写", "os.replace", "fsync", "文件锁"]
PKG = "atomicfile"
SUMMARY = "临时文件 + fsync + os.replace 的原子写入, 以及基于 O_EXCL 的排他锁。"
STACK_NOTES = [
    "临时文件必须建在目标所在目录, 否则 os.replace 跨文件系统会失败且不原子",
    "失败时清理临时文件并保持原文件不动 —— 这是「原子」的另一半",
    "锁用 O_CREAT|O_EXCL 创建: 这一步由操作系统保证, 不会两个进程同时成功",
]
NOTES = """
**为什么不能直接写目标文件**: `open(path, "w")` 会先截断再写。如果写到一半进程崩了,
磁盘上留下的是一个半截文件 —— 旧的没了, 新的也不完整。原子写的做法是:
写临时文件(同目录) → flush → fsync → `os.replace(tmp, target)`。
`os.replace` 在同一文件系统内是原子重命名, 读者要么打开旧的 inode, 要么打开新的。

**三个坑**:
1. 临时文件放在 `tempfile.gettempdir()` 里 —— 跨文件系统, `os.replace` 会失败(EXDEV),
   或者退化成复制, 那就不原子了。所以必须 `dir=target.parent`。
2. 用 `shutil.move` 代替 `os.replace` —— Windows 上目标存在时会走复制路径, 同样不原子。
3. 出错后忘了删临时文件 —— 目标没坏, 但目录里留下垃圾, 下次可能被误读。

**文件锁**: 用 `os.open(path, O_CREAT | O_EXCL)` 创建锁文件, 这是内核保证的"只有一个能成功"。
它不是强制锁, 只是协作约定 —— 所有参与方都得按规矩先拿锁。
"""

FILES = {
    "atomicfile/__init__.py": '''from .atomic import LockFile, atomic_write

__all__ = ["atomic_write", "LockFile"]
''',
    "atomicfile/atomic.py": '''# 原子写入与排他锁。
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Union


def atomic_write(
    path: Union[str, Path],
    data: Union[str, bytes],
    *,
    encoding: str = "utf-8",
    fsync: bool = True,
) -> None:
    """把数据原子地写到目标路径: 同目录临时文件 -> fsync -> os.replace。"""
    target = Path(path)
    payload = data.encode(encoding) if isinstance(data, str) else bytes(data)
    parent = target.parent if str(target.parent) else Path(".")

    handle, temp_name = tempfile.mkstemp(dir=parent, prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as writer:
            writer.write(payload)
            writer.flush()
            if fsync:
                os.fsync(writer.fileno())
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


class LockFile:
    """基于 O_EXCL 的排他锁文件; 不是强制锁, 靠所有参与方守约。"""

    def __init__(self, path: Union[str, Path]) -> None:
        self.path = Path(path)
        self._held = False

    @property
    def held(self) -> bool:
        return self._held

    def acquire(self) -> bool:
        """拿到锁返回 True; 已被占用返回 False(不抛异常)。"""
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        try:
            os.write(descriptor, str(os.getpid()).encode("utf-8"))
        finally:
            os.close(descriptor)
        self._held = True
        return True

    def release(self) -> None:
        if not self._held:
            return
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        self._held = False

    def __enter__(self) -> "LockFile":
        if not self.acquire():
            raise RuntimeError("锁已被占用: " + str(self.path))
        return self

    def __exit__(self, *exc_info: object) -> bool:
        self.release()
        return False
''',
    "tests/test_atomic.py": '''import os
from pathlib import Path

import pytest

from atomicfile import atomic_write


def test_writes_bytes(tmp_path: Path) -> None:
    target = tmp_path / "a.bin"
    atomic_write(target, b"\\x00\\x01")
    assert target.read_bytes() == b"\\x00\\x01"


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
''',
    "tests/test_lock.py": '''from pathlib import Path

import pytest

from atomicfile import LockFile


def test_acquire_creates_file(tmp_path: Path) -> None:
    lock = LockFile(tmp_path / "a.lock")
    assert lock.acquire() is True
    assert (tmp_path / "a.lock").exists()
    lock.release()


def test_second_acquire_fails(tmp_path: Path) -> None:
    first = LockFile(tmp_path / "a.lock")
    second = LockFile(tmp_path / "a.lock")
    assert first.acquire() is True
    assert second.acquire() is False
    first.release()


def test_release_allows_reacquire(tmp_path: Path) -> None:
    first = LockFile(tmp_path / "a.lock")
    first.acquire()
    first.release()
    second = LockFile(tmp_path / "a.lock")
    assert second.acquire() is True
    second.release()


def test_release_is_idempotent(tmp_path: Path) -> None:
    lock = LockFile(tmp_path / "a.lock")
    lock.acquire()
    lock.release()
    lock.release()          # 再放一次不应报错


def test_release_without_acquire_does_nothing(tmp_path: Path) -> None:
    lock = LockFile(tmp_path / "a.lock")
    lock.release()
    assert not (tmp_path / "a.lock").exists()


def test_context_manager(tmp_path: Path) -> None:
    path = tmp_path / "a.lock"
    with LockFile(path) as lock:
        assert lock.held is True
        assert path.exists()
    assert not path.exists()
    assert lock.held is False


def test_context_manager_raises_when_busy(tmp_path: Path) -> None:
    path = tmp_path / "a.lock"
    holder = LockFile(path)
    holder.acquire()
    try:
        with pytest.raises(RuntimeError):
            with LockFile(path):
                pass
    finally:
        holder.release()


def test_lock_writes_pid(tmp_path: Path) -> None:
    import os

    path = tmp_path / "a.lock"
    lock = LockFile(path)
    lock.acquire()
    try:
        assert path.read_text(encoding="utf-8") == str(os.getpid())
    finally:
        lock.release()


def test_held_flag(tmp_path: Path) -> None:
    lock = LockFile(tmp_path / "a.lock")
    assert lock.held is False
    lock.acquire()
    assert lock.held is True
    lock.release()
    assert lock.held is False


def test_two_different_locks_do_not_conflict(tmp_path: Path) -> None:
    a = LockFile(tmp_path / "a.lock")
    b = LockFile(tmp_path / "b.lock")
    assert a.acquire() is True
    assert b.acquire() is True
    a.release()
    b.release()
''',
}

CHALLENGE = {
    "target": "atomicfile/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 atomicfile/challenge.py 中实现 save_json(path, obj) -> None: "
        "用 json.dumps + atomicfile.atomic.atomic_write 原子地写 JSON(ensure_ascii=False, sort_keys=True)。"
        "不得修改其他模块。"
    ),
    "tests_content": '''import json
from pathlib import Path

from atomicfile.challenge import save_json


def test_save_json(tmp_path: Path) -> None:
    target = tmp_path / "s.json"
    save_json(target, {"b": 1, "a": "中文"})
    assert json.loads(target.read_text(encoding="utf-8")) == {"b": 1, "a": "中文"}
''',
}
