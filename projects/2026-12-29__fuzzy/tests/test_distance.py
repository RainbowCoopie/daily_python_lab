import pytest

from fuzzy import damerau_levenshtein, levenshtein, similarity


def test_identical() -> None:
    assert levenshtein("abc", "abc") == 0


def test_empty_vs_nonempty() -> None:
    assert levenshtein("", "abc") == 3
    assert levenshtein("abc", "") == 3


def test_both_empty() -> None:
    assert levenshtein("", "") == 0


def test_classic_kitten_sitting() -> None:
    assert levenshtein("kitten", "sitting") == 3


def test_single_substitution() -> None:
    assert levenshtein("flaw", "lawn") == 2


def test_symmetric() -> None:
    assert levenshtein("kitten", "sitting") == levenshtein("sitting", "kitten")


def test_cjk_characters_count_as_single_edits() -> None:
    assert levenshtein("对账完成", "对帐完成") == 1
    assert levenshtein("中文", "中文abc") == 3


def test_threshold_returns_sentinel_when_exceeded() -> None:
    assert levenshtein("kitten", "sitting", max_distance=2) == 3


def test_threshold_returns_exact_when_within() -> None:
    assert levenshtein("kitten", "sitting", max_distance=3) == 3


def test_threshold_zero_on_different_strings() -> None:
    assert levenshtein("abc", "abd", max_distance=0) == 1
    assert levenshtein("abc", "abc", max_distance=0) == 0


def test_length_difference_shortcut() -> None:
    assert levenshtein("abc", "abcdef", max_distance=1) == 2


def test_damerau_transposition_is_one_edit() -> None:
    assert damerau_levenshtein("ab", "ba") == 1
    assert levenshtein("ab", "ba") == 2


def test_damerau_matches_levenshtein_without_transpositions() -> None:
    assert damerau_levenshtein("kitten", "sitting") == 3


def test_damerau_identical_and_empty() -> None:
    assert damerau_levenshtein("abc", "abc") == 0
    assert damerau_levenshtein("", "abc") == 3


def test_damerau_symmetric() -> None:
    assert damerau_levenshtein("ca", "abc") == damerau_levenshtein("abc", "ca")


def test_similarity_identical() -> None:
    assert similarity("abc", "abc") == 1.0


def test_similarity_disjoint() -> None:
    assert similarity("abc", "xyz") == 0.0


def test_similarity_both_empty() -> None:
    assert similarity("", "") == 1.0


def test_similarity_values() -> None:
    assert similarity("abc", "abd") == pytest.approx(2 / 3)


def test_similarity_cjk() -> None:
    assert similarity("对账完成", "对帐完成") == pytest.approx(0.75)


def test_similarity_is_symmetric() -> None:
    assert similarity("hello", "hallo") == similarity("hallo", "hello")
