# 游标(keyset)分页: 用排序键定位。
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
