import os
import pytest

from logrot import prune_by_age

DAY = 86400


def test_deletes_only_old_files(tmp_path) -> None:
    fresh = tmp_path / "fresh.log"
    stale = tmp_path / "stale.log"
    fresh.write_text("new", encoding="utf-8")
    stale.write_text("old", encoding="utf-8")
    now = 1_800_000_000.0
    os.utime(fresh, (now - DAY, now - DAY))
    os.utime(stale, (now - 30 * DAY, now - 30 * DAY))

    removed = prune_by_age([fresh, stale], keep_days=7, now=now)
    assert removed == [stale]
    assert fresh.exists() is True
    assert stale.exists() is False


def test_missing_files_are_skipped(tmp_path) -> None:
    assert prune_by_age([tmp_path / "ghost.log"], keep_days=1, now=1_800_000_000.0) == []


def test_keep_days_validation(tmp_path) -> None:
    with pytest.raises(ValueError):
        prune_by_age([], keep_days=-1, now=0)


def test_zero_keep_days_deletes_anything_older_than_now(tmp_path) -> None:
    """时间戳有粒度: 这里是整秒取整, 所以"一秒前"不一定读得回来, 用一小时前。"""
    item = tmp_path / "a.log"
    item.write_text("x", encoding="utf-8")
    now = 1_800_000_000.0
    os.utime(item, (now - 3600, now - 3600))
    assert prune_by_age([item], keep_days=0, now=now) == [item]
