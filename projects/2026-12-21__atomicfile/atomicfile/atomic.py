# 原子写入与排他锁。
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
