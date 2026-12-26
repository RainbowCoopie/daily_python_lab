# SemVer 2.0.0 解析、比较、约束。
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import total_ordering

_PATTERN = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$"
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
