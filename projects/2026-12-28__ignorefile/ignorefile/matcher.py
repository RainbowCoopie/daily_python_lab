# gitignore 语义的子集实现。
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Pattern


def _strip_trailing_spaces(line: str) -> str:
    end = len(line)
    while end > 0 and line[end - 1] == " " and (end < 2 or line[end - 2] != "\\"):
        end -= 1
    return line[:end]


def _translate(glob: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(glob):
        char = glob[index]
        if char == "*":
            if glob[index : index + 2] == "**":
                if glob[index + 2 : index + 3] == "/":
                    out.append("(?:.*/)?")
                    index += 3
                    continue
                out.append(".*")
                index += 2
                continue
            out.append("[^/]*")
            index += 1
            continue
        if char == "?":
            out.append("[^/]")
            index += 1
            continue
        if char == "[":
            closing = glob.find("]", index + 1)
            if closing == -1:
                out.append(re.escape(char))
                index += 1
                continue
            body = glob[index + 1 : closing]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + body + "]")
            index = closing + 1
            continue
        out.append(re.escape(char))
        index += 1
    return "".join(out)


@lru_cache(maxsize=1024)
def compile_pattern(pattern: str) -> Pattern[str]:
    """把 gitignore 模式编译成正则。"""
    anchored = "/" in pattern
    body = pattern.lstrip("/")
    translated = _translate(body)
    if anchored:
        return re.compile(translated + r"\Z")
    return re.compile(r"(?:.*/)?" + translated + r"\Z")


@dataclass(frozen=True)
class Rule:
    pattern: str
    negated: bool
    directory_only: bool
    regex: Pattern[str]

    def matches(self, path: str, is_dir: bool = False) -> bool:
        if self.directory_only and not is_dir:
            return False
        return self.regex.match(path) is not None


def parse_rules(text: str | Iterable[str]) -> list[Rule]:
    lines = text.splitlines() if isinstance(text, str) else list(text)
    rules: list[Rule] = []
    for raw in lines:
        line = _strip_trailing_spaces(str(raw)).rstrip("\r\n")
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        if negated:
            line = line[1:]
        if line.startswith("\\#") or line.startswith("\\!"):
            line = line[1:]
        directory_only = line.endswith("/")
        if directory_only:
            line = line[:-1]
        if not line:
            continue
        rules.append(
            Rule(pattern=line, negated=negated, directory_only=directory_only, regex=compile_pattern(line))
        )
    return rules


def _normalise(path: str) -> str:
    """统一分隔符并去掉前导 "./"; 注意不能用 lstrip("./") —— 那会把 .env 剥成 env。"""
    cleaned = str(path).replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip("/")


class Matcher:
    """按顺序应用规则; 判断路径是否被忽略。"""

    def __init__(self, rules: str | Iterable[str]) -> None:
        self.rules: list[Rule] = parse_rules(rules)

    def raw_match(self, path: str, is_dir: bool = False) -> bool:
        """只看这条路径本身: 最后一条命中的规则说了算。"""
        cleaned = _normalise(path)
        ignored = False
        for rule in self.rules:
            if rule.matches(cleaned, is_dir):
                ignored = not rule.negated
        return ignored

    def ignored(self, path: str, is_dir: bool = False) -> bool:
        """完整判断: 自己命中, 或某个祖先目录被排除(父目录被排除就回不来)。"""
        cleaned = _normalise(path)
        if self.raw_match(cleaned, is_dir):
            return True
        parts = cleaned.split("/")
        for depth in range(1, len(parts)):
            ancestor = "/".join(parts[:depth])
            if self.raw_match(ancestor, is_dir=True):
                return True
        return False
