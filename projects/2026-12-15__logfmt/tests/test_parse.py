import pytest

from logfmt import format_line, parse_line, SyntaxError_


def test_basic_pairs() -> None:
    assert parse_line("level=info user=42") == {"level": "info", "user": "42"}


def test_quoted_value_with_space() -> None:
    assert parse_line('msg="hello world" level=info') == {"msg": "hello world", "level": "info"}


def test_bare_key_is_flag_true() -> None:
    assert parse_line("verbose level=info") == {"verbose": "true", "level": "info"}


def test_key_with_trailing_equals_is_empty() -> None:
    """key= 是空值, 与只有 key 的旗标不同。"""
    assert parse_line("k=") == {"k": ""}
    assert parse_line("k") == {"k": "true"}


def test_escapes_only_decoded_in_quoted_values() -> None:
    """这是整个格式最容易写错的地方: 裸值里的反斜杠是字面字符。"""
    assert parse_line("path=C:\\logs\\app.log") == {"path": "C:\\logs\\app.log"}
    assert parse_line('msg="a\\nb"') == {"msg": "a\nb"}


def test_quoted_escapes() -> None:
    assert parse_line('msg="tab\\there"') == {"msg": "tab\there"}


def test_quoted_quote_escape() -> None:
    assert parse_line('msg="say \\"hi\\""') == {"msg": 'say "hi"'}


def test_multiple_spaces_and_tabs() -> None:
    assert parse_line("a=1\t\tb=2") == {"a": "1", "b": "2"}


def test_empty_line() -> None:
    assert parse_line("") == {}


def test_trailing_garbage_after_quote_is_error() -> None:
    with pytest.raises(SyntaxError_):
        parse_line('msg="hello"world')


def test_unterminated_quote_is_error() -> None:
    with pytest.raises(SyntaxError_):
        parse_line('msg="hello')


def test_roundtrip_complex() -> None:
    fields = {
        "msg": 'say "hi"\nnext',
        "path": r"C:\logs\app.log",
        "n": 42,
        "empty": "",
    }
    line = format_line(fields)
    parsed = parse_line(line)
    assert parsed["msg"] == fields["msg"]
    assert parsed["path"] == fields["path"]
    assert parsed["n"] == "42"
    assert parsed["empty"] == ""
