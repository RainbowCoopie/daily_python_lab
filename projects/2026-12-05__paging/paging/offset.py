# 页码分页。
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
