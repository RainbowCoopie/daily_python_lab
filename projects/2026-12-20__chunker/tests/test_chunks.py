import pytest

from chunker import split_chunks


def test_short_text_is_one_chunk() -> None:
    assert split_chunks("短文本。", 50) == ["短文本。"]


def test_empty_text() -> None:
    assert split_chunks("", 10) == []
    assert split_chunks("   ", 10) == []


def test_every_chunk_within_limit() -> None:
    text = "这是一句话。这是一句话。这是一句话。这是一句话。"
    for chunk in split_chunks(text, 10):
        assert len(chunk) <= 10


def test_prefers_sentence_boundaries() -> None:
    """上限 12 能装两句(每句 5 字符)但装不下三句 —— 不会把第三句劈开。"""
    text = "第一句话。第二句话。第三句话。"
    chunks = split_chunks(text, 12)
    assert chunks == ["第一句话。第二句话。", "第三句话。"]


def test_no_punctuation_long_text_is_hard_split() -> None:
    chunks = split_chunks("a" * 25, 10)
    assert [len(c) for c in chunks] == [10, 10, 5]


def test_no_data_is_lost_without_overlap() -> None:
    text = "第一句。第二句。第三句。第四句。第五句。"
    chunks = split_chunks(text, 12)
    assert "".join(chunks) == text


def test_overlap_repeats_tail_units() -> None:
    text = "AAAAAA。" * 6            # 每句 7 个字符
    chunks = split_chunks(text, 21, overlap=7)
    assert chunks[1].startswith("AAAAAA。")


def test_overlap_is_bounded() -> None:
    text = "第一句。第二句。第三句。第四句。"
    chunks = split_chunks(text, 12, overlap=6)
    for chunk in chunks:
        assert len(chunk) <= 12


def test_overlap_zero_by_default() -> None:
    text = "第一句。第二句。第三句。"
    assert split_chunks(text, 12) == split_chunks(text, 12, overlap=0)


def test_overlap_must_be_smaller_than_max_len() -> None:
    with pytest.raises(ValueError):
        split_chunks("abc。", 10, overlap=10)
    with pytest.raises(ValueError):
        split_chunks("abc。", 10, overlap=-1)


def test_invalid_max_len() -> None:
    with pytest.raises(ValueError):
        split_chunks("abc。", 0)


def test_terminates_with_large_overlap() -> None:
    """overlap 很大时也要能停下来, 不能一直回退到同一个起点。"""
    text = "aaaa。bbbb。cccc。"
    chunks = split_chunks(text, 6, overlap=5)
    assert chunks
    assert all(len(chunk) <= 6 for chunk in chunks)


def test_cjk_punctuation_recognised() -> None:
    text = "他说：你好！然后走了？是的。"
    chunks = split_chunks(text, 8)
    assert len(chunks) >= 2
    assert chunks[0].endswith("！")
