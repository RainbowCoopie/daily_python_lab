'''文本差异: 行级统一格式 + 词级内联高亮, 词级切分对中文按字、对英文按词。

灵感来源:
- difflib 文档里一句要紧的话: 它生成的 diff **并不声称是最小 diff**, 因为最小 diff
  往往反直觉 —— 它会为了凑出"更少的差异块"而在相隔很多页的偶然匹配处对齐
  (https://docs.python.org/zh-cn/3.14/library/difflib.html)
- 统一 diff 的块头格式: `@@ -旧起始,旧行数 +新起始,新行数 @@`
  (https://pkg.go.dev/github.com/IgorBayerl/nanovision@v0.1.1/internal/diff)
- 中文比对的实际问题: 没有空格可以切词, 所以按"词"比会退化成整行加减;
  按字比才有意义, 而 difflib 对中文比对的鲁棒性来自它比较的是序列而非行边界
  (https://global.php.cn/zh-tw/faq/1797082114.html)

为什么值得单独做一层: 比对全家桶里已有文件级(dirdigest)和 JSON 级(structdiff),
缺的是纯文本这一档。而中文文本的难点在"词级"那一步 —— 直接按空格 split 会让整段中文
变成一个 token, 于是任何微小的改动都退化成"整行全删全加", 失去定位能力。
'''

SLUG = "textdiff"
TITLE = "文本差异（行级 + 词级）"
TAGS = ["diff", "中文切分", "统一格式", "difflib"]
PKG = "textdiff"
SUMMARY = "行级统一 diff 与词级内联高亮; 中文按字切、英文按词切, 让中文的改动也能定位到字。"
STACK_NOTES = [
    "词级切分区分三类字符: 汉字逐字、ASCII 字母数字成词、其余(空白与标点)单独成 token",
    "行级比对用 difflib 做对齐, 自己拼统一格式的块头, 便于精确断言",
    "相邻改动间距不超过 2×context 时合并成一个 hunk, 否则拆成两个",
]
NOTES = """
三个实现决定:

1. **对齐交给 difflib, 格式自己拼**。`SequenceMatcher.get_opcodes()` 给出的是可靠的
   对齐结果; 但 `unified_diff()` 的输出受换行符影响且不易精确断言, 所以这里只用它的对齐,
   块头(`@@ -a,b +c,d @@`)自己算。
2. **词级切分按字符类别**。汉字逐字切, 因为中文没有词边界; ASCII 的字母数字串整体成词,
   因为按字母切会产生大量无意义的碎块; 空白与标点各自单独成 token, 这样内联渲染能原样复原。
3. **不做"最小 diff"**。difflib 的选择是有道理的: 追求最少差异块, 会为了匹配远方的
   巧合段落而把连续改动拆得七零八落, 读起来更费劲。这里的取舍与它一致。
"""

FILES = {
    "textdiff/__init__.py": '''from .lines import LineOp, diff_lines, format_unified
from .words import Segment, diff_words, render_inline, similarity, split_words

__all__ = [
    "LineOp",
    "diff_lines",
    "format_unified",
    "Segment",
    "split_words",
    "diff_words",
    "render_inline",
    "similarity",
]
''',
    "textdiff/words.py": '''# 词级比对: 中文按字, 英文按词。
from __future__ import annotations

import difflib
from dataclasses import dataclass

_CJK_RANGES = ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF))


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return any(low <= code <= high for low, high in _CJK_RANGES)


def split_words(text: str) -> list[str]:
    """切成词: 汉字逐字, ASCII 字母数字成词, 其余字符各自成 token。"""
    tokens: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            tokens.append("".join(buffer))
            buffer.clear()

    for ch in str(text):
        if _is_cjk(ch):
            flush()
            tokens.append(ch)
        elif ch.isascii() and ch.isalnum():
            buffer.append(ch)
        else:
            flush()
            tokens.append(ch)
    flush()
    return tokens


@dataclass(frozen=True)
class Segment:
    kind: str   # equal / delete / insert
    text: str


def diff_words(old: str, new: str) -> list[Segment]:
    left, right = split_words(old), split_words(new)
    matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
    segments: list[Segment] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            segments.append(Segment("equal", "".join(left[i1:i2])))
        elif tag == "delete":
            segments.append(Segment("delete", "".join(left[i1:i2])))
        elif tag == "insert":
            segments.append(Segment("insert", "".join(right[j1:j2])))
        else:
            if i1 != i2:
                segments.append(Segment("delete", "".join(left[i1:i2])))
            if j1 != j2:
                segments.append(Segment("insert", "".join(right[j1:j2])))
    return segments


def render_inline(old: str, new: str) -> str:
    """内联渲染: 未变的原样输出, 删除用 [- -] 包, 新增用 {+ +} 包。"""
    parts: list[str] = []
    for segment in diff_words(old, new):
        if segment.kind == "equal":
            parts.append(segment.text)
        elif segment.kind == "delete":
            parts.append("[-" + segment.text + "-]")
        else:
            parts.append("{+" + segment.text + "+}")
    return "".join(parts)


def similarity(old: str, new: str) -> float:
    matcher = difflib.SequenceMatcher(None, str(old), str(new), autojunk=False)
    return matcher.ratio()
''',
    "textdiff/lines.py": '''# 行级比对与统一格式输出。
from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class LineOp:
    kind: str                 # equal / delete / insert
    old_no: int | None
    new_no: int | None
    text: str


def diff_lines(old: Sequence[str], new: Sequence[str]) -> list[LineOp]:
    matcher = difflib.SequenceMatcher(None, list(old), list(new), autojunk=False)
    ops: list[LineOp] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                ops.append(LineOp("equal", i1 + offset + 1, j1 + offset + 1, old[i1 + offset]))
        elif tag == "delete":
            for offset in range(i2 - i1):
                ops.append(LineOp("delete", i1 + offset + 1, None, old[i1 + offset]))
        elif tag == "insert":
            for offset in range(j2 - j1):
                ops.append(LineOp("insert", None, j1 + offset + 1, new[j1 + offset]))
        else:
            for offset in range(i2 - i1):
                ops.append(LineOp("delete", i1 + offset + 1, None, old[i1 + offset]))
            for offset in range(j2 - j1):
                ops.append(LineOp("insert", None, j1 + offset + 1, new[j1 + offset]))
    return ops


def _hunks(ops: list[LineOp], context: int) -> list[list[int]]:
    """把改动位置分组: 相邻改动的间距不超过 2*context 就并成一个块。"""
    changed = [index for index, op in enumerate(ops) if op.kind != "equal"]
    groups: list[list[int]] = []
    for index in changed:
        if groups and index - groups[-1][-1] <= 2 * context:
            groups[-1].append(index)
        else:
            groups.append([index])
    return groups


def format_unified(
    old: Sequence[str],
    new: Sequence[str],
    *,
    name_a: str = "a",
    name_b: str = "b",
    context: int = 3,
) -> str:
    """输出统一 diff; 没有差异时返回空字符串。"""
    if context < 0:
        raise ValueError("context 不能为负")
    ops = diff_lines(old, new)
    groups = _hunks(ops, context)
    if not groups:
        return ""

    lines = [f"--- {name_a}", f"+++ {name_b}"]
    for group in groups:
        start = max(0, group[0] - context)
        end = min(len(ops), group[-1] + context + 1)
        chunk = ops[start:end]

        old_numbers = [op.old_no for op in chunk if op.old_no is not None]
        new_numbers = [op.new_no for op in chunk if op.new_no is not None]
        old_start = old_numbers[0] if old_numbers else _previous_old(ops, start)
        new_start = new_numbers[0] if new_numbers else _previous_new(ops, start)
        lines.append(f"@@ -{old_start},{len(old_numbers)} +{new_start},{len(new_numbers)} @@")
        for op in chunk:
            prefix = {"equal": " ", "delete": "-", "insert": "+"}[op.kind]
            lines.append(prefix + op.text)
    return "\\n".join(lines)


def _previous_old(ops: list[LineOp], start: int) -> int:
    for index in range(start - 1, -1, -1):
        if ops[index].old_no is not None:
            return ops[index].old_no
    return 0


def _previous_new(ops: list[LineOp], start: int) -> int:
    for index in range(start - 1, -1, -1):
        if ops[index].new_no is not None:
            return ops[index].new_no
    return 0
''',
    "tests/test_words.py": '''import pytest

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
''',
    "tests/test_lines.py": '''import pytest

from textdiff import diff_lines, format_unified


def test_identical_lines() -> None:
    ops = diff_lines(["a", "b"], ["a", "b"])
    assert [(op.kind, op.old_no, op.new_no) for op in ops] == [("equal", 1, 1), ("equal", 2, 2)]


def test_insert_line_numbers() -> None:
    ops = diff_lines(["a", "c"], ["a", "b", "c"])
    assert [(op.kind, op.old_no, op.new_no) for op in ops] == [
        ("equal", 1, 1),
        ("insert", None, 2),
        ("equal", 2, 3),
    ]


def test_delete_line_numbers() -> None:
    ops = diff_lines(["a", "b", "c"], ["a", "c"])
    assert [(op.kind, op.old_no, op.new_no) for op in ops] == [
        ("equal", 1, 1),
        ("delete", 2, None),
        ("equal", 3, 2),
    ]


def test_replace_becomes_delete_plus_insert() -> None:
    ops = diff_lines(["a"], ["b"])
    assert [op.kind for op in ops] == ["delete", "insert"]


def test_format_no_changes_is_empty() -> None:
    assert format_unified(["a"], ["a"]) == ""


def test_format_simple_change() -> None:
    text = format_unified(["one", "two", "three"], ["one", "TWO", "three"])
    lines = text.splitlines()
    assert lines[0] == "--- a"
    assert lines[1] == "+++ b"
    assert lines[2] == "@@ -1,3 +1,3 @@"
    assert lines[3] == " one"
    assert lines[4] == "-two"
    assert lines[5] == "+TWO"
    assert lines[6] == " three"


def test_context_truncation() -> None:
    old = [f"line{i}" for i in range(1, 21)]
    new = list(old)
    new[1] = "CHANGED-A"
    new[18] = "CHANGED-B"
    text = format_unified(old, new, context=1)
    headers = [line for line in text.splitlines() if line.startswith("@@")]
    assert len(headers) == 2


def test_nearby_changes_share_one_hunk() -> None:
    old = [f"line{i}" for i in range(1, 11)]
    new = list(old)
    new[4] = "X"
    new[6] = "Y"
    text = format_unified(old, new, context=3)
    headers = [line for line in text.splitlines() if line.startswith("@@")]
    assert len(headers) == 1


def test_names_in_header() -> None:
    text = format_unified(["a"], ["b"], name_a="old.txt", name_b="new.txt")
    assert text.splitlines()[0] == "--- old.txt"
    assert text.splitlines()[1] == "+++ new.txt"


def test_context_validation() -> None:
    with pytest.raises(ValueError):
        format_unified(["a"], ["b"], context=-1)


def test_pure_insertion_hunk_header() -> None:
    text = format_unified(["a"], ["a", "b"])
    assert "@@ -1,1 +1,2 @@" in text
''',
}

CHALLENGE = {
    "target": "textdiff/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 textdiff/challenge.py 中实现 describe(old, new) -> str: "
        "用 textdiff.lines.diff_lines 统计增删行数, 返回 '新增 X 行, 删除 Y 行, 相似度 0.87'; "
        "相似度用 textdiff.words.similarity 保留两位小数。不得修改其他模块。"
    ),
    "tests_content": '''from textdiff.challenge import describe


def test_identical() -> None:
    assert describe(["a"], ["a"]) == "新增 0 行, 删除 0 行, 相似度 1.00"


def test_change() -> None:
    line = describe(["a", "b"], ["a", "c"])
    assert "新增 1 行" in line
    assert "删除 1 行" in line
''',
}
