'''HTTP 缓存指令: 解析 Cache-Control、算新鲜度、比较 ETag —— 按 RFC 9111 的语义。

灵感来源:
- RFC 9111: "新鲜"指 Age 没有超过新鲜度寿命; 寿命来自 max-age / s-maxage / Expires。
  Age 是响应沿途在各缓存里呆过的时间之和
  (https://www.rfc-editor.org/info/rfc9111/)
- 一个真实的 bug: 有些实现对整个 Cache-Control 头按逗号切分, **把引号里的逗号也切了** ——
  而 `private="Set-Cookie, Authorization"` 这种带引号字段列表是 RFC 允许的
  (https://github.com/quarkusio/quarkus/pull/58381)
- ETag 有两种比较: 强比较要求两边都不是弱标签且不透明标签逐字符相同; 弱比较忽略 W/ 前缀,
  只比不透明标签。表里明明白白: `W/"1"` 与 `"1"` 强比较不匹配、弱比较匹配
  (https://www.ietf.org/archive/id/draft-ietf-httpbis-p4-conditional-14.html)
- If-None-Match 用的是**弱比较**(而 If-Match 用强比较)

为什么值得单独做一层: 爬虫里最省时间的优化就是"不要重复下载没变的东西", 而这依赖两个判断:
缓存还新不新鲜、ETag 有没有变。这两个判断各有一处容易写错的地方(引号内逗号、弱比较),
写错的后果不是报错, 而是**该省的没省**或**把旧内容当成新的**。
'''

SLUG = "cachectl"
TITLE = "HTTP 缓存指令解析"
TAGS = ["Cache-Control", "ETag", "RFC 9111", "条件请求"]
PKG = "cachectl"
SUMMARY = '解析 Cache-Control(含引号内逗号)、按 max-age/s-maxage 判新鲜、按弱比较匹配 ETag。'
STACK_NOTES = [
    "切分 Cache-Control 时逗号必须在引号之外 —— private=\"Set-Cookie, Authorization\" 是合法的",
    "共享缓存优先用 s-maxage, 没有才用 max-age; 私有缓存忽略 s-maxage",
    'If-None-Match 用弱比较: W/"1" 与 "1" 算匹配; If-Match 用强比较, 不算',
]
NOTES = """
**引号里的逗号**: `private="Set-Cookie, Authorization"` 是一个指令, 它的值里带逗号。
按逗号无脑 `split(",")` 会切成两段, 于是既认出一个错误的 `private="Set-Cookie`,
又多出一个叫 `Authorization"` 的指令。正确的做法是只在引号外切分(并且处理 `\\"` 转义)。

**s-maxage 只对共享缓存有意义**: CDN 用 s-maxage 覆盖 max-age; 浏览器(私有缓存)则忽略它。
所以本模块的宽松/共享开关是显式的。

**新鲜度是严格小于**: `age < freshness_lifetime` 才算新鲜; 等于就已经过期。
(规范原文: "age has not yet exceeded its freshness lifetime"。)

**ETag 的强弱**: `W/"1"` 表示弱标签 —— 内容语义相同但不保证逐字节相同。
- **强比较**(If-Match、Range): 两边都不能是弱标签, 且不透明标签逐字符相同; `W/"1"` vs `"1"` 不匹配。
- **弱比较**(If-None-Match): 忽略 W/ 前缀, 只比不透明标签; `W/"1"` vs `"1"` 匹配。
"""

FILES = {
    "cachectl/__init__.py": '''from .headers import (
    etag_matches,
    etag_strong_match,
    freshness_lifetime,
    is_fresh,
    parse_cache_control,
    parse_etag,
)

__all__ = [
    "parse_cache_control",
    "freshness_lifetime",
    "is_fresh",
    "parse_etag",
    "etag_matches",
    "etag_strong_match",
]
''',
    "cachectl/headers.py": '''# Cache-Control 解析 / 新鲜度 / ETag 比较。
from __future__ import annotations


def _split_outside_quotes(text: str, separator: str) -> list[str]:
    """只在引号外切分; 引号内的 \\\\" 是转义。"""
    parts: list[str] = []
    buffer: list[str] = []
    in_quotes = False
    index = 0
    while index < len(text):
        char = text[index]
        if in_quotes and char == "\\\\" and index + 1 < len(text):
            buffer.append(char)
            buffer.append(text[index + 1])
            index += 2
            continue
        if char == '"':
            in_quotes = not in_quotes
        if char == separator and not in_quotes:
            parts.append("".join(buffer))
            buffer = []
        else:
            buffer.append(char)
        index += 1
    parts.append("".join(buffer))
    return parts


def _unquote(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        inner = raw[1:-1]
        return inner.replace('\\\\"', '"').replace("\\\\\\\\", "\\\\")
    return raw


def parse_cache_control(value: str) -> dict[str, str | None]:
    """解析 Cache-Control; 指令名小写, 无值指令为 None。"""
    directives: dict[str, str | None] = {}
    for token in _split_outside_quotes(str(value), ","):
        piece = token.strip()
        if not piece:
            continue
        if "=" in piece:
            name, _, raw = piece.partition("=")
            directives[name.strip().lower()] = _unquote(raw.strip())
        else:
            directives[piece.lower()] = None
    return directives


def _seconds(directives: dict[str, str | None], name: str) -> int | None:
    value = directives.get(name)
    if value is None or not str(value).strip().lstrip("-").isdigit():
        return None
    number = int(str(value).strip())
    return number if number >= 0 else None


def freshness_lifetime(directives: dict[str, str | None], *, shared: bool = False) -> int | None:
    """新鲜度寿命(秒): 共享缓存优先 s-maxage, 否则 max-age; 都没有返回 None。"""
    if shared:
        shared_age = _seconds(directives, "s-maxage")
        if shared_age is not None:
            return shared_age
    return _seconds(directives, "max-age")


def is_fresh(age: int, directives: dict[str, str | None], *, shared: bool = False) -> bool:
    """age 严格小于寿命才算新鲜; 等于即已过期。"""
    lifetime = freshness_lifetime(directives, shared=shared)
    if lifetime is None:
        return False
    return age < lifetime


def parse_etag(value: str) -> tuple[str, bool]:
    """返回(不透明标签(含引号), 是否弱标签)。"""
    text = str(value).strip()
    weak = text.startswith("W/")
    if weak:
        text = text[2:].strip()
    if len(text) < 2 or text[0] != '"' or text[-1] != '"':
        raise ValueError("ETag 必须是用双引号包住的不透明标签: " + repr(value))
    return text, weak


def _candidates(header_value: str) -> list[str]:
    return [piece.strip() for piece in _split_outside_quotes(str(header_value), ",") if piece.strip()]


def etag_matches(if_none_match: str, etag: str) -> bool:
    """If-None-Match 的匹配: 弱比较, 只要不透明标签相同就算匹配。"""
    header = str(if_none_match).strip()
    if header == "*":
        return True
    opaque, _ = parse_etag(etag)
    for candidate in _candidates(header):
        try:
            other, _ = parse_etag(candidate)
        except ValueError:
            continue
        if other == opaque:
            return True
    return False


def etag_strong_match(left: str, right: str) -> bool:
    """强比较: 两边都不能是弱标签, 且不透明标签逐字符相同。"""
    left_tag, left_weak = parse_etag(left)
    right_tag, right_weak = parse_etag(right)
    if left_weak or right_weak:
        return False
    return left_tag == right_tag
''',
    "tests/test_cache_control.py": '''import pytest

from cachectl import freshness_lifetime, is_fresh, parse_cache_control


def test_simple_directives() -> None:
    got = parse_cache_control("max-age=3600, no-store")
    assert got == {"max-age": "3600", "no-store": None}


def test_names_are_lowercased() -> None:
    assert parse_cache_control("Max-Age=60")["max-age"] == "60"


def test_quoted_comma_is_not_a_separator() -> None:
    """private="Set-Cookie, Authorization" 是一个指令, 不能按逗号切开。"""
    got = parse_cache_control('private="Set-Cookie, Authorization", max-age=60')
    assert got["private"] == "Set-Cookie, Authorization"
    assert got["max-age"] == "60"
    assert len(got) == 2


def test_escaped_quote_inside_value() -> None:
    got = parse_cache_control('foo="a\\\\"b", max-age=5')
    assert got["foo"] == 'a"b'
    assert got["max-age"] == "5"


def test_empty_header() -> None:
    assert parse_cache_control("") == {}
    assert parse_cache_control("  ,  ") == {}


def test_quoted_number_kept_as_text() -> None:
    assert parse_cache_control('max-age="60"')["max-age"] == "60"


def test_duplicate_directive_last_wins() -> None:
    assert parse_cache_control("max-age=10, max-age=20")["max-age"] == "20"


def test_lifetime_max_age() -> None:
    assert freshness_lifetime(parse_cache_control("max-age=120")) == 120


def test_lifetime_none_without_max_age() -> None:
    assert freshness_lifetime(parse_cache_control("no-cache")) is None


def test_shared_cache_prefers_s_maxage() -> None:
    directives = parse_cache_control("max-age=60, s-maxage=300")
    assert freshness_lifetime(directives, shared=True) == 300
    assert freshness_lifetime(directives, shared=False) == 60


def test_shared_cache_falls_back_to_max_age() -> None:
    directives = parse_cache_control("max-age=60")
    assert freshness_lifetime(directives, shared=True) == 60


def test_negative_max_age_ignored() -> None:
    assert freshness_lifetime(parse_cache_control("max-age=-5")) is None


def test_is_fresh_strictly_less() -> None:
    directives = parse_cache_control("max-age=60")
    assert is_fresh(59, directives) is True
    assert is_fresh(60, directives) is False
    assert is_fresh(61, directives) is False


def test_is_fresh_without_lifetime() -> None:
    assert is_fresh(0, parse_cache_control("public")) is False
''',
    "tests/test_etag.py": '''import pytest

from cachectl import etag_matches, etag_strong_match, parse_etag


def test_parse_strong_etag() -> None:
    assert parse_etag('"abc"') == ('"abc"', False)


def test_parse_weak_etag() -> None:
    assert parse_etag('W/"abc"') == ('"abc"', True)


def test_weak_prefix_is_case_sensitive_in_grammar() -> None:
    """规范里是 W/ 大写; 小写 w/ 不是合法弱标签说明符。"""
    with pytest.raises(ValueError):
        parse_etag('w/"abc"')


def test_parse_etag_requires_quotes() -> None:
    with pytest.raises(ValueError):
        parse_etag("abc")


def test_weak_comparison_matches_ignoring_weak_flag() -> None:
    assert etag_matches('W/"1"', '"1"') is True
    assert etag_matches('"1"', 'W/"1"') is True


def test_weak_comparison_matches_both_weak() -> None:
    assert etag_matches('W/"1"', 'W/"1"') is True


def test_weak_comparison_rejects_different_tag() -> None:
    assert etag_matches('"1"', '"2"') is False


def test_star_matches_anything() -> None:
    assert etag_matches("*", '"anything"') is True


def test_list_of_etags() -> None:
    assert etag_matches('"a", "b", W/"c"', '"c"') is True
    assert etag_matches('"a", "b"', '"z"') is False


def test_commas_inside_etag_do_not_split() -> None:
    """不透明标签里允许出现逗号 —— 切分同样要看引号。"""
    assert etag_matches('"a,b", "c"', '"a,b"') is True


def test_strong_comparison_rejects_weak() -> None:
    assert etag_strong_match('W/"1"', '"1"') is False
    assert etag_strong_match('W/"1"', 'W/"1"') is False


def test_strong_comparison_accepts_identical() -> None:
    assert etag_strong_match('"1"', '"1"') is True
    assert etag_strong_match('"1"', '"2"') is False


def test_malformed_candidates_skipped() -> None:
    assert etag_matches('garbage, "ok"', '"ok"') is True
''',
}

CHALLENGE = {
    "target": "cachectl/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 cachectl/challenge.py 中实现 describe(value: str) -> str: "
        "用 cachectl.headers.parse_cache_control, 返回 'max-age=60, no-store' 这种按字典序拼接的摘要; "
        "无值指令只写名字; 空头返回 '(空)'。不得修改其他模块。"
    ),
    "tests_content": '''from cachectl.challenge import describe


def test_describe() -> None:
    assert describe("max-age=60, no-store") == "max-age=60, no-store"


def test_describe_empty() -> None:
    assert describe("") == "(空)"
''',
}
