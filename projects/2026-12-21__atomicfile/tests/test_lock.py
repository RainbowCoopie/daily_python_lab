from pathlib import Path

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
