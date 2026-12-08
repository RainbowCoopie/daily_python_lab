import pytest

from promptfill import PlaceholderError, placeholders


def test_lists_names_in_order() -> None:
    assert placeholders("{a} and {b}") == ["a", "b"]


def test_deduplicates() -> None:
    assert placeholders("{a}{b}{a}") == ["a", "b"]


def test_ignores_escaped_braces() -> None:
    assert placeholders("{{literal}} {real}") == ["real"]


def test_empty_template() -> None:
    assert placeholders("") == []


def test_no_placeholders() -> None:
    assert placeholders("plain text") == []


def test_cjk_names_supported() -> None:
    assert placeholders("{名称} 和 {日期}") == ["名称", "日期"]


@pytest.mark.parametrize(
    "template",
    ["{a.__class__}", "{a[0]}", "{a!r}", "{a:>10}", "{ }", "{}", "{0}"],
)
def test_value_access_syntax_is_rejected(template: str) -> None:
    """这些写法在 str.format 里能求值或取值, 这里一律拒绝(纯数字是位置参数, 也拒)。"""
    with pytest.raises(PlaceholderError):
        placeholders(template)


def test_unmatched_brace_is_treated_as_text() -> None:
    assert placeholders("just a { brace") == []
