import pytest

from redos import analyze, risk_level, star_height


@pytest.mark.parametrize(
    "pattern",
    [r"^[a-z]+$", r"\d{3}-\d{4}", r"^(abc)$", r"(a|b)", r"^\w+@\w+\.com$", r"[(]a[)]"],
)
def test_safe_patterns_have_no_findings(pattern: str) -> None:
    assert analyze(pattern) == []
    assert risk_level(pattern) == "none"


@pytest.mark.parametrize(
    "pattern",
    ["(a+)+", "(a*)*", r"(\w+\s?)*", "([a-z]+)*", "(.*a){10}"],
)
def test_nested_quantifiers_flagged(pattern: str) -> None:
    findings = analyze(pattern)
    assert any(item.kind == "nested_quantifier" for item in findings)
    assert risk_level(pattern) == "high"


def test_bounded_outer_quantifier_still_nested() -> None:
    """(.*a){10} 的外层虽然最多十次, 内层的 .* 仍会为每种分割重试。"""
    assert risk_level("(.*a){10}") == "high"


def test_ambiguous_alternation_flagged() -> None:
    findings = analyze("(a|aa)+")
    assert any(item.kind == "ambiguous_alternation" for item in findings)


def test_disjoint_alternation_is_fine() -> None:
    assert analyze("(cat|dog)+") == []


def test_character_class_contents_are_ignored() -> None:
    """字符类里的 * 和括号不是结构, 不能算进 star height。"""
    assert analyze("[(+*)]+") == []


def test_escaped_parens_are_not_groups() -> None:
    assert analyze(r"\(a+\)+") == []


def test_position_points_at_the_group() -> None:
    findings = analyze("abc(a+)+")
    assert findings[0].position == 3
    assert findings[0].snippet.startswith("(a+)")


def test_star_height_roughly_tracks_nesting() -> None:
    assert star_height("(a+)+") >= 1
    assert star_height("((a+)+)+") >= 2
    assert star_height("abc") == 0


def test_empty_pattern() -> None:
    assert analyze("") == []
    assert risk_level("") == "none"
