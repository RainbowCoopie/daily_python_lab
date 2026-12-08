import pytest

from promptfill import PlaceholderError, render, validate


def test_basic_render() -> None:
    assert render("{name} 有 {count} 条", {"name": "报表", "count": 3}) == "报表 有 3 条"


def test_repeated_placeholder() -> None:
    assert render("{x}-{x}", {"x": "a"}) == "a-a"


def test_escaped_braces_are_literal() -> None:
    assert render("{{not a var}} {real}", {"real": 1}) == "{not a var} 1"


def test_non_string_values_are_stringified() -> None:
    assert render("{n}", {"n": 1.5}) == "1.5"


def test_missing_variable_raises_and_lists_all() -> None:
    """一次报全: 三个缺两个, 报错信息里两个都要出现。"""
    with pytest.raises(PlaceholderError) as excinfo:
        render("{a} {b} {c}", {"b": 1})
    message = str(excinfo.value)
    assert "a" in message and "c" in message
    assert "b," not in message


def test_validate_returns_all_missing() -> None:
    assert validate("{a} {b} {c}", {"b": 1}) == ["a", "c"]


def test_validate_when_complete() -> None:
    assert validate("{a}", {"a": 1}) == []


def test_lenient_mode_keeps_placeholder() -> None:
    assert render("{a} {b}", {"a": 1}, strict=False) == "1 {b}"


def test_lenient_mode_still_rejects_bad_syntax() -> None:
    with pytest.raises(PlaceholderError):
        render("{a.__class__}", {"a": 1}, strict=False)


def test_cjk_placeholder() -> None:
    assert render("{客户} 的对账已完成", {"客户": "张三"}) == "张三 的对账已完成"


def test_empty_template() -> None:
    assert render("", {}) == ""


def test_placeholders_inside_sentences() -> None:
    template = "请以 JSON 输出: {schema}。字段 {field} 必填。"
    assert render(template, {"schema": "{}", "field": "id"}) == "请以 JSON 输出: {}。字段 id 必填。"


def test_braces_in_values_are_not_reparsed() -> None:
    """值里的花括号不会再被当占位符处理 —— 这一点与 format 相同, 也应当如此。"""
    assert render("{x}", {"x": "{y}"}) == "{y}"
