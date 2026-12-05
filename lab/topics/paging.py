'''分页: 页码分页(offset)与游标分页(keyset), 以及它们各自会错在哪。

灵感来源:
- offset 分页的两个失效模式: **漂移**(中途插入或删除会让窗口整体移位, 于是跨页时跳过或重复)
  与 **深翻页退化**(OFFSET 100000 要扫过并丢弃十万行)
  (https://github.com/mcorbett51090/RavenClaude/blob/main/plugins/api-engineering/best-practices/build-cursor-pagination-over-offset.md)
- 对比表: offset 支持随机跳页但会跳/重复; keyset 稳定也能深翻, 代价是只能顺着走
  (https://www.stacksync.com/blog/keyset-cursors-postgres-pagination-fast-accurate-scalable)
- 游标的编码规范: **base64url 无填充**, 而且解码时要**拒绝**带填充的形态 ——
  同一个游标有两种拼法, 就等于多了一种拼法
  (https://docs.rs/ingraph/0.1.0/src/ingraph/cursor/text.rs.html)
- 一个真实的 off-by-one 补丁: 分页尾部把"已展示多少行"算成了 `页码 × 每页行数`,
  于是最后一页不满时算错, 例如 1331 行 50/页 的第 27 页只有 31 行, 却显示成 837/1331
  (https://git.berlin.ccc.de/mara/hyperhive/commit/6859eb7f3726bb3cbfe086d839e3ffac16092388.patch)

为什么值得单独做一层: 分页的 bug 都长得很像 —— 只有"数据在翻页期间变了"或"最后一页不满"时才出现,
平时用假数据测根本测不出来。本模块把这两种情况都做成可复现的用例。
'''

SLUG = "paging"
TITLE = "分页：页码与游标"
TAGS = ["分页", "keyset", "base64url 游标", "off-by-one"]
PKG = "paging"
SUMMARY = "offset 分页与 keyset 游标分页并存, 并把「翻页中途数据变了」和「最后一页不满」写成测试。"
STACK_NOTES = [
    "已展示行数按实际返回条数累加, 不用 page × per_page —— 最后一页不满时后者必错",
    "游标是 base64url 且不带填充; 解码时拒绝填充与标准 base64 字符集",
    "keyset 用排序键定位, 中途插入新数据不会让后续页重复或跳过",
]
NOTES = """
两种分页不是"新旧"关系, 是不同的取舍:

| | offset(`?page=3`) | keyset(`?after=<cursor>`) |
|---|---|---|
| 随机跳页 | 支持 | 不支持, 只能顺着走 |
| 翻页中途数据变动 | 会跳过/重复 | 稳定 |
| 深翻页开销 | 越翻越慢 | 恒定 |

所以后台管理界面用 offset 更顺手, 对外 API 和同步任务用 keyset 更安全。

**那个 off-by-one 值得单独说**: "已展示多少行"不能用 `页码 × 每页行数` ——
最后一页不满时它会算多。正确做法是 `(页码-1) × 每页行数 + 本页实际条数`。
上面引用的那个补丁就是在修这个: 1331 行、50 行/页, 第 27 页只有 31 行,
旧算法给出 837(=27×31 那种凑法), 正确值是 1331。

**游标的两个约束**: 必须 base64url(放在 URL 里不用转义) 且不带 `=` 填充。
解码时对带填充的输入直接报错, 而不是宽容地接受 —— 否则同一个位置会有两种合法拼法,
客户端缓存、去重、日志对账全都要多考虑一种情况。
"""

FILES = {
    "paging/__init__.py": '''from .cursor import decode_cursor, encode_cursor
from .offset import Page, paginate
from .keyset import keyset_page

__all__ = ["Page", "paginate", "encode_cursor", "decode_cursor", "keyset_page"]
''',
    "paging/cursor.py": '''# 游标编码: base64url, 无填充。
from __future__ import annotations

import base64
import json
from typing import Any


def encode_cursor(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(token: str) -> Any:
    body = str(token).strip()
    if not body:
        raise ValueError("空游标")
    if "=" in body:
        raise ValueError("游标不应带填充; 只接受无填充的 base64url")
    if "+" in body or "/" in body:
        raise ValueError("游标必须是 base64url 字符集(- 与 _)")
    padding = "=" * (-len(body) % 4)
    try:
        raw = base64.urlsafe_b64decode(body + padding)
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("无法解析的游标: " + repr(token)) from exc
''',
    "paging/offset.py": '''# 页码分页。
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence


@dataclass
class Page:
    items: list[Any] = field(default_factory=list)
    page: int = 1
    per_page: int = 20
    total: int = 0

    @property
    def pages(self) -> int:
        """总页数; 空集合是 0 页。"""
        if self.per_page <= 0:
            return 0
        return (self.total + self.per_page - 1) // self.per_page

    @property
    def has_next(self) -> bool:
        return self.page < self.pages

    @property
    def has_prev(self) -> bool:
        return self.page > 1

    @property
    def shown(self) -> int:
        """截至本页共展示多少行 —— 按实际条数算, 并夹到 total(越界页不会算出超过总数)。"""
        return min(self.total, (self.page - 1) * self.per_page + len(self.items))


def paginate(items: Sequence[Any], page: int, per_page: int) -> Page:
    if page < 1:
        raise ValueError("page 从 1 开始")
    if per_page < 1:
        raise ValueError("per_page 必须为正")
    total = len(items)
    start = (page - 1) * per_page
    end = min(start + per_page, total)
    return Page(items=list(items[start:end]), page=page, per_page=per_page, total=total)
''',
    "paging/keyset.py": '''# 游标(keyset)分页: 用排序键定位。
from __future__ import annotations

from typing import Any, Callable, Iterable

from .cursor import decode_cursor, encode_cursor

DEFAULT_LIMIT = 20
MAX_LIMIT = 500


def keyset_page(
    items: Iterable[Any],
    key: Callable[[Any], Any],
    *,
    after: str | None = None,
    limit: int = DEFAULT_LIMIT,
) -> tuple[list[Any], str | None]:
    """返回 (本页数据, 下一页游标); 已经是最后一页时游标为 None。"""
    if limit < 1:
        raise ValueError("limit 必须为正")
    if limit > MAX_LIMIT:
        raise ValueError(f"limit 不能超过 {MAX_LIMIT}")

    ordered = sorted(items, key=key)
    if after is not None:
        payload = decode_cursor(after)
        if not isinstance(payload, dict) or "after" not in payload:
            raise ValueError("游标内容不合法")
        boundary = payload["after"]
        ordered = [item for item in ordered if key(item) > boundary]

    window = ordered[:limit]
    if len(ordered) > limit and window:
        next_cursor = encode_cursor({"after": key(window[-1])})
    else:
        next_cursor = None
    return window, next_cursor
''',
    "tests/test_cursor.py": '''import pytest

from paging import decode_cursor, encode_cursor


def test_roundtrip() -> None:
    payload = {"after": 42, "note": "对账"}
    assert decode_cursor(encode_cursor(payload)) == payload


def test_cursor_is_url_safe_and_unpadded() -> None:
    token = encode_cursor({"after": "a/b+c"})
    assert "=" not in token
    assert "+" not in token and "/" not in token


def test_decode_rejects_padding() -> None:
    """同一个游标只允许一种拼法: 带填充的直接拒绝。"""
    token = encode_cursor({"after": 1})
    with pytest.raises(ValueError):
        decode_cursor(token + "=")


def test_decode_rejects_standard_base64_chars() -> None:
    with pytest.raises(ValueError):
        decode_cursor("abc+def")


def test_decode_rejects_empty() -> None:
    with pytest.raises(ValueError):
        decode_cursor("")


def test_decode_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        decode_cursor("!!!not-base64!!!")


def test_cursor_is_deterministic() -> None:
    assert encode_cursor({"b": 2, "a": 1}) == encode_cursor({"a": 1, "b": 2})
''',
    "tests/test_offset.py": '''import pytest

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
''',
    "tests/test_keyset.py": '''import pytest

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
''',
}

CHALLENGE = {
    "target": "paging/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 paging/challenge.py 中实现 describe(page) -> str: "
        "用 paging.offset.Page, 返回 '第 2/3 页, 共 45 行, 已展示 25 行' 这种说明。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from paging import paginate
from paging.challenge import describe


def test_describe() -> None:
    items = [f"r{i}" for i in range(45)]
    assert describe(paginate(items, page=2, per_page=20)) == "第 2/3 页, 共 45 行, 已展示 25 行"


def test_describe_empty() -> None:
    assert describe(paginate([], page=1, per_page=20)) == "第 1/0 页, 共 0 行, 已展示 0 行"
''',
}
