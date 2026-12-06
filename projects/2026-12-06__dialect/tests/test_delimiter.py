import pytest

from dialect import detect, guess_delimiter, guess_has_header, read_table

COMMA = "name,age,city\n张三,30,成都\n李四,25,重庆\n"
TAB = "name\tage\tcity\n张三\t30\t成都\n"
SEMI = "name;amount\n张三;100\n李四;200\n"
PIPE = "id|value\n1|foo\n2|bar\n"


@pytest.mark.parametrize(
    "sample,expected",
    [(COMMA, ","), (TAB, "\t"), (SEMI, ";"), (PIPE, "|")],
)
def test_guess_delimiter(sample: str, expected: str) -> None:
    assert guess_delimiter(sample) == expected


def test_delimiter_inside_quotes_does_not_win() -> None:
    """旧启发式会在这里翻车: 引号里的逗号比真分隔符还多。"""
    sample = 'name,note\n张三,"北京, 朝阳区"\n李四,"上海, 浦东"\n王五,"广州, 天河"\n'
    assert guess_delimiter(sample) == ","


def test_single_column_falls_back_to_comma() -> None:
    assert guess_delimiter("onlyone\nanother\n") == ","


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
    raw = b"\xef\xbb\xbf" + COMMA.encode("utf-8")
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
    raw = b"\xef\xbb\xbf" + COMMA.encode("utf-8")
    rows = read_table(raw)
    assert list(rows[0]) == ["name", "age", "city"]


def test_read_table_gbk() -> None:
    rows = read_table(SEMI.encode("gbk"))
    assert rows[1]["name"] == "李四"
