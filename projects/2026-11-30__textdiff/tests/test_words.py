import pytest

from textdiff import diff_words, render_inline, similarity, split_words


def test_split_english_words() -> None:
    assert split_words("hello world") == ["hello", " ", "world"]


def test_split_cjk_per_character() -> None:
    """中文没有词边界, 按字切才能定位改动。"""
    assert split_words("你好世界") == ["你", "好", "世", "界"]


def test_split_mixed() -> None:
    assert split_words("你好 world!") == ["你", "好", " ", "world", "!"]


def test_split_keeps_punctuation_separate() -> None:
    assert split_words("a,b") == ["a", ",", "b"]


def test_split_empty() -> None:
    assert split_words("") == []


def test_diff_words_identical() -> None:
    segments = diff_words("abc", "abc")
    assert [(s.kind, s.text) for s in segments] == [("equal", "abc")]


def test_diff_words_cjk_change_located_per_char() -> None:
    segments = diff_words("你好世界", "你好地球")
    kinds = [(s.kind, s.text) for s in segments]
    assert kinds == [("equal", "你好"), ("delete", "世界"), ("insert", "地球")]


def test_diff_words_space_stays_in_equal_run() -> None:
    """空格单独成 token 的好处: 它待在"未改变"那一段里, 不会被当成改动反复刷。"""
    segments = diff_words("a b", "a c")
    assert [(s.kind, s.text) for s in segments] == [
        ("equal", "a "),
        ("delete", "b"),
        ("insert", "c"),
    ]


def test_render_inline_marks_changes() -> None:
    assert render_inline("你好世界", "你好地球") == "你好[-世界-]{+地球+}"


def test_render_inline_unchanged() -> None:
    assert render_inline("abc", "abc") == "abc"


def test_render_inline_preserves_whitespace() -> None:
    assert render_inline("a b", "a b") == "a b"


def test_similarity_range() -> None:
    assert similarity("abc", "abc") == 1.0
    assert similarity("abc", "xyz") == 0.0
    assert 0.0 < similarity("abcd", "abce") < 1.0


def test_similarity_handles_empty() -> None:
    assert similarity("", "") == 1.0
    assert similarity("", "x") == 0.0


def test_segments_reassemble_input() -> None:
    old, new = "数据管道调度", "数据管道调优"
    kept = "".join(s.text for s in diff_words(old, new) if s.kind != "insert")
    assert kept == old
