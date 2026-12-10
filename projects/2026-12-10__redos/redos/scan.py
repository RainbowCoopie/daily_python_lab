# 静态体检: 找嵌套量词与歧义交替。
from __future__ import annotations

from dataclasses import dataclass

QUANTIFIER_START = "*+{"


@dataclass(frozen=True)
class Finding:
    kind: str          # nested_quantifier / ambiguous_alternation
    position: int
    snippet: str
    reason: str


def _strip_classes(pattern: str) -> str:
    """把字符类的内容抹成空格, 免得里面的 * ( ) 被当成结构; 长度保持不变。"""
    out = list(pattern)
    index = 0
    in_class = False
    while index < len(pattern):
        char = pattern[index]
        if char == "\\" and index + 1 < len(pattern):
            out[index] = " "
            out[index + 1] = " "
            index += 2
            continue
        if in_class:
            if char == "]":
                in_class = False
            else:
                out[index] = " "
        elif char == "[":
            in_class = True
        index += 1
    return "".join(out)


def _masked(pattern: str) -> str:
    """在 _strip_classes 基础上再把转义序列抹掉, 用于结构判断。"""
    stripped = list(_strip_classes(pattern))
    index = 0
    while index < len(pattern):
        if pattern[index] == "\\" and index + 1 < len(pattern):
            stripped[index] = " "
            stripped[index + 1] = " "
            index += 2
            continue
        index += 1
    return "".join(stripped)


def _has_quantifier(segment: str) -> bool:
    masked = _masked(segment)
    for index, char in enumerate(masked):
        if char in "*+":
            return True
        if char == "{" and "}" in masked[index:]:
            body = masked[index + 1 : masked.index("}", index)]
            if body and ("," in body or body.isdigit()):
                return True
    return False


def _groups(masked: str) -> list[tuple[int, int]]:
    """返回最外层分组的 (左括号位置, 右括号位置)。"""
    pairs: list[tuple[int, int]] = []
    stack: list[int] = []
    for index, char in enumerate(masked):
        if char == "(":
            stack.append(index)
        elif char == ")" and stack:
            start = stack.pop()
            pairs.append((start, index))
    return sorted(pairs)


def _quantified_after(masked: str, end: int) -> bool:
    index = end + 1
    if index < len(masked) and masked[index] in "*+":
        return True
    if index < len(masked) and masked[index] == "{":
        closing = masked.find("}", index)
        if closing != -1:
            body = masked[index + 1 : closing]
            return bool(body) and ("," in body or body.isdigit())
    return False


def _top_level_branches(segment: str) -> list[str]:
    masked = _masked(segment)
    branches: list[str] = []
    depth = 0
    current: list[str] = []
    for index, char in enumerate(segment):
        if masked[index] == "(":
            depth += 1
        elif masked[index] == ")":
            depth -= 1
        if masked[index] == "|" and depth == 0:
            branches.append("".join(current))
            current = []
            continue
        current.append(char)
    branches.append("".join(current))
    return branches if len(branches) > 1 else []


def analyze(pattern: str) -> list[Finding]:
    """返回体检结果; 空列表表示没发现危险形状(不等于绝对安全)。"""
    text = str(pattern)
    masked = _masked(text)
    findings: list[Finding] = []

    for start, end in _groups(masked):
        inner = text[start + 1 : end]
        quantified = _quantified_after(masked, end)
        snippet = text[start : end + 1]

        if quantified and _has_quantifier(inner):
            findings.append(
                Finding(
                    kind="nested_quantifier",
                    position=start,
                    snippet=snippet,
                    reason="量词套在含量词的分组上, 回溯路径会指数增长",
                )
            )

        branches = _top_level_branches(inner)
        if branches:
            for outer in branches:
                for other in branches:
                    if outer and outer != other and other.startswith(outer):
                        findings.append(
                            Finding(
                                kind="ambiguous_alternation",
                                position=start,
                                snippet=snippet,
                                reason="分支互相有前缀重叠, 引擎要回溯尝试多种切分",
                            )
                        )
                        break
                else:
                    continue
                break

    return findings


def risk_level(pattern: str) -> str:
    found = analyze(pattern)
    if any(item.kind == "nested_quantifier" for item in found):
        return "high"
    if found:
        return "medium"
    return "none"


def star_height(pattern: str) -> int:
    """粗糙的星高度: 分组被量词修饰就算一层, 内部再算一层。"""
    masked = _masked(str(pattern))
    depth = 0
    stack: list[int] = []
    heights: list[int] = []
    for index, char in enumerate(masked):
        if char == "(":
            stack.append(index)
        elif char == ")":
            stack.pop()
        elif char in "*+{" and stack:
            depth = max(depth, len(stack))
    return depth
