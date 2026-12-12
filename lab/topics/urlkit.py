'''URL 拼装与查询参数: 不靠 urljoin 的"文件名"语义, 并把 + 与 %20 的歧义一次说清。

灵感来源:
- urljoin 的经典坑: base 路径末尾没有斜杠时, 最后一段会被当成**文件名**整体替换 ——
  `urljoin("https://t.com/endpoint", "test.php")` 得到 `https://t.com/test.php`,
  endpoint 直接没了
  (https://www.volcengine.com/article/3727647)
- 同一问题的另一面: 片段以 `/` 开头时会替换整个路径
  (https://www.volcengine.com/article/1990344)
- 根因来自一段 Python-Dev 讨论: **URL 里的尾斜杠有实际语义**(表示"这是一个目录"),
  而文件系统路径里的尾斜杠被视为异常; 所以"拼路径"和"解析 URL"本来就是两种操作
  (https://mail.python.org/archives/list/python-dev@python.org/thread/WESDQ5VEKPECNGQKP6PVOZLNRKM7GJPR/)
- `+` 的歧义: RFC 3986 并没有给 `+` 任何特殊含义, 但表单编码惯例里它代表空格,
  于是一些实现把 `+` 解成空格、一些按字面处理。稳妥做法是空格写 `%20`、字面加号写 `%2B`
  (https://issues.oasis-open.org/browse/ODATA-1539)
- 追加查询参数的正确姿势: 用 `parse_qsl` 保留重复键与空值, 再 `urlencode(doseq=True)`
  (https://bbs.huaweicloud.com/blogs/520596)

为什么值得单独做一层: 爬虫里"把相对路径拼到 base 上"这一步, 用错函数的后果是**静默地少一段路径**,
请求还能成功, 只是拿到的不是你要的那一页。而查询参数里 `+` 与 `%20` 的混用会让签名校验失败,
这种错误同样不报错, 只返回 403。
'''

SLUG = "urlkit"
TITLE = "URL 拼装与查询参数"
TAGS = ["URL", "urljoin 坑", "百分号编码", "查询参数"]
PKG = "urlkit"
SUMMARY = "按目录语义拼接 URL 路径、增删查询参数并保留重复键, 空格统一用 %20 避开 + 的歧义。"
STACK_NOTES = [
    "join_path 按「目录」语义拼接, 不依赖 urljoin 的「最后一段是文件名」规则",
    "查询参数用 parse_qsl 保留重复键与空值, 再 doseq 编码回去",
    "空格一律编成 %20 而不是 +: RFC 3986 没规定 + 是空格, 各家实现不一致",
]
NOTES = """
为什么不用 `urljoin`? 因为它遵循 RFC 1808 的**相对引用解析**, 而那条规则里
"base 路径的最后一段"是要被替换掉的 —— 这对"从某个页面解析相对链接"是对的,
对"把一段路径接到 API 前缀后面"就是错的:

```
urljoin("https://t.com/api/v1", "users")     -> https://t.com/api/users    # v1 没了
urljoin("https://t.com/api/v1/", "users")    -> https://t.com/api/v1/users # 对了
```

本模块的 `join_path` 直接按目录语义拼: 去掉两端的斜杠、用单个斜杠连接, 结果与 base 有没有尾斜杠无关。
代价是它不做 `..` 归一化 —— 需要那个语义时请显式用 `urljoin` 或 `posixpath.normpath`。

**关于 `+`**: `urlencode` 默认走 `quote_plus`, 空格会变成 `+`。这在表单场景没问题,
但在签名、OAuth、对象存储预签名 URL 里会被当成字面加号, 导致签名不一致。
所以这里的编码统一用 `quote`(空格 -> `%20`), 需要表单语义时传 `plus_as_space=True`。
"""

FILES = {
    "urlkit/__init__.py": '''from .urls import (
    add_query,
    join_path,
    query_items,
    remove_query,
    same_origin,
    with_query,
)

__all__ = ["join_path", "query_items", "add_query", "remove_query", "with_query", "same_origin"]
''',
    "urlkit/urls.py": '''# URL 拼装与查询参数。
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
''',
    "tests/test_join.py": '''import pytest

from urlkit import join_path, same_origin


def test_join_without_trailing_slash() -> None:
    """这正是 urljoin 会出错的地方: base 没有尾斜杠, 最后一段被当成文件名。"""
    assert join_path("https://t.com/api/v1", "users") == "https://t.com/api/v1/users"


def test_join_with_trailing_slash_gives_same_result() -> None:
    assert join_path("https://t.com/api/v1/", "users") == join_path("https://t.com/api/v1", "users")


def test_join_handles_slashes_in_segments() -> None:
    assert join_path("https://t.com/api", "/users/", "42") == "https://t.com/api/users/42"


def test_join_root() -> None:
    assert join_path("https://t.com", "a") == "https://t.com/a"


def test_join_keeps_query_and_fragment() -> None:
    assert join_path("https://t.com/x?q=1#top", "y") == "https://t.com/x/y?q=1#top"


def test_join_ignores_empty_segments() -> None:
    assert join_path("https://t.com", "", "a") == "https://t.com/a"


def test_join_no_segments_returns_same_path() -> None:
    assert join_path("https://t.com/a/b") == "https://t.com/a/b"


def test_urljoin_contrast() -> None:
    """留一条对照: 标准库的 urljoin 在这里会丢路径。"""
    from urllib.parse import urljoin

    assert urljoin("https://t.com/api/v1", "users") == "https://t.com/api/users"


@pytest.mark.parametrize(
    "left,right,expected",
    [
        ("https://a.com/x", "https://a.com/y", True),
        ("https://a.com", "https://a.com:443/y", True),
        ("http://a.com", "http://a.com:80", True),
        ("https://a.com", "http://a.com", False),
        ("https://a.com", "https://b.com", False),
        ("https://a.com:8443", "https://a.com", False),
    ],
)
def test_same_origin(left: str, right: str, expected: bool) -> None:
    assert same_origin(left, right) is expected
''',
    "tests/test_query.py": '''import pytest

from urlkit import add_query, query_items, remove_query, with_query


def test_query_items_keeps_duplicates_and_blanks() -> None:
    url = "https://t.com/?tag=python&tag=cloud&empty="
    assert query_items(url) == [("tag", "python"), ("tag", "cloud"), ("empty", "")]


def test_add_query_preserves_existing() -> None:
    url = add_query("https://t.com/s?tag=a", {"page": 2})
    assert query_items(url) == [("tag", "a"), ("page", "2")]


def test_add_query_supports_lists() -> None:
    url = add_query("https://t.com/s", {"tag": ["python", "cloud"]})
    assert query_items(url) == [("tag", "python"), ("tag", "cloud")]


def test_space_becomes_percent20_by_default() -> None:
    """默认不用 +: 签名场景里 + 会被当成字面加号。"""
    url = add_query("https://t.com/s", {"q": "hello world"})
    assert "%20" in url
    assert "+" not in url


def test_plus_as_space_is_opt_in() -> None:
    url = add_query("https://t.com/s", {"q": "hello world"}, plus_as_space=True)
    assert "hello+world" in url


def test_cjk_is_encoded() -> None:
    url = add_query("https://t.com/s", {"q": "对账"})
    assert "%E5%AF%B9%E8%B4%A6" in url
    assert query_items(url) == [("q", "对账")]


def test_fragment_is_preserved() -> None:
    url = add_query("https://t.com/s#top", {"a": 1})
    assert url.endswith("#top")


def test_with_query_replaces_all() -> None:
    url = with_query("https://t.com/s?a=1&b=2", [("c", 3)])
    assert query_items(url) == [("c", "3")]


def test_remove_query() -> None:
    url = remove_query("https://t.com/s?a=1&b=2&a=3", "a")
    assert query_items(url) == [("b", "2")]


def test_remove_missing_key_is_noop() -> None:
    url = "https://t.com/s?a=1"
    assert remove_query(url, "zzz") == url


def test_roundtrip_cjk_query() -> None:
    pairs = [("客户", "张三"), ("金额", "100")]
    url = with_query("https://t.com/api", pairs)
    assert query_items(url) == pairs
''',
}

CHALLENGE = {
    "target": "urlkit/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 urlkit/challenge.py 中实现 describe(url) -> str: "
        "返回 'https://t.com:443 /api/v1 ?2 个参数 #有片段' 这种摘要; 端口按显式或默认值给出。"
        "复用 urlkit.urls.query_items, 不得修改其他模块。"
    ),
    "tests_content": '''from urlkit.challenge import describe


def test_describe() -> None:
    assert describe("https://t.com/api/v1?a=1&b=2#top") == "https://t.com:443 /api/v1 ?2 个参数 #有片段"


def test_describe_plain() -> None:
    assert describe("https://t.com/api") == "https://t.com:443 /api ?0 个参数 #无片段"
''',
}
