import pytest

from logfmt import format_line


def test_simple_fields() -> None:
    assert format_line({"level": "info", "user": 42}) == "level=info user=42"


def test_value_with_space_is_quoted() -> None:
    assert format_line({"msg": "hello world"}) == 'msg="hello world"'


def test_value_with_equals_is_quoted() -> None:
    assert format_line({"expr": "a=b"}) == 'expr="a=b"'


def test_quotes_are_escaped() -> None:
    assert format_line({"msg": 'say "hi"'}) == 'msg="say \\"hi\\""'


def test_newlines_escaped() -> None:
    assert format_line({"msg": "a\nb"}) == 'msg="a\\nb"'


def test_backslash_alone_does_not_force_quotes() -> None:
    """go-logfmt 的做法: 反斜杠不是必须加引号的字符, 否则 Windows 路径会变得很怪。"""
    assert format_line({"path": r"C:\logs\app.log"}) == "path=C:\\logs\\app.log"


def test_empty_value() -> None:
    assert format_line({"k": ""}) == "k="


def test_none_becomes_empty() -> None:
    assert format_line({"k": None}) == "k="


def test_bool_true_renders_as_true() -> None:
    assert format_line({"ok": True}) == "ok=true"


def test_invalid_key_rejected() -> None:
    with pytest.raises(ValueError):
        format_line({"a b": 1})
    with pytest.raises(ValueError):
        format_line({"a=b": 1})
