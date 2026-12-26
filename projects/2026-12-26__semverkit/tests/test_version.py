import pytest

from semverkit import Version, bump, parse


def test_parse_simple() -> None:
    version = parse("1.2.3")
    assert (version.major, version.minor, version.patch) == (1, 2, 3)


def test_parse_prerelease_and_build() -> None:
    version = parse("1.2.3-alpha.1+build.5")
    assert version.prerelease == ("alpha", "1")
    assert version.build == "build.5"


def test_str_roundtrip() -> None:
    assert str(parse("1.2.3-rc.1+meta")) == "1.2.3-rc.1+meta"


@pytest.mark.parametrize(
    "bad",
    ["1.2", "1.2.3.4", "v1.2.3", "1.2.3-", "01.2.3", "1.2.3-01", "1.2.3+", "abc"],
)
def test_invalid_versions_rejected(bad: str) -> None:
    with pytest.raises(ValueError):
        parse(bad)


PRECEDENCE_CHAIN = [
    "1.0.0-alpha",
    "1.0.0-alpha.1",
    "1.0.0-alpha.beta",
    "1.0.0-beta",
    "1.0.0-beta.2",
    "1.0.0-beta.11",
    "1.0.0-rc.1",
    "1.0.0",
]


def test_precedence_chain_is_strictly_increasing() -> None:
    """规范里的那条链: 每一对相邻项都必须严格递增。"""
    ordered = [parse(text) for text in PRECEDENCE_CHAIN]
    for left, right in zip(ordered, ordered[1:]):
        assert left < right, f"{left} 应当小于 {right}"


def test_major_minor_patch_numeric_order() -> None:
    assert parse("1.9.0") < parse("1.10.0")
    assert parse("2.0.0") > parse("1.99.99")


def test_numeric_prerelease_compared_numerically() -> None:
    assert parse("1.0.0-beta.2") < parse("1.0.0-beta.11")


def test_numeric_identifier_below_alphanumeric() -> None:
    assert parse("1.0.0-1") < parse("1.0.0-alpha")


def test_prerelease_below_release() -> None:
    assert parse("1.0.0-rc.1") < parse("1.0.0")


def test_build_metadata_ignored_in_precedence() -> None:
    assert parse("1.0.0+a") == parse("1.0.0+b")
    assert not (parse("1.0.0+a") < parse("1.0.0+b"))


def test_equality() -> None:
    assert parse("1.2.3") == Version(1, 2, 3)
    assert parse("1.2.3") != parse("1.2.4")


def test_bump_patch() -> None:
    assert str(bump(parse("1.2.3"), "patch")) == "1.2.4"


def test_bump_minor_resets_patch() -> None:
    assert str(bump(parse("1.2.3"), "minor")) == "1.3.0"


def test_bump_major_resets_minor_patch() -> None:
    assert str(bump(parse("1.2.3"), "major")) == "2.0.0"


def test_bump_drops_prerelease_and_build() -> None:
    assert str(bump(parse("1.2.3-alpha+b"), "patch")) == "1.2.4"


def test_bump_rejects_unknown_part() -> None:
    with pytest.raises(ValueError):
        bump(parse("1.0.0"), "build")
