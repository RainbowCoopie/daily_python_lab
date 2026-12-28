'''gitignore 风格的通配匹配: `*` 不跨目录、`**` 的三种用法、取反与"父目录被排除就回不来"。

灵感来源:
- gitignore 的模式格式: 空行与 `#` 注释、`\\#` 转义、尾部空格被忽略(除非用反斜杠转义)、
  `!` 取反且**最后一条匹配的规则说了算**、尾部 `/` 表示只匹配目录
  (https://git-scm.com/docs/gitignore/2.54.0.html)
- `*` 匹配除 `/` 以外的任何字符, `?` 匹配任意一个非 `/` 字符, `[...]` 是字符范围;
  `**/foo` 表示任意目录下的 foo, `a/**/b` 表示中间隔着零层或多层目录,
  `abc/**` 表示 abc 里的所有东西
  (https://git-scm.com/docs/gitignore/2.33.0)
- 一条极容易忽略的限制: **如果某个目录被排除, 里面的文件就不能再被重新包含** ——
  哪怕后面写了 `!build/keep.txt`
  (https://manpages.debian.org/experimental/git-man/gitignore.5.en.html)

为什么值得单独做一层: 打包、清理、同步、备份都要"排除一些路径", 而手写的过滤经常只做对了
前一半 —— 通配写错一点就漏删或者误删。更隐蔽的是取反: 人们写 `build/` 再加 `!build/keep.txt`
以为能保住那个文件, 但 git 的语义是**保住不了**。本模块把这条也照实实现。
'''

SLUG = "ignorefile"
TITLE = "gitignore 风格路径匹配"
TAGS = ["gitignore", "通配匹配", "取反", "路径过滤"]
PKG = "ignorefile"
SUMMARY = "按 gitignore 语义匹配路径: * 不跨目录、** 三种形态、! 取反最后胜出、父目录被排除则无法回补。"
STACK_NOTES = [
    "* 不跨 /, ? 只吃一个非 / 字符; **/foo、a/**/b、abc/** 是三种各自有含义的写法",
    "! 取反只对「直接命中」有效: 父目录被排除时, 里面的文件重新包含不回来",
    "无斜杠的模式匹配任意层级的基名; 含斜杠(或带前导 /)的模式锚定在根",
]
NOTES = """
**四条最容易写错的规则:**

1. `*` 不跨 `/`。`doc/*.txt` 匹配 `doc/a.txt`, 不匹配 `doc/sub/a.txt`。要跨层用 `**`。
2. `**` 有三种形态, 各自不同:
   - `**/foo`: 任意深度下的 foo(包括就在根下);
   - `a/**/b`: a 与 b 之间隔着**零层或多层**目录 —— 所以 `a/b` 也匹配;
   - `abc/**`: abc 里的所有东西。
3. `!` 取反且**最后匹配者胜**: `["*.log", "!keep.log"]` → `a.log` 忽略, `keep.log` 保留。
4. **父目录被排除就回不来**: `["build/", "!build/keep.txt"]` 里, `build/keep.txt` 仍然是被忽略的。
   原因很实际 —— 工具不会进入一个被排除的目录去找有没有例外。

**锚定**: 模式里含 `/`(末尾那个不算)或带前导 `/` 时, 相对根目录锚定; 否则匹配任意层级的基名。
"""

FILES = {
    "ignorefile/__init__.py": '''from .matcher import Matcher, Rule, compile_pattern, parse_rules

__all__ = ["Rule", "Matcher", "parse_rules", "compile_pattern"]
''',
    "ignorefile/matcher.py": '''# gitignore 语义的子集实现。
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Pattern


def _strip_trailing_spaces(line: str) -> str:
    end = len(line)
    while end > 0 and line[end - 1] == " " and (end < 2 or line[end - 2] != "\\\\"):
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
        return re.compile(translated + r"\\Z")
    return re.compile(r"(?:.*/)?" + translated + r"\\Z")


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
        line = _strip_trailing_spaces(str(raw)).rstrip("\\r\\n")
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        if negated:
            line = line[1:]
        if line.startswith("\\\\#") or line.startswith("\\\\!"):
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
    cleaned = str(path).replace("\\\\", "/")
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
''',
    "tests/test_syntax.py": '''from ignorefile import compile_pattern, parse_rules


def test_comment_and_blank_lines_ignored() -> None:
    rules = parse_rules("# 注释\\n\\n*.log\\n")
    assert len(rules) == 1 and rules[0].pattern == "*.log"


def test_negation_flag() -> None:
    rules = parse_rules("!keep.log")
    assert rules[0].negated is True


def test_directory_only_flag() -> None:
    rules = parse_rules("build/")
    assert rules[0].directory_only is True
    assert rules[0].pattern == "build"


def test_trailing_spaces_trimmed() -> None:
    rules = parse_rules("*.log   \\n")
    assert rules[0].pattern == "*.log"


def test_escaped_hash_is_literal() -> None:
    rules = parse_rules("\\\\#notes.txt")
    assert rules[0].pattern == "#notes.txt"
    assert rules[0].matches("#notes.txt") is True


def test_escaped_bang_is_literal() -> None:
    rules = parse_rules("\\\\!important")
    assert rules[0].negated is False
    assert rules[0].pattern == "!important"


def test_star_does_not_cross_slash() -> None:
    regex = compile_pattern("doc/*.txt")
    assert regex.match("doc/a.txt")
    assert not regex.match("doc/sub/a.txt")


def test_basename_pattern_matches_any_depth() -> None:
    regex = compile_pattern("*.log")
    assert regex.match("a.log")
    assert regex.match("x/y/a.log")


def test_single_char_wildcard() -> None:
    regex = compile_pattern("a?.txt")
    assert regex.match("ab.txt")
    assert not regex.match("abc.txt")
    assert not regex.match("a/.txt")


def test_character_class() -> None:
    regex = compile_pattern("[ab].txt")
    assert regex.match("a.txt")
    assert not regex.match("c.txt")


def test_double_star_prefix() -> None:
    regex = compile_pattern("**/foo")
    assert regex.match("foo")
    assert regex.match("a/foo")
    assert regex.match("a/b/foo")


def test_double_star_middle_matches_zero_dirs() -> None:
    regex = compile_pattern("a/**/b")
    assert regex.match("a/b")
    assert regex.match("a/x/b")
    assert regex.match("a/x/y/b")


def test_double_star_suffix() -> None:
    regex = compile_pattern("abc/**")
    assert regex.match("abc/x")
    assert regex.match("abc/x/y")
    assert not regex.match("abc")
''',
    "tests/test_matcher.py": '''from ignorefile import Matcher


def test_simple_ignore() -> None:
    matcher = Matcher(["*.log"])
    assert matcher.ignored("app.log") is True
    assert matcher.ignored("src/app.log") is True
    assert matcher.ignored("app.txt") is False


def test_directory_only_does_not_match_file() -> None:
    matcher = Matcher(["build/"])
    assert matcher.ignored("build", is_dir=True) is True
    assert matcher.ignored("build", is_dir=False) is False


def test_children_of_ignored_dir_are_ignored() -> None:
    matcher = Matcher(["build/"])
    assert matcher.ignored("build/a.o") is True
    assert matcher.ignored("src/build/x/y.txt") is True


def test_negation_keeps_file() -> None:
    matcher = Matcher(["*.log", "!keep.log"])
    assert matcher.ignored("a.log") is True
    assert matcher.ignored("keep.log") is False
    assert matcher.ignored("dir/keep.log") is False


def test_last_match_wins() -> None:
    matcher = Matcher(["!*.log", "*.log"])
    assert matcher.ignored("a.log") is True


def test_cannot_reinclude_inside_excluded_directory() -> None:
    """git 的语义: 父目录被排除, 里面的文件重新包含不回来。"""
    matcher = Matcher(["build/", "!build/keep.txt"])
    assert matcher.ignored("build/keep.txt") is True


def test_dotfiles_are_not_mangled() -> None:
    """归一化不能用 lstrip("./"), 那会把 .env 剥成 env。"""
    matcher = Matcher([".env", "*.log"])
    assert matcher.ignored(".env") is True
    assert matcher.ignored(".hidden") is False
    assert matcher.ignored("sub/.env") is True


def test_anchored_leading_slash() -> None:
    matcher = Matcher(["/build"])
    assert matcher.ignored("build", is_dir=True) is True
    assert matcher.ignored("src/build", is_dir=True) is False


def test_pattern_with_slash_is_anchored() -> None:
    matcher = Matcher(["doc/*.txt"])
    assert matcher.ignored("doc/a.txt") is True
    assert matcher.ignored("x/doc/a.txt") is False


def test_leading_dot_slash_normalised() -> None:
    matcher = Matcher(["*.log"])
    assert matcher.ignored("./a.log") is True


def test_backslashes_in_path_normalised() -> None:
    matcher = Matcher(["*.log"])
    assert matcher.ignored("dir\\\\sub\\\\a.log") is True


def test_empty_rules_ignore_nothing() -> None:
    matcher = Matcher([])
    assert matcher.ignored("anything") is False


def test_raw_match_ignores_ancestors() -> None:
    matcher = Matcher(["build/"])
    assert matcher.raw_match("build/a.o") is False
    assert matcher.ignored("build/a.o") is True
''',
}

CHALLENGE = {
    "target": "ignorefile/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 ignorefile/challenge.py 中实现 partition(rules, paths) -> tuple[list[str], list[str]]: "
        "用 ignorefile.matcher.Matcher.ignored, 返回(被忽略的, 保留的)两个列表, 保持输入顺序。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from ignorefile.challenge import partition


def test_partition() -> None:
    ignored, kept = partition(["*.log"], ["a.log", "a.txt", "b.log"])
    assert ignored == ["a.log", "b.log"]
    assert kept == ["a.txt"]
''',
}
