'''语义版本(SemVer 2.0.0): 解析、比较、bump 与约束匹配(^ ~ >= < 等)。

灵感来源:
- 优先级规则: 主/次/修订按数值比较; 预发布标识符按"数字按数值、字母按 ASCII、数字小于字母、
  更长的列表更大"比较; 预发布低于正式版。完整链条:
  1.0.0-alpha < 1.0.0-alpha.1 < 1.0.0-alpha.beta < 1.0.0-beta < 1.0.0-beta.2 < 1.0.0-beta.11 < 1.0.0-rc.1 < 1.0.0
  (https://www.npmjs.com/package/semver/v/2.3.2)
- 构建元数据(加号后面的部分)**不参与优先级比较**: 只有构建元数据不同的两个版本优先级相同
  (https://issues.apache.org/jira/browse/MNG-6838)
- 常见范围写法: `~1.2.3` 表示 >=1.2.3 <1.3.0; `^1.2.3` 表示 >=1.2.3 直到下一个主版本之前
  (https://manpages.debian.org/jessie/node-semver/semver.1.en.html)

为什么值得单独做一层: 版本号是字符串, 但大小不是字符串序 —— "1.10.0" 字典序小于 "1.9.0",
预发布标识符还有一套独立的比较规则。写错的结果是"该升级的没升"或者"升级到了不兼容的大版本",
而这两种错误都不会报错。
'''

SLUG = "semverkit"
TITLE = "语义版本比较与约束"
TAGS = ["SemVer", "版本比较", "约束匹配", "依赖管理"]
PKG = "semverkit"
SUMMARY = "解析 SemVer 2.0(含预发布与构建元数据), 按规范比较优先级, 支持 ^ ~ >= < 等约束。"
STACK_NOTES = [
    "预发布标识符: 数字段按数值比、字母段按 ASCII 比, 数字 < 字母, 列表更长者更大",
    "构建元数据不参与优先级 —— 1.0.0+a 与 1.0.0+b 优先级相同",
    "^ 与 ~ 不是一回事: ^1.2.3 到 <2.0.0, ~1.2.3 到 <1.3.0",
]
NOTES = """
**为什么不能直接字符串比较**: `"1.10.0" < "1.9.0"` 在字典序下成立, 但语义上 1.10.0 更新。
而且预发布标识符有独立规则: `beta.2 < beta.11` 是按**数值**比, 不是按字符串。

**预发布的比较链**(规范里的例子):
`1.0.0-alpha < 1.0.0-alpha.1 < 1.0.0-alpha.beta < 1.0.0-beta < 1.0.0-beta.2 < 1.0.0-beta.11 < 1.0.0-rc.1 < 1.0.0`

**构建元数据**: `1.0.0+20260101` 与 `1.0.0+abc` 优先级相同 —— 规范说它 MUST 被忽略。
所以本模块的相等比较也忽略它(但保留字段, 需要时仍能打印出来)。

**^ 的细节**: `^1.2.3` = >=1.2.3 <2.0.0; 但 `^0.2.3` = >=0.2.3 <0.3.0(0.x 的主版本不承诺兼容),
`^0.0.3` = >=0.0.3 <0.0.4。`~1.2.3` = >=1.2.3 <1.3.0。
"""

FILES = {
    "semverkit/__init__.py": '''from .version import Version, bump, matches, parse

__all__ = ["Version", "parse", "bump", "matches"]
''',
    "semverkit/version.py": '''# SemVer 2.0.0 解析、比较、约束。
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import total_ordering

_PATTERN = re.compile(
    r"^(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.(0|[1-9]\\d*)"
    r"(?:-([0-9A-Za-z.-]+))?(?:\\+([0-9A-Za-z.-]+))?$"
)


def _identifier_list(text: str | None) -> tuple[str, ...]:
    if not text:
        return ()
    parts = tuple(text.split("."))
    for part in parts:
        if not part or not re.fullmatch(r"[0-9A-Za-z-]+", part):
            raise ValueError("预发布标识符不合法: " + repr(text))
        if part.isdigit() and len(part) > 1 and part[0] == "0":
            raise ValueError("数字标识符不能有前导零: " + repr(part))
    return parts


@total_ordering
@dataclass(frozen=True, eq=False)
class Version:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: str = ""

    def _pre_key(self) -> tuple:
        if not self.prerelease:
            return (1,)
        return (0, tuple((0, int(p)) if p.isdigit() else (1, p) for p in self.prerelease))

    def precedence(self) -> tuple:
        return (self.major, self.minor, self.patch, self._pre_key())

    def __lt__(self, other: "Version") -> bool:
        return self.precedence() < other.precedence()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self.precedence() == other.precedence()

    def __hash__(self) -> int:
        return hash(self.precedence())

    def __str__(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        if self.build:
            text += "+" + self.build
        return text


def parse(text: str) -> Version:
    match = _PATTERN.fullmatch(str(text).strip())
    if not match:
        raise ValueError("不是合法的语义版本: " + repr(text))
    major, minor, patch, pre, build = match.groups()
    return Version(int(major), int(minor), int(patch), _identifier_list(pre), build or "")


def bump(version: Version, part: str) -> Version:
    """升级主/次/修订号; 升级后清空预发布与构建元数据。"""
    if part == "major":
        return Version(version.major + 1, 0, 0)
    if part == "minor":
        return Version(version.major, version.minor + 1, 0)
    if part == "patch":
        return Version(version.major, version.minor, version.patch + 1)
    raise ValueError("part 只能是 major / minor / patch")


def _compare(version: Version, operator: str, target: Version) -> bool:
    if operator == ">=":
        return version >= target
    if operator == ">":
        return version > target
    if operator == "<=":
        return version <= target
    if operator == "<":
        return version < target
    raise ValueError("未知比较符: " + repr(operator))


def _coerce(text: str) -> Version:
    """约束里允许写部分版本: ~1.2 等同于 ~1.2.0, ^1 等同于 ^1.0.0。"""
    parts = text.strip().split(".")
    if len(parts) in (1, 2):
        return parse(".".join(parts + ["0"] * (3 - len(parts))))
    return parse(text)


def matches(version: Version | str, constraint: str) -> bool:
    """约束可以是 '*'、'=1.2.3'、'>=1.2.3'、'^1.2.3'、'~1.2.3' 或空格分隔的多个比较。"""
    current = version if isinstance(version, Version) else parse(version)
    text = constraint.strip()
    if text in ("*", ""):
        return True

    if text.startswith("^") or text.startswith("~"):
        base = _coerce(text[1:])
        if text[0] == "~":
            upper = Version(base.major, base.minor + 1, 0)
        elif base.major > 0:
            upper = Version(base.major + 1, 0, 0)
        elif base.minor > 0:
            upper = Version(0, base.minor + 1, 0)
        else:
            upper = Version(0, 0, base.patch + 1)
        return current >= base and current < upper

    for token in text.split():
        if token.startswith("="):
            target = parse(token[1:])
            if not (current == target):
                return False
            continue
        found = re.match(r"^(>=|<=|>|<|==|=)?(.*)$", token)
        operator = found.group(1) or "="
        target = parse(found.group(2))
        if operator in ("=", "=="):
            if not (current == target):
                return False
        elif not _compare(current, operator, target):
            return False
    return True
''',
    "tests/test_version.py": '''import pytest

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
''',
    "tests/test_ranges.py": '''import pytest

from semverkit import matches, parse


def test_star_matches_anything() -> None:
    assert matches("1.2.3", "*") is True
    assert matches("9.9.9", "") is True


def test_empty_range_matches_anything() -> None:
    assert matches(parse("1.2.3"), "") is True


def test_exact() -> None:
    assert matches("1.2.3", "=1.2.3") is True
    assert matches("1.2.4", "=1.2.3") is False


def test_greater_than() -> None:
    assert matches("1.2.4", ">1.2.3") is True
    assert matches("1.2.3", ">1.2.3") is False


def test_greater_or_equal() -> None:
    assert matches("1.2.3", ">=1.2.3") is True
    assert matches("1.2.2", ">=1.2.3") is False


def test_prerelease_compared_by_plain_precedence_in_ranges() -> None:
    """本模块的范围判定用普通优先级比较: 1.3.0-rc.1 > 1.2.3, 所以落在 >=1.2.3 里。

    (npm 的 semver 默认不会让预发布版本匹配范围, 那是另一层策略; 这里不模仿。)
    """
    assert matches("1.3.0-rc.1", ">=1.2.3") is True


def test_caret_same_major() -> None:
    assert matches("1.2.3", "^1.2.3") is True
    assert matches("1.9.0", "^1.2.3") is True
    assert matches("2.0.0", "^1.2.3") is False
    assert matches("1.2.2", "^1.2.3") is False


def test_caret_zero_major() -> None:
    assert matches("0.2.5", "^0.2.3") is True
    assert matches("0.3.0", "^0.2.3") is False


def test_caret_zero_zero_patch() -> None:
    assert matches("0.0.3", "^0.0.3") is True
    assert matches("0.0.4", "^0.0.3") is False


def test_tilde_same_minor() -> None:
    assert matches("1.2.9", "~1.2.3") is True
    assert matches("1.3.0", "~1.2.3") is False
    assert matches("1.2.2", "~1.2.3") is False


def test_combined_range() -> None:
    assert matches("1.5.0", ">=1.0.0 <2.0.0") is True
    assert matches("2.0.0", ">=1.0.0 <2.0.0") is False
    assert matches("0.9.0", ">=1.0.0 <2.0.0") is False


def test_matches_accepts_version_object() -> None:
    assert matches(parse("1.2.3"), "~1.2") is True


def test_prerelease_of_same_version_below_exact() -> None:
    assert matches("1.2.3-rc.1", "=1.2.3") is False


def test_build_metadata_ignored_in_range() -> None:
    assert matches("1.2.3+build.1", "=1.2.3") is True
''',
}

CHALLENGE = {
    "target": "semverkit/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 semverkit/challenge.py 中实现 highest(versions: list[str]) -> str: "
        "用 semverkit.version.parse 找出优先级最高的版本并返回其字符串形式。不得修改其他模块。"
    ),
    "tests_content": '''from semverkit.challenge import highest


def test_highest() -> None:
    assert highest(["1.9.0", "1.10.0", "1.0.0-rc.1"]) == "1.10.0"


def test_highest_ignores_prerelease() -> None:
    assert highest(["1.0.0-rc.1", "1.0.0"]) == "1.0.0"
''',
}
