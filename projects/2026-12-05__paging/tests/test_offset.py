import pytest

from paging import paginate

ITEMS = [f"row{i}" for i in range(1, 46)]      # 45 行


def test_first_page() -> None:
    page = paginate(ITEMS, page=1, per_page=20)
    assert page.items == ITEMS[:20]
    assert page.pages == 3
    assert page.has_next is True
    assert page.has_prev is False


def test_last_page_is_partial() -> None:
    page = paginate(ITEMS, page=3, per_page=20)
    assert len(page.items) == 5
    assert page.has_next is False
    assert page.has_prev is True


def test_shown_counts_actual_rows_not_page_times_size() -> None:
    """那个真实 bug: 最后一页不满时, page*per_page 会算多。"""
    page = paginate(ITEMS, page=3, per_page=20)
    assert page.shown == 45          # 正确
    assert page.page * page.per_page == 60   # 错误算法会给这个数


def test_shown_is_clamped_to_total_on_out_of_range_page() -> None:
    """越界页不能算出"展示了 160 行" —— 总数只有 45。"""
    page = paginate(ITEMS, page=9, per_page=20)
    assert page.items == []
    assert page.shown == 45


def test_out_of_range_page_is_empty_but_total_kept() -> None:
    page = paginate(ITEMS, page=9, per_page=20)
    assert page.items == []
    assert page.total == 45
    assert page.pages == 3
    assert page.has_next is False


def test_empty_collection_has_zero_pages() -> None:
    page = paginate([], page=1, per_page=20)
    assert page.items == []
    assert page.pages == 0
    assert page.has_next is False


def test_exact_multiple_has_no_extra_page() -> None:
    page = paginate(ITEMS[:40], page=1, per_page=20)
    assert page.pages == 2


def test_validation() -> None:
    with pytest.raises(ValueError):
        paginate(ITEMS, page=0, per_page=20)
    with pytest.raises(ValueError):
        paginate(ITEMS, page=1, per_page=0)


def test_offset_drift_skips_a_row_when_data_changes_midway() -> None:
    """offset 分页的真实失效: 取完第一页后有人删了一条, 第二页会跳过一个。"""
    page1 = paginate(ITEMS, page=1, per_page=20)
    remaining = ITEMS[:10] + ITEMS[11:]        # 删掉第 11 条
    page2 = paginate(remaining, page=2, per_page=20)
    assert "row21" not in page2.items
    assert "row21" in ITEMS and "row21" not in page1.items   # 它既不在第一页也不在第二页
