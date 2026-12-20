import pytest

from chunker import SENTENCE_END, split_units


def test_splits_at_chinese_sentence_end() -> None:
    units = split_units("第一句。第二句！第三句？", 100)
    assert units == ["第一句。", "第二句！", "第三句？"]


def test_splits_at_english_sentence_end() -> None:
    """切点紧跟标点, 所以句末的空格会落到下一个单元的开头。"""
    units = split_units("Hello. World!", 100)
    assert units == ["Hello.", " World!"]


def test_splits_at_newline() -> None:
    units = split_units("line1\nline2\n", 100)
    assert units == ["line1\n", "line2\n"]


def test_no_punctuation_is_one_unit() -> None:
    assert split_units("没有标点的一段话", 100) == ["没有标点的一段话"]


def test_overlong_unit_is_hard_split() -> None:
    units = split_units("一二三四五六七八九十", 4)
    assert units == ["一二三四", "五六七八", "九十"]


def test_all_units_within_limit() -> None:
    text = "短句。还有一个特别特别特别长的没有标点的片段" * 3
    for unit in split_units(text, 8):
        assert len(unit) <= 8


def test_empty_text() -> None:
    assert split_units("", 10) == []


def test_whitespace_only_tail_dropped() -> None:
    assert split_units("abc。   ", 10) == ["abc。"]


def test_invalid_max_len() -> None:
    with pytest.raises(ValueError):
        split_units("abc", 0)


def test_sentence_end_chars_documented() -> None:
    assert "。" in SENTENCE_END and "!" in SENTENCE_END and "\n" in SENTENCE_END
