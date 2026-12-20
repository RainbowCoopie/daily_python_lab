'''文本分块: 给 RAG 用的切分器, 尽量按句子边界切, 超长句子再硬切。

灵感来源:
- Azure 的分块指引: 固定大小分块 + 10~15% 重叠, 或按句子/标题等结构切;
  重叠不是必须的, 取决于内容是否本身"难以用一个向量表达"
  (https://learn.microsoft.com/zh-cn/azure/search/vector-search-how-to-chunk-documents)
- 重叠的隐性开销: 相邻块共享的 token 会被重复嵌入、重复存储, 检索时同一段落的近似重复块
  会挤掉多样化结果; **步长 = 块大小 − 重叠**
  (https://cloud.tencent.com.cn/developer/article/2631839)
- 一份系统性实验的结论值得记住: 在它的设置下, **重叠没有可测收益却增加了索引成本**,
  而句子分块是性价比最高的做法
  (https://arxiv.org/html/2601.14123)
- 一个真实的修复: 分块器不认 CJK 标点, 于是整段中文成了不可切分的一块
  (https://github.com/HKUDS/LightRAG/pull/3050)

为什么值得单独做一层: 分块是 RAG 质量的第一道工序。切错了两头都糟: 块太大塞爆上下文、
块太小失去上下文; 重叠太大反而让检索被重复内容淹没。本模块把尺寸上限做硬保证,
把边界尽量落在句末, 并把重叠做成显式参数(默认 0)。
'''

SLUG = "chunker"
TITLE = "RAG 文本分块"
TAGS = ["RAG", "分块", "中文句子边界", "重叠控制"]
PKG = "chunker"
SUMMARY = "按句子边界切块、超长句硬切兜底、可选重叠; 保证每块长度不超过上限, 中文标点也认。"
STACK_NOTES = [
    "切分单位是句子(。！？；及 . ! ? 与换行), 不认中文标点就会整段变一块",
    "任何超过上限的句子会被硬切成多段 —— 尺寸上限是硬保证, 不是「通常如此」",
    "重叠默认 0: 实验显示它常常只增加成本、制造近似重复块; 需要时才按句子对齐地叠",
]
NOTES = """
**边界选择**: 优先在句末标点后切。中文的 `。！？；` 与英文的 `. ! ?` 都算句末,
换行也算 —— 因为不从换行切, 整篇 Markdown 会变成一个单元。

**硬上限**: 如果一句话本身就超过上限(比如一大串没有标点的表格行), 那就硬切。
尺寸上限必须硬保证: 让块超限去"保住语义", 模型那边会直接截断, 反而丢掉整段。

**重叠怎么做**: 按**句子单位**回退, 不是按字符回退 —— 从块尾往前整句地拿, 只要总长不超过
overlap 参数, 就把它们放到下一块开头。这样重叠边界也落在句子上, 不会把一句话从中间劈开。

**重叠默认关**: 有一份系统性实验的结论是, 在它的设置下重叠没有可测收益却增加成本;
而重叠的代价是实打实的 —— 相邻块重复嵌入重复存储, 检索时近似重复块会挤掉多样化结果。
所以这里默认 0, 由调用方按需开启(比如边界附近的关键句容易被切断时)。
"""

FILES = {
    "chunker/__init__.py": '''from .split import SENTENCE_END, split_chunks, split_units

__all__ = ["SENTENCE_END", "split_units", "split_chunks"]
''',
    "chunker/split.py": '''# 分块: 按句子切, 超长硬切, 可选按句子回退重叠。
from __future__ import annotations

SENTENCE_END = "。！？；.!?\\n"


def split_units(text: str, max_len: int) -> list[str]:
    """切成句子级单元; 任何超过 max_len 的单元会被硬切成若干段。"""
    if max_len < 1:
        raise ValueError("max_len 必须为正")
    units: list[str] = []
    buffer = ""
    for char in text:
        buffer += char
        if char in SENTENCE_END:
            units.append(buffer)
            buffer = ""
    if buffer.strip():
        units.append(buffer)

    result: list[str] = []
    for unit in units:
        while len(unit) > max_len:
            result.append(unit[:max_len])
            unit = unit[max_len:]
        if unit:
            result.append(unit)
    return result


def split_chunks(text: str, max_len: int, overlap: int = 0) -> list[str]:
    """把文本切成不超过 max_len 的块; overlap 按整句回退。"""
    if max_len < 1:
        raise ValueError("max_len 必须为正")
    if overlap < 0:
        raise ValueError("overlap 不能为负")
    if overlap >= max_len:
        raise ValueError("overlap 必须小于 max_len, 否则步长为 0 会死循环")

    body = str(text).strip()
    if not body:
        return []
    units = split_units(body, max_len)

    chunks: list[str] = []
    start = 0
    total_units = len(units)
    while start < total_units:
        current: list[str] = []
        size = 0
        index = start
        while index < total_units and size + len(units[index]) <= max_len:
            current.append(units[index])
            size += len(units[index])
            index += 1
        if not current:
            current = [units[index]]
            index += 1
        chunks.append("".join(current))

        if index >= total_units:
            break

        next_start = index
        if overlap > 0:
            back = 0
            taken = 0
            cursor = index - 1
            while cursor >= start and taken + len(units[cursor]) <= overlap:
                taken += len(units[cursor])
                back += 1
                cursor -= 1
            # 不能把起点退回到本次的起点甚至更前, 否则会无限循环
            if back and index - back > start:
                next_start = index - back
        start = next_start

    return chunks
''',
    "tests/test_units.py": '''import pytest

from chunker import SENTENCE_END, split_units


def test_splits_at_chinese_sentence_end() -> None:
    units = split_units("第一句。第二句！第三句？", 100)
    assert units == ["第一句。", "第二句！", "第三句？"]


def test_splits_at_english_sentence_end() -> None:
    """切点紧跟标点, 所以句末的空格会落到下一个单元的开头。"""
    units = split_units("Hello. World!", 100)
    assert units == ["Hello.", " World!"]


def test_splits_at_newline() -> None:
    units = split_units("line1\\nline2\\n", 100)
    assert units == ["line1\\n", "line2\\n"]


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
    assert "。" in SENTENCE_END and "!" in SENTENCE_END and "\\n" in SENTENCE_END
''',
    "tests/test_chunks.py": '''import pytest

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
''',
}

CHALLENGE = {
    "target": "chunker/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 chunker/challenge.py 中实现 stats(text, max_len) -> str: "
        "用 chunker.split.split_chunks 分块, 返回 '共 3 块, 最长 12 字符'; 空文本返回 '共 0 块'。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from chunker.challenge import stats


def test_stats() -> None:
    assert stats("第一句。第二句。", 5) == "共 2 块, 最长 5 字符"


def test_empty() -> None:
    assert stats("", 10) == "共 0 块"
''',
}
