# 编号轮转: .1 最新, 数字越大越旧。
from __future__ import annotations

import re
import shutil
from pathlib import Path

_INDEXED = re.compile(r"^(?P<base>.+)\.(?P<index>\d+)$")


def parse_indexed(name: str) -> tuple[str, int] | None:
    """把 app.log.3 拆成 ("app.log", 3); 不带编号或前导零时返回 None。"""
    match = _INDEXED.match(name)
    if not match:
        return None
    raw_index = match.group("index")
    if len(raw_index) > 1 and raw_index.startswith("0"):
        return None          # 0007 与 7 会撞号, 直接不认
    return match.group("base"), int(raw_index)


def list_rotated(directory: str | Path, base: str) -> list[tuple[int, Path]]:
    """列出某个日志的既有归档, 按编号升序。"""
    folder = Path(directory)
    found: list[tuple[int, Path]] = []
    for item in folder.iterdir():
        parsed = parse_indexed(item.name)
        if parsed and parsed[0] == base and item.is_file():
            found.append((parsed[1], item))
    return sorted(found)


def plan_rotation(path: str | Path, keep: int) -> list[str]:
    """只算会做什么, 不动文件。"""
    if keep < 1:
        raise ValueError("keep 至少为 1")
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(str(path))

    actions: list[str] = []
    existing = list_rotated(target.parent, target.name)
    for index, item in existing:
        if index >= keep:
            actions.append("删除 " + item.name)
    for index, item in sorted(existing, key=lambda pair: -pair[0]):
        if 1 <= index < keep:
            actions.append(f"{item.name} -> {target.name}.{index + 1}")
    actions.append(f"{target.name} -> {target.name}.1")
    return actions


def rotate(path: str | Path, keep: int, *, copytruncate: bool = False) -> list[str]:
    """执行轮转, 返回动作说明。copytruncate 时原地截断, inode 保持不变。"""
    actions = plan_rotation(path, keep)
    target = Path(path)
    existing = list_rotated(target.parent, target.name)

    for index, item in existing:
        if index >= keep:
            item.unlink()

    for index, item in sorted(existing, key=lambda pair: -pair[0]):
        if 1 <= index < keep:
            item.rename(target.with_name(f"{target.name}.{index + 1}"))

    newest = target.with_name(f"{target.name}.1")
    if copytruncate:
        shutil.copy2(target, newest)
        with open(target, "r+b") as handle:   # 原地截断, 不重建文件
            handle.truncate(0)
    else:
        target.rename(newest)
    return actions
