import pytest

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
    log.write_text("line-1\n", encoding="utf-8")
    rotate(log, keep=3)
    assert (tmp_path / "app.log.1").read_text(encoding="utf-8") == "line-1\n"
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
    log.write_text("line\n", encoding="utf-8")
    inode = log.stat().st_ino
    rotate(log, keep=3)
    assert log.exists() is False
    assert (tmp_path / "app.log.1").stat().st_ino == inode


def test_copytruncate_keeps_inode_in_place(tmp_path) -> None:
    """copytruncate 原地截断: inode 不变, 写者继续写同一个文件。"""
    log = tmp_path / "app.log"
    log.write_text("line\n", encoding="utf-8")
    inode = log.stat().st_ino
    rotate(log, keep=3, copytruncate=True)
    assert log.exists() is True
    assert log.read_text(encoding="utf-8") == ""
    assert log.stat().st_ino == inode
    assert (tmp_path / "app.log.1").read_text(encoding="utf-8") == "line\n"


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
