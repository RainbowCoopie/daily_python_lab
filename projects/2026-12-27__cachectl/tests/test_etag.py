import pytest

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
