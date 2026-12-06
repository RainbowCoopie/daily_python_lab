'''CSV 方言探测: 编码、分隔符、引号、有无表头 —— 用"试解析 + 一致性打分"而不是统计字符。

灵感来源:
- CPython 把 `csv.Sniffer` 重写成了**试解析**: 用真正的解析器把每种候选组合跑一遍,
  选"字段数最一致"的那个。旧实现靠"猜引号周围的字符"和"字符频率统计", 于是
  **引号里的逗号会赢过真正的分隔符** —— 这是被删掉的原因
  (https://github.com/python/cpython/pull/153694)
- csv-nose 实现的是表格一致性度量: 候选 = 11 个分隔符 × 3 种引号, 逐个试解析再打分
  (https://github.com/jqnatividad/csv-nose/blob/HEAD/docs/IMPLEMENTATION.md)
- 现实中的报错: 空文件、开头一堆注释行、前几行格式混乱, 都会让 sniff 抛
  "Could not determine delimiter" —— 所以必须有兜底, 不能让它把整批处理打断
  (https://www.volcengine.com/article/694770)
- 编码的常见做法: 先试 UTF-8, 失败再退回其他编码
  (https://stackoverflow.com/posts/58015013/revisions)

为什么值得单独做一层: 数据管道里"导入别人的 CSV"几乎是每天的事, 而文件来自各处:
财务系统导出 GBK 分号文件、Excel 另存为带 BOM 的逗号文件、某些系统用竖线分隔。
猜错分隔符的后果不是报错, 而是**整张表被读成一列**, 后面所有统计全错。
'''

SLUG = "dialect"
TITLE = "CSV 方言探测"
TAGS = ["CSV", "编码探测", "分隔符", "试解析"]
PKG = "dialect"
SUMMARY = "探测 CSV 的编码、分隔符、引号与表头: 用试解析比一致性, 而不是数逗号出现次数。"
STACK_NOTES = [
    "分隔符靠试解析打分: 用真解析器跑每个候选, 取字段数一致性最高的",
    "编码先看 BOM, 再试 utf-8, 失败退回 gbk —— 顺序决定中文会不会乱码",
    "任何一步都留兜底, 认不出就退回逗号 + UTF-8, 不让整批处理中断",
]
NOTES = """
核心是"试解析", 不是"统计"。这两者的差别在一个典型文件上就能看出来:

```
name,note
张三,"住在北京, 朝阳区"
```

如果按"哪个字符出现得多"来猜, 引号里的逗号会推高逗号的分值 —— 但更糟的情况是
某些文件里引号内的逗号比真分隔符还多, 于是猜成了别的字符。
试解析则不同: 用逗号切, 两行都是 2 个字段(引号被正确识别); 用别的字符切,
字段数会参差不齐。一致性直接暴露了真相。

**编码的顺序也重要**: 先查 BOM(最可靠), 再试 UTF-8(严格模式, 非法就失败),
最后退回 GBK。反过来先试 GBK 的话, 一段合法的 UTF-8 中文往往也能被 GBK "成功"解码 ——
只是解出乱码, 而且不会报错。这种沉默的错最难查。
"""

FILES = {
    "dialect/__init__.py": '''from .detect import Dialect, detect, guess_delimiter, guess_encoding, guess_has_header, read_table

__all__ = ["Dialect", "detect", "guess_encoding", "guess_delimiter", "guess_has_header", "read_table"]
''',
    "dialect/detect.py": '''# 方言探测: 编码 -> 分隔符 -> 表头。
from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass

CANDIDATES = (",", "\\t", ";", "|")
BOM_TABLE = (
    (b"\\xef\\xbb\\xbf", "utf-8-sig"),
    (b"\\xff\\xfe", "utf-16"),
    (b"\\xfe\\xff", "utf-16"),
)
FALLBACK_ENCODING = "utf-8"
FALLBACK_DELIMITER = ","
SAMPLE_LINES = 50


@dataclass(frozen=True)
class Dialect:
    encoding: str = FALLBACK_ENCODING
    delimiter: str = FALLBACK_DELIMITER
    has_header: bool = False


def guess_encoding(raw: bytes) -> str:
    """BOM 优先; 其次按严格模式试 UTF-8; 都不行退回 GBK。"""
    for bom, encoding in BOM_TABLE:
        if raw.startswith(bom):
            return encoding
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return "gbk"
    return FALLBACK_ENCODING


def _rows_for(sample: str, delimiter: str) -> list[list[str]]:
    reader = csv.reader(io.StringIO(sample), delimiter=delimiter)
    return [row for row in reader if row]


def _consistency(rows: list[list[str]]) -> tuple[float, int]:
    """返回(众数字段数占比, 众数字段数)。占比越高, 这个分隔符越像真的。"""
    if not rows:
        return 0.0, 0
    lengths = Counter(len(row) for row in rows)
    field_count, count = max(lengths.items(), key=lambda item: (item[1], item[0]))
    return count / len(rows), field_count


def guess_delimiter(sample: str, candidates: tuple[str, ...] = CANDIDATES) -> str:
    best = FALLBACK_DELIMITER
    best_score = 0.0
    best_fields = 0
    for delimiter in candidates:
        rows = _rows_for(sample, delimiter)
        score, fields = _consistency(rows)
        if fields < 2:
            continue                     # 切不出多列, 不可能是它
        if score > best_score or (score == best_score and fields > best_fields):
            best, best_score, best_fields = delimiter, score, fields
    return best


def _looks_numeric(text: str) -> bool:
    body = text.strip().replace(",", "").lstrip("+-")
    if not body:
        return False
    try:
        float(body)
    except ValueError:
        return False
    return True


def guess_has_header(rows: list[list[str]]) -> bool:
    """首行全非数字、且与其余行不重复 -> 当表头。"""
    if len(rows) < 2:
        return False
    first = rows[0]
    if any(_looks_numeric(cell) for cell in first if cell.strip()):
        return False
    return first not in rows[1:]


def _sample_text(raw: bytes, encoding: str) -> str:
    text = raw.decode(encoding, errors="replace")
    if text.startswith("\\ufeff"):
        text = text[1:]
    return "\\n".join(text.splitlines()[:SAMPLE_LINES])


def detect(raw: bytes) -> Dialect:
    encoding = guess_encoding(raw)
    sample = _sample_text(raw, encoding)
    delimiter = guess_delimiter(sample)
    rows = _rows_for(sample, delimiter)
    return Dialect(encoding=encoding, delimiter=delimiter, has_header=guess_has_header(rows))


def read_table(raw: bytes) -> list[dict[str, str]]:
    """按探测到的方言把整份数据读成字典列表。"""
    dialect = detect(raw)
    text = raw.decode(dialect.encoding, errors="replace").lstrip("\\ufeff")
    reader = csv.DictReader(io.StringIO(text), delimiter=dialect.delimiter)
    return [dict(row) for row in reader]
''',
    "tests/test_encoding.py": '''import pytest

from dialect import guess_encoding


def test_utf8_bom() -> None:
    assert guess_encoding(b"\\xef\\xbb\\xbfname\\n") == "utf-8-sig"


def test_utf16_bom() -> None:
    assert guess_encoding(b"\\xff\\xfea\\x00") == "utf-16"


def test_plain_utf8() -> None:
    assert guess_encoding("中文,值\\n".encode("utf-8")) == "utf-8"


def test_gbk_fallback() -> None:
    """GBK 中文不是合法 UTF-8 序列, 所以能可靠地退回。"""
    assert guess_encoding("中文,值\\n".encode("gbk")) == "gbk"


def test_ascii_is_utf8() -> None:
    assert guess_encoding(b"plain,ascii\\n") == "utf-8"


def test_empty_bytes() -> None:
    assert guess_encoding(b"") == "utf-8"


def test_bom_wins_over_content() -> None:
    payload = b"\\xef\\xbb\\xbf" + "中文".encode("utf-8")
    assert guess_encoding(payload) == "utf-8-sig"


def test_utf8_content_not_mistaken_for_gbk() -> None:
    """UTF-8 优先的直接理由: 反过来先用 GBK 会解出乱码且不报错。"""
    raw = "对账,金额\\n".encode("utf-8")
    assert guess_encoding(raw) == "utf-8"
    assert raw.decode("gbk", errors="replace") != "对账,金额\\n"
''',
    "tests/test_delimiter.py": '''import pytest

from dialect import detect, guess_delimiter, guess_has_header, read_table

COMMA = "name,age,city\\n张三,30,成都\\n李四,25,重庆\\n"
TAB = "name\\tage\\tcity\\n张三\\t30\\t成都\\n"
SEMI = "name;amount\\n张三;100\\n李四;200\\n"
PIPE = "id|value\\n1|foo\\n2|bar\\n"


@pytest.mark.parametrize(
    "sample,expected",
    [(COMMA, ","), (TAB, "\\t"), (SEMI, ";"), (PIPE, "|")],
)
def test_guess_delimiter(sample: str, expected: str) -> None:
    assert guess_delimiter(sample) == expected


def test_delimiter_inside_quotes_does_not_win() -> None:
    """旧启发式会在这里翻车: 引号里的逗号比真分隔符还多。"""
    sample = 'name,note\\n张三,"北京, 朝阳区"\\n李四,"上海, 浦东"\\n王五,"广州, 天河"\\n'
    assert guess_delimiter(sample) == ","


def test_single_column_falls_back_to_comma() -> None:
    assert guess_delimiter("onlyone\\nanother\\n") == ","


def test_empty_sample_falls_back() -> None:
    assert guess_delimiter("") == ","


def test_has_header_true() -> None:
    rows = [["name", "age"], ["张三", "30"]]
    assert guess_has_header(rows) is True


def test_has_header_false_when_first_row_numeric() -> None:
    rows = [["1", "2"], ["3", "4"]]
    assert guess_has_header(rows) is False


def test_has_header_false_for_single_row() -> None:
    assert guess_has_header([["name", "age"]]) is False


def test_has_header_false_when_first_row_repeats() -> None:
    rows = [["a", "b"], ["a", "b"]]
    assert guess_has_header(rows) is False


def test_detect_full() -> None:
    dialect = detect(SEMI.encode("utf-8"))
    assert dialect.encoding == "utf-8"
    assert dialect.delimiter == ";"
    assert dialect.has_header is True


def test_detect_gbk_file() -> None:
    dialect = detect(SEMI.encode("gbk"))
    assert dialect.encoding == "gbk"
    assert dialect.delimiter == ";"


def test_detect_bom_file() -> None:
    raw = b"\\xef\\xbb\\xbf" + COMMA.encode("utf-8")
    dialect = detect(raw)
    assert dialect.encoding == "utf-8-sig"
    assert dialect.delimiter == ","


def test_detect_empty_input_is_safe() -> None:
    dialect = detect(b"")
    assert dialect.delimiter == ","
    assert dialect.has_header is False


def test_read_table_roundtrip() -> None:
    rows = read_table(SEMI.encode("utf-8"))
    assert rows[0] == {"name": "张三", "amount": "100"}
    assert len(rows) == 2


def test_read_table_handles_bom() -> None:
    raw = b"\\xef\\xbb\\xbf" + COMMA.encode("utf-8")
    rows = read_table(raw)
    assert list(rows[0]) == ["name", "age", "city"]


def test_read_table_gbk() -> None:
    rows = read_table(SEMI.encode("gbk"))
    assert rows[1]["name"] == "李四"
''',
}

CHALLENGE = {
    "target": "dialect/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 dialect/challenge.py 中实现 describe(raw: bytes) -> str: "
        "用 dialect.detect.detect, 返回 'utf-8 / 分隔符 , / 有表头' 这种单行说明。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from dialect.challenge import describe


def test_describe() -> None:
    raw = "name;amount\\n张三;100\\n".encode("utf-8")
    assert describe(raw) == "utf-8 / 分隔符 ; / 有表头"


def test_describe_no_header() -> None:
    raw = "1,2\\n3,4\\n".encode("utf-8")
    assert describe(raw).endswith("无表头")
''',
}
