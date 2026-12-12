# URL 拼装与查询参数。
from __future__ import annotations

from typing import Iterable, Mapping, Sequence
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

QueryPairs = list[tuple[str, str]]


def join_path(base: str, *segments: str) -> str:
    """按目录语义拼接路径, 与 base 有没有尾斜杠无关。"""
    parts = urlsplit(str(base))
    path = parts.path.rstrip("/")
    for segment in segments:
        piece = str(segment).strip("/")
        if piece:
            path = path + "/" + piece
    if not path.startswith("/"):
        path = "/" + path
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


def query_items(url: str) -> QueryPairs:
    """解析查询串, 保留重复键、空值与原有顺序。"""
    return parse_qsl(urlsplit(str(url)).query, keep_blank_values=True)


def with_query(url: str, pairs: Iterable[tuple[str, object]], *, plus_as_space: bool = False) -> str:
    """用给定的键值对替换查询串; 空格默认编码为 %20。"""
    parts = urlsplit(str(url))
    encoded = urlencode(list(pairs), doseq=True)
    if not plus_as_space:
        encoded = encoded.replace("+", "%20")
    return urlunsplit((parts.scheme, parts.netloc, parts.path, encoded, parts.fragment))


def add_query(url: str, params: Mapping[str, object], *, plus_as_space: bool = False) -> str:
    """在已有查询串后面追加参数, 已有的重复键与空值都保留。"""
    merged: list[tuple[str, object]] = list(query_items(url))
    for key, value in params.items():
        if isinstance(value, (list, tuple)):
            merged.extend((key, item) for item in value)
        else:
            merged.append((key, value))
    return with_query(url, merged, plus_as_space=plus_as_space)


def remove_query(url: str, *keys: str) -> str:
    drop = {str(key) for key in keys}
    kept = [(k, v) for k, v in query_items(url) if k not in drop]
    return with_query(url, kept)


def same_origin(left: str, right: str) -> bool:
    """是否同源(scheme + 主机 + 端口), 默认端口等价于省略端口。"""
    defaults = {"http": 80, "https": 443}

    def origin(url: str) -> tuple[str, str, int | None]:
        parts = urlsplit(str(url))
        scheme = parts.scheme.lower()
        port = parts.port if parts.port is not None else defaults.get(scheme)
        return (scheme, (parts.hostname or "").lower(), port)

    return origin(left) == origin(right)
