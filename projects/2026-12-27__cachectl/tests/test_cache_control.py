import pytest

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
    got = parse_cache_control('foo="a\\"b", max-age=5')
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
