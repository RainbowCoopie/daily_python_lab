'''模板占位符渲染: 只做纯文本替换, 不做任何求值, 且一次报出全部缺失的变量。

灵感来源:
- 一条重要的安全提醒: f-string 会在运行时**求值**模板里的表达式, 遇到不可信的模板字符串
  (来自表单、数据库、接口) 就等于任意代码执行; 而 `str.format` / `format_map` 虽然不求值表达式,
  却支持 `{a.__class__}`、`{a[0]}` 这类属性与下标访问, 一样能泄露信息
  (https://global.php.cn/zh/faq/1797065152.html)
- format_map 的标准补丁方式是让字典实现 `__missing__`, 缺失键要么抛错要么保留原样
  (https://www.volcengine.com/article/3764550)
- 关于"缺失要不要静默"的经典争论, 结论是测试期就该抛异常: 错误不应静默传递
  (https://cloud.tencent.cn/developer/ask/sof/102827560)

为什么值得单独做一层: 提示词模板、SQL 片段、日志格式都是"运行期才知道内容"的字符串,
直接用 `format` 相当于把求值能力交出去。本模块只认 `{名字}`, **不支持**属性访问、下标、
格式说明和类型转换 —— 不是做不到, 是故意不做。缺变量时一次列全, 而不是改一个跑一次。
'''

SLUG = "promptfill"
TITLE = "安全模板填充"
TAGS = ["模板渲染", "占位符", "避免求值", "缺变量聚合"]
PKG = "promptfill"
SUMMARY = '只认 {名字} 的纯文本替换: 不支持属性/下标/格式说明, 缺变量一次列全, 宽松模式原样保留。'
STACK_NOTES = [
    "占位符名必须是合法标识符 —— {a.__class__} 这类取值语法直接拒绝, 不给求值入口",
    "缺失变量一次报全, 而不是抛第一个就停; 宽松模式保留占位符原样",
    "{{ 与 }} 转义成字面花括号, 与 Python 格式化语法保持一致",
]
NOTES = """
为什么不用 `str.format_map`? 因为它的占位符不只是"名字", 还可以是:

```python
"{a.__class__}".format(a=1)        # <class 'int'>  —— 能探测对象结构
"{a[secret]}".format(a=obj)        # 下标访问      —— 能读不该读的字段
```

模板一旦来自外部(用户输入、配置、数据库), 这就成了信息泄露面。本模块的语法只允许
`{标识符}`, 出现 `.`、`[`、`!`、`:` 一律按语法错误拒绝, 而不是悄悄当成名字的一部分。

为什么缺失变量要一次报全? 因为模板往往有十几个占位符, 一次只报第一个的话,
改完再跑又是下一个, 来回十几轮。测试期就该抛异常(而不是静默留空), 这是"错误不应静默
传递"那条老规矩: 留空会一路漂到最终输出里, 没人发现。
"""

FILES = {
    "promptfill/__init__.py": '''from .fill import PlaceholderError, placeholders, render, validate

__all__ = ["PlaceholderError", "placeholders", "validate", "render"]
''',
    "promptfill/fill.py": '''# 纯文本替换: 只认 {标识符}, 不求值。
from __future__ import annotations

import re
from typing import Any, Mapping

# 名字只允许标识符; 出现 . [ ! : 之类一律当语法错误
_PLACEHOLDER = re.compile(r"\\{\\{|\\}\\}|\\{([^{}]*)\\}")
_NAME = re.compile(r"^\\w+$", re.UNICODE)


class PlaceholderError(ValueError):
    """模板语法非法, 或缺少变量。"""


def _scan(template: str) -> list[tuple[int, int, str | None]]:
    """返回 [(起点, 终点, 名字或 None)]; 转义对的名字为 None。"""
    found: list[tuple[int, int, str | None]] = []
    for match in _PLACEHOLDER.finditer(template):
        token = match.group(0)
        if token in ("{{", "}}"):
            found.append((match.start(), match.end(), None))
            continue
        name = match.group(1)
        if not _NAME.match(name) or name.isdigit():
            # 纯数字是 str.format 的位置参数语法, 一并拒绝, 免得两种语义混在一起
            raise PlaceholderError(
                "占位符只支持 {名字} 形式, 不支持属性/下标/格式说明: " + repr(token)
            )
        found.append((match.start(), match.end(), name))
    return found


def placeholders(template: str) -> list[str]:
    """按出现顺序列出变量名, 重复的只保留一次。"""
    seen: list[str] = []
    for _, _, name in _scan(template):
        if name is not None and name not in seen:
            seen.append(name)
    return seen


def validate(template: str, values: Mapping[str, Any]) -> list[str]:
    """返回缺失的变量名; 一次列全, 不是只报第一个。"""
    return [name for name in placeholders(template) if name not in values]


def render(template: str, values: Mapping[str, Any], *, strict: bool = True) -> str:
    """填充模板。strict=True 时缺变量直接报错; 否则原样保留占位符。"""
    missing = validate(template, values)
    if strict and missing:
        raise PlaceholderError("缺少变量: " + ", ".join(missing))

    pieces: list[str] = []
    cursor = 0
    for start, end, name in _scan(template):
        pieces.append(template[cursor:start])
        if name is None:
            token = template[start:end]
            pieces.append("{" if token == "{{" else "}")
        elif name in values:
            pieces.append(str(values[name]))
        else:
            pieces.append(template[start:end])      # 宽松模式: 原样保留
        cursor = end
    pieces.append(template[cursor:])
    return "".join(pieces)
''',
    "tests/test_placeholders.py": '''import pytest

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
''',
    "tests/test_fill.py": '''import pytest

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
''',
}

CHALLENGE = {
    "target": "promptfill/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 promptfill/challenge.py 中实现 describe(template) -> str: "
        "用 promptfill.fill.placeholders, 返回 '需要 3 个变量: a, b, c'; 没有变量时返回 '无变量'。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from promptfill.challenge import describe


def test_with_vars() -> None:
    assert describe("{a} {b} {c}") == "需要 3 个变量: a, b, c"


def test_without_vars() -> None:
    assert describe("plain") == "无变量"
''',
}
