'''校验和清单: sha256sum 那种 `<摘要>  <路径>` 格式的生成、解析与校验, 含行首转义规则。

灵感来源:
- 格式定义: 默认输出是"摘要 + 一个空格 + 模式字符('*' 表示二进制, ' ' 表示文本) + 文件名",
  所以文本模式下是两个空格
  (https://man.freebsd.org/cgi/man.cgi?query=sha256sum)
- 一个真实事故: GNU coreutils 在**文件名含反斜杠或换行**时, 会给整行加 `\\` 前缀并把那些字符
  转义。Windows 上路径全是反斜杠, 于是输出行以 `\\` 开头; 脚本若直接取第一个字段,
  就会拿到 `\\93a18010...` 这种带前缀的"摘要", 于是校验明明正确却报不匹配
  (https://github.com/leynos/shared-actions/issues/431)
- 关于"路径当作文本"的边界讨论: coreutils 只转义反斜杠与换行这两个字符, 其余字节原样输出,
  无效 Unicode 也不处理
  (https://sources.debian.org/src/rust-b3sum/1.2.0-1/what_does_check_do.md/)

为什么值得单独做一层: 清单文件是"跨机器验证产物没被改过"的最小手段, 但它同时是**文本格式**,
于是路径里的特殊字符会跟格式本身打架。写对这两条规则, 才能保证在 Windows 上生成的清单
在 Linux 上也能校验通过。
'''

SLUG = "cksum"
TITLE = "校验和清单"
TAGS = ["sha256sum", "清单格式", "路径转义", "完整性校验"]
PKG = "cksum"
SUMMARY = "生成与解析 sha256sum 风格的清单: 摘要 + 模式字符 + 路径, 并按规则处理行首反斜杠转义。"
STACK_NOTES = [
    "文本模式是两个空格, 二进制模式是「空格 + 星号」—— 差一个字符就会解析错位",
    "路径含反斜杠或换行时整行加 \\ 前缀并转义, 这是 Windows 上最容易踩的一处",
    "解析时先看行首有没有 \\, 有则按规则反转义, 否则把 Windows 路径当成转义序列",
]
NOTES = """
格式只有一行, 但有两个坑:

**坑一: 模式字符**。行是 `摘要 + 空格 + 模式字符 + 文件名`, 文本模式的模式字符本身是空格,
于是看起来像"两个空格"。用 `split()` 或 `split(" ")` 去解析会把这种差别抹掉,
拿到错误的文件名(比如丢掉开头的空格)。

**坑二: 行首的 `\\\\`**。文件名里含反斜杠或换行时, coreutils 会:
1. 在整行最前面加一个反斜杠;
2. 把文件名里的 `\\\\` 写成 `\\\\\\\\`, 换行写成 `\\\\n`。
所以解析时必须**先检查行首有没有 `\\\\`**, 有才做反转义。
反过来, 如果无视这个规则, Windows 路径 `C:\\dir\\a.txt` 里的 `\\d` `\\a` 会被当成非法转义序列,
或者更糟 —— 被静默地重新解释。

**实用建议**: 如果清单只在自己的工具链里流转, 生成时把路径统一改成正斜杠 (`path.as_posix()`),
就完全不需要转义, 而且跨平台都认。这个模块保留完整转义逻辑, 是为了能读写别的工具生成的清单。
"""

FILES = {
    "cksum/__init__.py": '''from .manifest import (
    DIGEST_LEN,
    ManifestError,
    Entry,
    digest_file,
    format_line,
    parse_line,
    parse_manifest,
    verify,
)

__all__ = [
    "DIGEST_LEN",
    "ManifestError",
    "Entry",
    "digest_file",
    "format_line",
    "parse_line",
    "parse_manifest",
    "verify",
]
''',
    "cksum/manifest.py": '''# 清单读写与校验。
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

DIGEST_LEN = 64
CHUNK = 1 << 20
ESCAPE_PREFIX = "\\\\"


class ManifestError(ValueError):
    """清单行不合规范。"""


@dataclass(frozen=True)
class Entry:
    digest: str
    path: str
    binary: bool = False


def digest_file(path: str | Path) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            sha.update(block)
    return sha.hexdigest()


def _needs_escape(name: str) -> bool:
    return "\\\\" in name or "\\n" in name


def _escape_name(name: str) -> str:
    return name.replace("\\\\", "\\\\\\\\").replace("\\n", "\\\\n")


def _unescape_name(name: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(name):
        char = name[index]
        if char == "\\\\" and index + 1 < len(name):
            nxt = name[index + 1]
            if nxt == "n":
                out.append("\\n")
                index += 2
                continue
            if nxt == "\\\\":
                out.append("\\\\")
                index += 2
                continue
        out.append(char)
        index += 1
    return "".join(out)


def format_line(digest: str, path: str, *, binary: bool = False) -> str:
    """生成一行清单。文本模式是两个空格, 二进制模式是空格加星号。"""
    body = str(digest).strip().lower()
    if len(body) != DIGEST_LEN or any(ch not in "0123456789abcdef" for ch in body):
        raise ManifestError("摘要必须是 64 位十六进制, 收到 " + repr(digest))

    name = str(path)
    marker = "*" if binary else " "
    if _needs_escape(name):
        return ESCAPE_PREFIX + body + " " + marker + _escape_name(name)
    return body + " " + marker + name


def parse_line(line: str) -> Entry:
    body = line.rstrip("\\r\\n")
    escaped = body.startswith(ESCAPE_PREFIX)
    if escaped:
        body = body[len(ESCAPE_PREFIX) :]
    if len(body) < DIGEST_LEN + 2:
        raise ManifestError("清单行太短: " + repr(line))

    digest = body[:DIGEST_LEN].lower()
    if any(ch not in "0123456789abcdef" for ch in digest):
        raise ManifestError("摘要不是十六进制: " + repr(line))

    # 格式是 摘要 + 空格 + 模式字符 + 名字, 所以三个位置分别是 64 / 65 / 66
    if body[DIGEST_LEN] != " ":
        raise ManifestError("摘要后面应当紧跟一个空格: " + repr(line))

    marker = body[DIGEST_LEN + 1]
    if marker not in (" ", "*"):
        raise ManifestError("缺少模式字符(* 或空格): " + repr(line))

    name = body[DIGEST_LEN + 2 :]
    if escaped:
        name = _unescape_name(name)
    return Entry(digest=digest, path=name, binary=marker == "*")


def parse_manifest(text: str) -> list[Entry]:
    """解析整份清单; 空行与 # 注释跳过。"""
    entries: list[Entry] = []
    for raw in str(text).splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        entries.append(parse_line(raw))
    return entries


def verify(manifest: str | Iterable[Entry], root: str | Path) -> list[dict[str, str]]:
    """按清单逐个校验, 返回 [{path, status}], status 取 ok / mismatch / missing。"""
    entries = parse_manifest(manifest) if isinstance(manifest, str) else list(manifest)
    base = Path(root)
    results: list[dict[str, str]] = []
    for entry in entries:
        target = base / entry.path
        if not target.is_file():
            results.append({"path": entry.path, "status": "missing"})
            continue
        actual = digest_file(target)
        results.append(
            {"path": entry.path, "status": "ok" if actual == entry.digest else "mismatch"}
        )
    return results
''',
    "tests/test_format.py": '''import pytest

from cksum import DIGEST_LEN, ManifestError, format_line, parse_line

HEX = "a" * DIGEST_LEN


def test_text_mode_has_two_spaces() -> None:
    line = format_line(HEX, "data.csv")
    assert line == HEX + "  data.csv"
    # 下标 64 是分隔空格, 65 是模式字符(文本模式下它本身也是空格)
    assert line[DIGEST_LEN] == " "
    assert line[DIGEST_LEN + 1] == " "


def test_binary_mode_uses_asterisk() -> None:
    assert format_line(HEX, "data.csv", binary=True) == HEX + " *data.csv"


def test_parse_text_line() -> None:
    entry = parse_line(HEX + "  data.csv")
    assert entry.digest == HEX
    assert entry.path == "data.csv"
    assert entry.binary is False


def test_parse_binary_line() -> None:
    entry = parse_line(HEX + " *data.csv")
    assert entry.binary is True


def test_path_with_leading_space_survives() -> None:
    """用 split() 解析会把文件名开头的空格吃掉, 所以必须按固定位置切。"""
    entry = parse_line(format_line(HEX, " leading.txt"))
    assert entry.path == " leading.txt"


def test_backslash_path_gets_escape_prefix() -> None:
    """Windows 路径全是反斜杠, 这一行会以反斜杠开头 —— 真实事故就出在这里。"""
    line = format_line(HEX, r"C:\\dir\\a.txt")
    assert line.startswith("\\\\")
    assert "\\\\\\\\" in line


def test_roundtrip_backslash_path() -> None:
    original = r"C:\\dir\\a.txt"
    assert parse_line(format_line(HEX, original)).path == original


def test_newline_in_path_is_escaped() -> None:
    line = format_line(HEX, "a\\nb.txt")
    assert "\\\\n" in line
    assert parse_line(line).path == "a\\nb.txt"


def test_plain_path_has_no_prefix() -> None:
    assert not format_line(HEX, "plain.txt").startswith("\\\\")


def test_uppercase_digest_normalised() -> None:
    entry = parse_line("A" * DIGEST_LEN + "  f.txt")
    assert entry.digest == "a" * DIGEST_LEN


@pytest.mark.parametrize(
    "line",
    ["too short", "z" * DIGEST_LEN + "  f.txt", HEX + "Xf.txt", ""],
)
def test_invalid_lines_rejected(line: str) -> None:
    with pytest.raises(ManifestError):
        parse_line(line)


def test_format_rejects_bad_digest() -> None:
    with pytest.raises(ManifestError):
        format_line("abc", "f.txt")
''',
    "tests/test_verify.py": '''from pathlib import Path

import pytest

from cksum import digest_file, format_line, parse_manifest, verify


def test_skips_blank_and_comment_lines() -> None:
    text = "# 这是注释\\n\\n" + "a" * 64 + "  a.txt\\n"
    assert len(parse_manifest(text)) == 1


def test_parse_multiple_entries() -> None:
    text = "a" * 64 + "  a.txt\\n" + "b" * 64 + "  b.txt\\n"
    assert [entry.path for entry in parse_manifest(text)] == ["a.txt", "b.txt"]


def test_verify_ok(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_text("hello", encoding="utf-8")
    manifest = format_line(digest_file(target), "a.txt")
    assert verify(manifest, tmp_path) == [{"path": "a.txt", "status": "ok"}]


def test_verify_mismatch(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_text("hello", encoding="utf-8")
    manifest = format_line("b" * 64, "a.txt")
    assert verify(manifest, tmp_path)[0]["status"] == "mismatch"


def test_verify_missing(tmp_path: Path) -> None:
    manifest = format_line("c" * 64, "ghost.txt")
    assert verify(manifest, tmp_path)[0]["status"] == "missing"


def test_digest_file_matches_hashlib(tmp_path: Path) -> None:
    import hashlib

    target = tmp_path / "a.bin"
    payload = bytes(range(256)) * 10
    target.write_bytes(payload)
    assert digest_file(target) == hashlib.sha256(payload).hexdigest()


def test_verify_roundtrip_with_odd_name(tmp_path: Path) -> None:
    """带空格的文件名也要能原样校验通过。"""
    target = tmp_path / "带 空格 的名字.txt"
    target.write_text("x", encoding="utf-8")
    manifest = format_line(digest_file(target), target.name)
    assert verify(manifest, tmp_path)[0]["status"] == "ok"
''',
}

CHALLENGE = {
    "target": "cksum/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 cksum/challenge.py 中实现 summarise(results) -> str: "
        "用 cksum.manifest.verify 的返回结构, 统计并返回 "
        "'共 3 个文件: 2 个通过, 1 个不一致, 0 个缺失'。不得修改其他模块。"
    ),
    "tests_content": '''from cksum.challenge import summarise


def test_counts() -> None:
    results = [
        {"path": "a", "status": "ok"},
        {"path": "b", "status": "ok"},
        {"path": "c", "status": "mismatch"},
    ]
    assert summarise(results) == "共 3 个文件: 2 个通过, 1 个不一致, 0 个缺失"


def test_empty() -> None:
    assert summarise([]) == "共 0 个文件: 0 个通过, 0 个不一致, 0 个缺失"
''',
}
