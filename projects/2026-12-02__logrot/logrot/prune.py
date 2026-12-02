# 按天/按时长清理归档。
from __future__ import annotations

from pathlib import Path
from typing import Iterable

SECONDS_PER_DAY = 86400


def prune_by_age(
    files: Iterable[str | Path],
    keep_days: float,
    now: float,
) -> list[Path]:
    """删掉修改时间早于 now - keep_days 的文件, 返回被删列表。"""
    if keep_days < 0:
        raise ValueError("keep_days 不能为负")
    cutoff = now - keep_days * SECONDS_PER_DAY
    removed: list[Path] = []
    for item in files:
        path = Path(item)
        if not path.is_file():
            continue
        if path.stat().st_mtime < cutoff:
            path.unlink()
            removed.append(path)
    return removed
