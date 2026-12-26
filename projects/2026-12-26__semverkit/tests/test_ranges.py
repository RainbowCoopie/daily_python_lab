import pytest

from semverkit import matches, parse


def test_star_matches_anything() -> None:
    assert matches("1.2.3", "*") is True
    assert matches("9.9.9", "") is True


def test_empty_range_matches_anything() -> None:
    assert matches(parse("1.2.3"), "") is True


def test_exact() -> None:
    assert matches("1.2.3", "=1.2.3") is True
    assert matches("1.2.4", "=1.2.3") is False


def test_greater_than() -> None:
    assert matches("1.2.4", ">1.2.3") is True
    assert matches("1.2.3", ">1.2.3") is False


def test_greater_or_equal() -> None:
    assert matches("1.2.3", ">=1.2.3") is True
    assert matches("1.2.2", ">=1.2.3") is False


def test_prerelease_compared_by_plain_precedence_in_ranges() -> None:
    """本模块的范围判定用普通优先级比较: 1.3.0-rc.1 > 1.2.3, 所以落在 >=1.2.3 里。

    (npm 的 semver 默认不会让预发布版本匹配范围, 那是另一层策略; 这里不模仿。)
    """
    assert matches("1.3.0-rc.1", ">=1.2.3") is True


def test_caret_same_major() -> None:
    assert matches("1.2.3", "^1.2.3") is True
    assert matches("1.9.0", "^1.2.3") is True
    assert matches("2.0.0", "^1.2.3") is False
    assert matches("1.2.2", "^1.2.3") is False


def test_caret_zero_major() -> None:
    assert matches("0.2.5", "^0.2.3") is True
    assert matches("0.3.0", "^0.2.3") is False


def test_caret_zero_zero_patch() -> None:
    assert matches("0.0.3", "^0.0.3") is True
    assert matches("0.0.4", "^0.0.3") is False


def test_tilde_same_minor() -> None:
    assert matches("1.2.9", "~1.2.3") is True
    assert matches("1.3.0", "~1.2.3") is False
    assert matches("1.2.2", "~1.2.3") is False


def test_combined_range() -> None:
    assert matches("1.5.0", ">=1.0.0 <2.0.0") is True
    assert matches("2.0.0", ">=1.0.0 <2.0.0") is False
    assert matches("0.9.0", ">=1.0.0 <2.0.0") is False


def test_matches_accepts_version_object() -> None:
    assert matches(parse("1.2.3"), "~1.2") is True


def test_prerelease_of_same_version_below_exact() -> None:
    assert matches("1.2.3-rc.1", "=1.2.3") is False


def test_build_metadata_ignored_in_range() -> None:
    assert matches("1.2.3+build.1", "=1.2.3") is True
