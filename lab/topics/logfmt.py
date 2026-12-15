'''logfmt 结构化日志: \`key=value\` 的序列化与解析, 重点是"转义只属于带引号的值"。

灵感来源:
- 格式定义: 一行是若干 \`key=value\` 用空白分隔; 键是任何高于空格的字符(不含 \`=\` 和 \`"\`);
  值可以是裸的(不含空白/等号/引号)或双引号的; \`key=\` 是空值, 只有键没有等号是"旗标"(真值)
  (https://pypi.org/project/logfmtkv/)
- 最容易错的一条: **转义只属于带引号的值**。\`msg="a\\nb"\` 里的 \\n 是转义,
  而 \`path=C:\\Users\\bob\` 里的反斜杠就是字面反斜杠 —— 不区分这两者, 解析时会把
  \`C:\\Users\\bob\` 变成带换行的乱码, 而且每个字节都"合法", 所以不会报错
  (https://pkg.go.dev/github.com/JohanLindvall/logfmt@v0.0.24)
- 只有两种畸形输入: 没闭合的引号, 以及闭合引号后面跟了非空白字符
  (https://pkg.go.dev/github.com/JohanLindvall/logfmt@v0.0.12)
- 序列化时该加引号的字符: 空格、等号、引号、控制字符; 反斜杠在主流实现(go-logfmt)里
  并不强制加引号
  (https://hex.pm/packages/logger_logfmt/2.0.0/files/lib/logger/backends/logfmt/quoter.ex)

为什么值得单独做一层: 结构化日志的价值在于"能用 grep 和字段提取处理", 而 logfmt 是最省事的那种
——不像 JSON 那样有嵌套和引号开销。但它的解析细节决定了能不能可靠地读回: 值里有空格时
要不要加引号、裸值里的反斜杠算不算转义, 这些必须在写和读两端一致, 否则日志会静默失真。
'''

SLUG = "logfmt"
TITLE = "logfmt 结构化日志"
TAGS = ["logfmt", "日志格式", "转义规则", "序列化/解析"]
PKG = "logfmt"
SUMMARY = '读写 key=value 日志行: 按规则加引号与转义, 并区分"带引号的值才解转义"。'
STACK_NOTES = [
    "转义只发生在带引号的值里, 裸值里的反斜杠是字面字符 —— 解析错这一步, Windows 路径会被吃掉",
    "key 后面没有等号是旗标(真值), key= 是空值, 两者不同",
    "只有两种畸形输入: 未闭合的引号、闭合引号后紧跟非空白",
]
NOTES = """
写与读必须遵守同一套规则, 否则"写进去"和"读回来"不一致还不报错。这里的规则:

**键**: 任意不含空格、`=`、`"` 的字符序列。

**值**有三种形态:
- 裸值: 不含空格、`=`、`"`。**反斜杠是普通字符**, 原样保留 —— 所以 `path=C:\\Users\\bob` 能安全往返。
- 引号值: 双引号包起来, 内部才解释 `\\n` `\\t` `\\r` `\\"` `\\\\` 这些转义。
- 空值: `key=`; 旗标: 单独的 `key`(等价于真值, 规范里没有布尔类型, 读回来是字符串 "true")。

**需要加引号的情况**: 值里有空白、`=`、`"` 或控制字符。反斜杠不强制加引号 ——
这是 go-logfmt 的做法(有些实现会强制加, 但那样会把 Windows 路径写成带引号的怪样子)。

**唯一的两类畸形**: 引号没闭合; 闭合引号后面紧跟了非空白字符。其余都尽量宽容地读,
宁可多解析出一对, 也不要因为一个怪字符丢掉整行日志。
"""

FILES = {
    "logfmt/__init__.py": '''from .codec import SyntaxError_, format_line, parse_line, quote

__all__ = ["SyntaxError_", "quote", "format_line", "parse_line"]
''',
    "logfmt/codec.py": '''# logfmt 读写。
from __future__ import annotations

from typing import Any

_ESCAPES = {"n": "\\n", "t": "\\t", "r": "\\r", '"': '"', "\\\\": "\\\\"}


class SyntaxError_(ValueError):
    """logfmt 行畸形(未闭合引号或闭合后紧跟非空白)。"""


def _needs_quote(text: str) -> bool:
    if text == "":
        return False
    for char in text:
        if char in " =\\"" or ord(char) < 0x20 or ord(char) == 0x7F:
            return True
    return False


def quote(text: str) -> str:
    """按需加引号并转义。注意: 先判断原文要不要引号, 再决定转义 —— 顺序反了会漏。"""
    if not _needs_quote(text):
        return text
    escaped = (
        text.replace("\\\\", "\\\\\\\\")
        .replace('"', '\\\\"')
        .replace("\\n", "\\\\n")
        .replace("\\t", "\\\\t")
        .replace("\\r", "\\\\r")
    )
    return '"' + escaped + '"'


def format_line(fields: dict[str, Any]) -> str:
    parts: list[str] = []
    for key, value in fields.items():
        name = str(key)
        if name == "" or any(ch in " =\\"" or ord(ch) < 0x20 for ch in name):
            raise ValueError("键不合法: " + repr(key))
        if value is True and not isinstance(value, str):
            parts.append(name + "=true")
            continue
        text = "" if value is None else str(value)
        quoted = quote(text)
        parts.append(name + "=" + quoted if quoted != "" or text == "" else name)
    return " ".join(parts)


def _unescape(text: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\\\" and index + 1 < len(text):
            nxt = text[index + 1]
            if nxt in _ESCAPES:
                out.append(_ESCAPES[nxt])
                index += 2
                continue
        out.append(char)
        index += 1
    return "".join(out)


def parse_line(line: str) -> dict[str, str]:
    """解析一行; 裸值不解转义, 引号值才解。"""
    text = str(line)
    result: dict[str, str] = {}
    index = 0
    length = len(text)

    while index < length:
        while index < length and text[index] <= " ":
            index += 1
        if index >= length:
            break

        key_start = index
        while index < length and text[index] != "=" and text[index] > " " and text[index] != '"':
            index += 1
        key = text[key_start:index]
        if not key:
            index += 1
            continue

        if index >= length or text[index] != "=":
            result[key] = "true"
            continue

        index += 1
        if index < length and text[index] == '"':
            index += 1
            chars: list[str] = []
            closed = False
            while index < length:
                char = text[index]
                if char == "\\\\" and index + 1 < length:
                    chars.append(char)
                    chars.append(text[index + 1])
                    index += 2
                    continue
                if char == '"':
                    closed = True
                    index += 1
                    break
                chars.append(char)
                index += 1
            if not closed:
                raise SyntaxError_("引号没有闭合: " + repr(line))
            if index < length and text[index] > " ":
                raise SyntaxError_("闭合引号后面跟了非空白字符: " + repr(line))
            result[key] = _unescape("".join(chars))
            continue

        value_start = index
        while index < length and text[index] > " " and text[index] != '"':
            index += 1
        result[key] = text[value_start:index]

    return result
''',
    "tests/test_format.py": '''import pytest

from logfmt import format_line


def test_simple_fields() -> None:
    assert format_line({"level": "info", "user": 42}) == "level=info user=42"


def test_value_with_space_is_quoted() -> None:
    assert format_line({"msg": "hello world"}) == 'msg="hello world"'


def test_value_with_equals_is_quoted() -> None:
    assert format_line({"expr": "a=b"}) == 'expr="a=b"'


def test_quotes_are_escaped() -> None:
    assert format_line({"msg": 'say "hi"'}) == 'msg="say \\\\"hi\\\\""'


def test_newlines_escaped() -> None:
    assert format_line({"msg": "a\\nb"}) == 'msg="a\\\\nb"'


def test_backslash_alone_does_not_force_quotes() -> None:
    """go-logfmt 的做法: 反斜杠不是必须加引号的字符, 否则 Windows 路径会变得很怪。"""
    assert format_line({"path": r"C:\\logs\\app.log"}) == "path=C:\\\\logs\\\\app.log"


def test_empty_value() -> None:
    assert format_line({"k": ""}) == "k="


def test_none_becomes_empty() -> None:
    assert format_line({"k": None}) == "k="


def test_bool_true_renders_as_true() -> None:
    assert format_line({"ok": True}) == "ok=true"


def test_invalid_key_rejected() -> None:
    with pytest.raises(ValueError):
        format_line({"a b": 1})
    with pytest.raises(ValueError):
        format_line({"a=b": 1})
''',
    "tests/test_parse.py": '''import pytest

from logfmt import format_line, parse_line, SyntaxError_


def test_basic_pairs() -> None:
    assert parse_line("level=info user=42") == {"level": "info", "user": "42"}


def test_quoted_value_with_space() -> None:
    assert parse_line('msg="hello world" level=info') == {"msg": "hello world", "level": "info"}


def test_bare_key_is_flag_true() -> None:
    assert parse_line("verbose level=info") == {"verbose": "true", "level": "info"}


def test_key_with_trailing_equals_is_empty() -> None:
    """key= 是空值, 与只有 key 的旗标不同。"""
    assert parse_line("k=") == {"k": ""}
    assert parse_line("k") == {"k": "true"}


def test_escapes_only_decoded_in_quoted_values() -> None:
    """这是整个格式最容易写错的地方: 裸值里的反斜杠是字面字符。"""
    assert parse_line("path=C:\\\\logs\\\\app.log") == {"path": "C:\\\\logs\\\\app.log"}
    assert parse_line('msg="a\\\\nb"') == {"msg": "a\\nb"}


def test_quoted_escapes() -> None:
    assert parse_line('msg="tab\\\\there"') == {"msg": "tab\\there"}


def test_quoted_quote_escape() -> None:
    assert parse_line('msg="say \\\\"hi\\\\""') == {"msg": 'say "hi"'}


def test_multiple_spaces_and_tabs() -> None:
    assert parse_line("a=1\\t\\tb=2") == {"a": "1", "b": "2"}


def test_empty_line() -> None:
    assert parse_line("") == {}


def test_trailing_garbage_after_quote_is_error() -> None:
    with pytest.raises(SyntaxError_):
        parse_line('msg="hello"world')


def test_unterminated_quote_is_error() -> None:
    with pytest.raises(SyntaxError_):
        parse_line('msg="hello')


def test_roundtrip_complex() -> None:
    fields = {
        "msg": 'say "hi"\\nnext',
        "path": r"C:\\logs\\app.log",
        "n": 42,
        "empty": "",
    }
    line = format_line(fields)
    parsed = parse_line(line)
    assert parsed["msg"] == fields["msg"]
    assert parsed["path"] == fields["path"]
    assert parsed["n"] == "42"
    assert parsed["empty"] == ""
''',
}

CHALLENGE = {
    "target": "logfmt/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 logfmt/challenge.py 中实现 extract(line, keys) -> dict: "
        "用 logfmt.codec.parse_line 解析, 只保留给定 keys 里存在的字段。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from logfmt.challenge import extract


def test_extract() -> None:
    assert extract("level=info msg=hi user=42", ["level", "user"]) == {"level": "info", "user": "42"}
''',
}
