'''日志轮转与保留: 按编号滚动归档, 支持 rename 与 copytruncate 两种策略。

灵感来源:
- 一个典型事故: logrotate 默认用 rename, 把 app.log 改成 app.log.1 再建一个新的 app.log。
  但进程启动时就把文件描述符指向了旧的 inode —— 于是它继续往 app.log.1 里写,
  新建的 app.log 永远是 0 字节, "服务在跑, 日志全丢"
  (https://bbs.huaweicloud.com/blogs/491218)
- 同一根因的三种症状: 丢行、旧文件继续长大、轮转瞬间连接抖动
  (https://www.netdata.cloud/guides/apache-httpd/apache-httpd-log-rotation-copytruncate/)
- 一个实现者的判断很到位: `RotatingFileHandler` 是"明显但错误的选择", 因为它按 rename 轮转,
  只在"轮转进程是唯一写者"时才安全; 有两个写者时, 输出会无声地分到两个文件
  (https://github.com/Hecate-CTI/Hecate-Runner/blob/main/src/hecate_runner/log_rotation.py)

为什么值得单独做一层: 轮转的正确性不在"文件改名"这一步, 而在**谁还持有这个文件**。
本模块把两种策略都实现出来, 并用 inode 断言把它们的区别变成可验证的事实:
rename 之后 inode 跟着文件走了, copytruncate 之后 inode 留在原地、内容清零。
'''

SLUG = "logrot"
TITLE = "日志轮转与保留"
TAGS = ["日志轮转", "inode", "copytruncate", "运维"]
PKG = "logrot"
SUMMARY = "按编号滚动归档并清理过期: rename 与 copytruncate 两种策略, 用 inode 断言证明它们差在哪。"
STACK_NOTES = [
    "编号约定与 logrotate 一致: .1 是最新归档, 数字越大越旧",
    "copytruncate 用原地截断而不是重建文件, 所以 inode 不变 —— 这是它与 rename 的本质区别",
    "轮转计划与执行分开, plan_rotation 可以先看会做什么再动手",
]
NOTES = """
两种策略的差别, 一句话: **rename 换掉的是路径, copytruncate 换掉的是内容**。

- `rename`: `app.log` → `app.log.1`, 然后由写者(或 logrotate 的 create)新建 `app.log`。
  旧的 inode 跟着改名走了。如果某个进程一直握着旧 fd, 它会继续往 `.1` 里写,
  而新的 `app.log` 一直空着 —— 这就是"服务在跑但日志没了"的成因。
- `copytruncate`: 先把内容复制成 `.1`, 再把 `app.log` **原地**截断为 0。
  inode 没变, 握着 fd 的进程继续写同一个 inode, 于是新日志正常出现在 `app.log` 里。
  代价是复制与截断之间有个极短窗口, 窗口内写入的几行可能丢失。

选哪个取决于"你有没有办法让写者重新打开文件": 能(比如发信号让进程 reopen)就 rename,
更干净; 不能(第三方二进制、容器里的 stdio)就 copytruncate, 接受那个小窗口。

本模块只负责文件层面 —— 它不会、也无法发信号给写者。这一点在接口上体现为:
调用方拿到 `actions` 之后, 自己决定要不要在同一时刻通知写者。
"""

FILES = {
    "logrot/__init__.py": '''from .prune import prune_by_age
from .rotate import list_rotated, parse_indexed, plan_rotation, rotate

__all__ = ["parse_indexed", "list_rotated", "plan_rotation", "rotate", "prune_by_age"]
''',
    "logrot/rotate.py": '''# 编号轮转: .1 最新, 数字越大越旧。
from __future__ import annotations

import re
import shutil
from pathlib import Path

_INDEXED = re.compile(r"^(?P<base>.+)\\.(?P<index>\\d+)$")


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
''',
    "logrot/prune.py": '''# 按天/按时长清理归档。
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
''',
    "tests/test_rotate.py": '''import pytest

from logrot import list_rotated, parse_indexed, plan_rotation, rotate


def test_parse_indexed() -> None:
    assert parse_indexed("app.log.1") == ("app.log", 1)
    assert parse_indexed("app.log.12") == ("app.log", 12)


@pytest.mark.parametrize("name", ["app.log", "notes.txt", "app.log.0007", "app.log.x"])
def test_parse_indexed_rejects(name: str) -> None:
    assert parse_indexed(name) is None


def test_list_rotated_sorted(tmp_path) -> None:
    for index in (1, 3, 2):
        (tmp_path / f"app.log.{index}").write_text("x", encoding="utf-8")
    (tmp_path / "app.log").write_text("live", encoding="utf-8")
    (tmp_path / "other.log.9").write_text("x", encoding="utf-8")
    assert [index for index, _ in list_rotated(tmp_path, "app.log")] == [1, 2, 3]


def test_plan_lists_actions(tmp_path) -> None:
    (tmp_path / "app.log").write_text("live", encoding="utf-8")
    (tmp_path / "app.log.1").write_text("old", encoding="utf-8")
    plan = plan_rotation(tmp_path / "app.log", keep=3)
    assert plan == ["app.log.1 -> app.log.2", "app.log -> app.log.1"]


def test_plan_deletes_beyond_keep(tmp_path) -> None:
    (tmp_path / "app.log").write_text("live", encoding="utf-8")
    (tmp_path / "app.log.3").write_text("old3", encoding="utf-8")
    plan = plan_rotation(tmp_path / "app.log", keep=3)
    assert plan[0] == "删除 app.log.3"


def test_rotate_creates_first_archive(tmp_path) -> None:
    log = tmp_path / "app.log"
    log.write_text("line-1\\n", encoding="utf-8")
    rotate(log, keep=3)
    assert (tmp_path / "app.log.1").read_text(encoding="utf-8") == "line-1\\n"
    assert log.exists() is False


def test_rotate_shifts_existing(tmp_path) -> None:
    log = tmp_path / "app.log"
    log.write_text("newest", encoding="utf-8")
    (tmp_path / "app.log.1").write_text("first", encoding="utf-8")
    (tmp_path / "app.log.2").write_text("second", encoding="utf-8")
    rotate(log, keep=3)
    assert (tmp_path / "app.log.1").read_text(encoding="utf-8") == "newest"
    assert (tmp_path / "app.log.2").read_text(encoding="utf-8") == "first"
    assert (tmp_path / "app.log.3").read_text(encoding="utf-8") == "second"


def test_rotate_respects_keep(tmp_path) -> None:
    log = tmp_path / "app.log"
    log.write_text("live", encoding="utf-8")
    for index in range(1, 5):
        (tmp_path / f"app.log.{index}").write_text(f"old{index}", encoding="utf-8")
    rotate(log, keep=3)
    remaining = sorted(index for index, _ in list_rotated(tmp_path, "app.log"))
    assert remaining == [1, 2, 3]


def test_rename_moves_the_inode_away(tmp_path) -> None:
    """rename 之后 inode 跟着文件走 —— 握着旧 fd 的进程会继续写进 .1。"""
    log = tmp_path / "app.log"
    log.write_text("line\\n", encoding="utf-8")
    inode = log.stat().st_ino
    rotate(log, keep=3)
    assert log.exists() is False
    assert (tmp_path / "app.log.1").stat().st_ino == inode


def test_copytruncate_keeps_inode_in_place(tmp_path) -> None:
    """copytruncate 原地截断: inode 不变, 写者继续写同一个文件。"""
    log = tmp_path / "app.log"
    log.write_text("line\\n", encoding="utf-8")
    inode = log.stat().st_ino
    rotate(log, keep=3, copytruncate=True)
    assert log.exists() is True
    assert log.read_text(encoding="utf-8") == ""
    assert log.stat().st_ino == inode
    assert (tmp_path / "app.log.1").read_text(encoding="utf-8") == "line\\n"


def test_copytruncate_shifts_archives_too(tmp_path) -> None:
    log = tmp_path / "app.log"
    log.write_text("newest", encoding="utf-8")
    (tmp_path / "app.log.1").write_text("first", encoding="utf-8")
    rotate(log, keep=3, copytruncate=True)
    assert (tmp_path / "app.log.1").read_text(encoding="utf-8") == "newest"
    assert (tmp_path / "app.log.2").read_text(encoding="utf-8") == "first"


def test_rotate_missing_file(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        rotate(tmp_path / "nope.log", keep=3)


def test_keep_must_be_positive(tmp_path) -> None:
    (tmp_path / "app.log").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        rotate(tmp_path / "app.log", keep=0)
''',
    "tests/test_prune.py": '''import os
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
''',
}

CHALLENGE = {
    "target": "logrot/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 logrot/challenge.py 中实现 describe_plan(path, keep) -> str: "
        "用 logrot.rotate.plan_rotation 取计划, 返回多行说明; 没有归档时返回 '仅轮转当前文件'。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from logrot.challenge import describe_plan


def test_only_current(tmp_path) -> None:
    (tmp_path / "app.log").write_text("x", encoding="utf-8")
    assert describe_plan(tmp_path / "app.log", keep=3) == "仅轮转当前文件"


def test_with_archive(tmp_path) -> None:
    (tmp_path / "app.log").write_text("x", encoding="utf-8")
    (tmp_path / "app.log.1").write_text("y", encoding="utf-8")
    text = describe_plan(tmp_path / "app.log", keep=3)
    assert "app.log.1 -> app.log.2" in text
''',
}
