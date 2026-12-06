# 方言探测: 编码 -> 分隔符 -> 表头。
from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass

CANDIDATES = (",", "\t", ";", "|")
BOM_TABLE = (
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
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
    if text.startswith("\ufeff"):
        text = text[1:]
    return "\n".join(text.splitlines()[:SAMPLE_LINES])


def detect(raw: bytes) -> Dialect:
    encoding = guess_encoding(raw)
    sample = _sample_text(raw, encoding)
    delimiter = guess_delimiter(sample)
    rows = _rows_for(sample, delimiter)
    return Dialect(encoding=encoding, delimiter=delimiter, has_header=guess_has_header(rows))


def read_table(raw: bytes) -> list[dict[str, str]]:
    """按探测到的方言把整份数据读成字典列表。"""
    dialect = detect(raw)
    text = raw.decode(dialect.encoding, errors="replace").lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(text), delimiter=dialect.delimiter)
    return [dict(row) for row in reader]
