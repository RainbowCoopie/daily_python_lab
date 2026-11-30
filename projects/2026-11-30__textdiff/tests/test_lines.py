import pytest

from textdiff import diff_lines, format_unified


def test_identical_lines() -> None:
    ops = diff_lines(["a", "b"], ["a", "b"])
    assert [(op.kind, op.old_no, op.new_no) for op in ops] == [("equal", 1, 1), ("equal", 2, 2)]


def test_insert_line_numbers() -> None:
    ops = diff_lines(["a", "c"], ["a", "b", "c"])
    assert [(op.kind, op.old_no, op.new_no) for op in ops] == [
        ("equal", 1, 1),
        ("insert", None, 2),
        ("equal", 2, 3),
    ]


def test_delete_line_numbers() -> None:
    ops = diff_lines(["a", "b", "c"], ["a", "c"])
    assert [(op.kind, op.old_no, op.new_no) for op in ops] == [
        ("equal", 1, 1),
        ("delete", 2, None),
        ("equal", 3, 2),
    ]


def test_replace_becomes_delete_plus_insert() -> None:
    ops = diff_lines(["a"], ["b"])
    assert [op.kind for op in ops] == ["delete", "insert"]


def test_format_no_changes_is_empty() -> None:
    assert format_unified(["a"], ["a"]) == ""


def test_format_simple_change() -> None:
    text = format_unified(["one", "two", "three"], ["one", "TWO", "three"])
    lines = text.splitlines()
    assert lines[0] == "--- a"
    assert lines[1] == "+++ b"
    assert lines[2] == "@@ -1,3 +1,3 @@"
    assert lines[3] == " one"
    assert lines[4] == "-two"
    assert lines[5] == "+TWO"
    assert lines[6] == " three"


def test_context_truncation() -> None:
    old = [f"line{i}" for i in range(1, 21)]
    new = list(old)
    new[1] = "CHANGED-A"
    new[18] = "CHANGED-B"
    text = format_unified(old, new, context=1)
    headers = [line for line in text.splitlines() if line.startswith("@@")]
    assert len(headers) == 2


def test_nearby_changes_share_one_hunk() -> None:
    old = [f"line{i}" for i in range(1, 11)]
    new = list(old)
    new[4] = "X"
    new[6] = "Y"
    text = format_unified(old, new, context=3)
    headers = [line for line in text.splitlines() if line.startswith("@@")]
    assert len(headers) == 1


def test_names_in_header() -> None:
    text = format_unified(["a"], ["b"], name_a="old.txt", name_b="new.txt")
    assert text.splitlines()[0] == "--- old.txt"
    assert text.splitlines()[1] == "+++ new.txt"


def test_context_validation() -> None:
    with pytest.raises(ValueError):
        format_unified(["a"], ["b"], context=-1)


def test_pure_insertion_hunk_header() -> None:
    text = format_unified(["a"], ["a", "b"])
    assert "@@ -1,1 +1,2 @@" in text
