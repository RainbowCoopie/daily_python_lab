import pytest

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
