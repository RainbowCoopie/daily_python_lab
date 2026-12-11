# 清单读写与校验。
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

DIGEST_LEN = 64
CHUNK = 1 << 20
ESCAPE_PREFIX = "\\"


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
    return "\\" in name or "\n" in name


def _escape_name(name: str) -> str:
    return name.replace("\\", "\\\\").replace("\n", "\\n")


def _unescape_name(name: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(name):
        char = name[index]
        if char == "\\" and index + 1 < len(name):
            nxt = name[index + 1]
            if nxt == "n":
                out.append("\n")
                index += 2
                continue
            if nxt == "\\":
                out.append("\\")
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
    body = line.rstrip("\r\n")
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
