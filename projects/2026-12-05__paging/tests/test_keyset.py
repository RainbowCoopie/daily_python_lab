import pytest

from paging import keyset_page

ROWS = [{"id": i} for i in range(1, 46)]


def test_first_page_and_cursor() -> None:
    window, cursor = keyset_page(ROWS, key=lambda row: row["id"], limit=20)
    assert [row["id"] for row in window] == list(range(1, 21))
    assert cursor is not None


def test_second_page_follows_cursor() -> None:
    _, cursor = keyset_page(ROWS, key=lambda row: row["id"], limit=20)
    window, cursor2 = keyset_page(ROWS, key=lambda row: row["id"], after=cursor, limit=20)
    assert [row["id"] for row in window] == list(range(21, 41))
    assert cursor2 is not None


def test_last_page_has_no_cursor() -> None:
    _, cursor = keyset_page(ROWS, key=lambda row: row["id"], limit=20)
    _, cursor2 = keyset_page(ROWS, key=lambda row: row["id"], after=cursor, limit=20)
    window, cursor3 = keyset_page(ROWS, key=lambda row: row["id"], after=cursor2, limit=20)
    assert [row["id"] for row in window] == [41, 42, 43, 44, 45]
    assert cursor3 is None


def test_insert_does_not_shift_the_window() -> None:
    """keyset 的关键优势: 中途插入新数据不会让后续页重复或跳过。"""
    _, cursor = keyset_page(ROWS, key=lambda row: row["id"], limit=20)
    grown = [{"id": 0}] + ROWS                 # 前面插入一条
    window, _ = keyset_page(grown, key=lambda row: row["id"], after=cursor, limit=20)
    assert [row["id"] for row in window] == list(range(21, 41))


def test_limit_validation() -> None:
    with pytest.raises(ValueError):
        keyset_page(ROWS, key=lambda row: row["id"], limit=0)
    with pytest.raises(ValueError):
        keyset_page(ROWS, key=lambda row: row["id"], limit=10000)


def test_bad_cursor_payload() -> None:
    from paging import encode_cursor

    with pytest.raises(ValueError):
        keyset_page(ROWS, key=lambda row: row["id"], after=encode_cursor(["not", "a", "dict"]))


def test_empty_input() -> None:
    window, cursor = keyset_page([], key=lambda row: row["id"])
    assert window == []
    assert cursor is None
