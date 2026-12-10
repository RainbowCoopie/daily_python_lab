'''正则风险体检: 找出"形状上危险"的模式, 并明确说明它不等于漏洞。

灵感来源:
- safe-regex2 的 star height 启发式: **任何量词包住含量词的子表达式**就拒绝,
  不管内部分隔符是否有歧义。典型形状有 `(a+)+`、`([a-zA-Z]+)*`, 以及容易被忽略的
  `(.*a){10}` —— 有界外量词同样构成嵌套
  (https://github.com/mmnto-ai/totem/blob/main/docs/wiki/regex-safety.md)
- ReDoS 的根因: 回溯引擎在构造输入下要探索的路径数随长度指数增长, 一个不到 50 字节的
  字符串就能把 CPU 打满
  (https://payloadplayground.com/blog/regular-expression-denial-of-service-redos)
- 一条必须写进文档的告诫: **不要只凭模式结构判定漏洞, 要实测回溯增长率**。
  有项目"看着像 ReDoS"但无法证实指数增长, 于是误报
  (https://skillsmp.com/de/creators/byamb4/find-cve-agent/skills-redos)

为什么值得单独做一层: 正则常常来自配置或用户输入, 而危险形状是肉眼看不出来的 ——
`(\\w+\\s?)*` 看起来很正常。本模块只做**形状体检**: 给出风险等级和具体位置,
让人知道"这条该去实测一下"。它不宣称"这是漏洞", 那是实测才能回答的问题。
'''

SLUG = "redos"
TITLE = "正则风险体检"
TAGS = ["ReDoS", "star height", "静态体检", "假阳性意识"]
PKG = "redos"
SUMMARY = "扫描正则的嵌套量词与歧义交替, 给出风险等级与位置; 明确定位为体检, 不冒充漏洞扫描器。"
STACK_NOTES = [
    "star height 用自写扫描器算, 正确跳过转义与字符类, 不依赖 re 的私有模块",
    "有界量词 {n,m} 同样计入嵌套 —— (.*a){10} 也是危险形状",
    "结论里写清「需要实测」, 因为静态形状只能提示风险, 不能证明回溯爆炸",
]
NOTES = """
三类危险形状, 按严重程度排:

1. **嵌套量词**(最危险)。`(a+)+`、`([a-z]+)*`、`(\\w+\\s?)*` —— 外层量词反复尝试重新分配
   内层量词已经匹配过的字符, 路径数指数增长。**有界外量词也算**: `(.*a){10}` 的外层虽然
   最多十次, 内层的 `.*` 仍会为每种分割方式重试。
2. **歧义交替 + 量词**。`(a|aa)+` 里两个分支都能吃掉 `a`, 引擎必须回溯尝试两种切法。
   判断依据是"一个分支是另一个的前缀", 这不是完美判据(理论上要看语言是否重叠),
   但足以抓住绝大多数手写错误。
3. **紧邻的重叠量词**。`\\d+\\d+` 这类虽然也能回溯, 但通常是线性放大, 属于"能改就改",
   不列为高风险。

**为什么只叫"体检"**: 一个形状危险的正则, 是否真的爆, 还取决于输入是否可达、
引擎是否有优化(很多引擎对无锚点的整串匹配有快速失败)、以及回溯是否被限制。
权威做法是拿倍增长度的输入实测耗时, 看增长率是不是超线性。本模块只负责把可疑点标出来。
"""

FILES = {
    "redos/__init__.py": '''from .scan import Finding, analyze, risk_level, star_height

__all__ = ["Finding", "analyze", "risk_level", "star_height"]
''',
    "redos/scan.py": '''# 静态体检: 找嵌套量词与歧义交替。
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
        if char == "\\\\" and index + 1 < len(pattern):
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
        if pattern[index] == "\\\\" and index + 1 < len(pattern):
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
''',
    "tests/test_scan.py": '''import pytest

from redos import analyze, risk_level, star_height


@pytest.mark.parametrize(
    "pattern",
    [r"^[a-z]+$", r"\\d{3}-\\d{4}", r"^(abc)$", r"(a|b)", r"^\\w+@\\w+\\.com$", r"[(]a[)]"],
)
def test_safe_patterns_have_no_findings(pattern: str) -> None:
    assert analyze(pattern) == []
    assert risk_level(pattern) == "none"


@pytest.mark.parametrize(
    "pattern",
    ["(a+)+", "(a*)*", r"(\\w+\\s?)*", "([a-z]+)*", "(.*a){10}"],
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
    assert analyze(r"\\(a+\\)+") == []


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
''',
}

CHALLENGE = {
    "target": "redos/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 redos/challenge.py 中实现 describe(pattern) -> str: "
        "用 redos.scan.risk_level 与 analyze, 返回 'high: 1 处风险 (nested_quantifier)' "
        "或 'none: 未发现危险形状'; 末尾必须带上 '需实测' 的提示。不得修改其他模块。"
    ),
    "tests_content": '''from redos.challenge import describe


def test_high_risk() -> None:
    line = describe("(a+)+")
    assert line.startswith("high")
    assert "需实测" in line


def test_none() -> None:
    line = describe("^[a-z]+$")
    assert line.startswith("none")
''',
}
