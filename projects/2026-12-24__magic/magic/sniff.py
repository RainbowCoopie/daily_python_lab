# 魔数嗅探: 只读文件头, 不依赖扩展名。
from __future__ import annotations

import zipfile
from pathlib import Path

HEAD_BYTES = 16

# (前缀, MIME); 顺序有讲究: 更长的前缀要排在更短的前面
SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"BM", "image/bmp"),
    (b"%PDF-", "application/pdf"),
    (b"PK\x03\x04", "application/zip"),
    (b"PK\x05\x06", "application/zip"),
    (b"\x1f\x8b", "application/gzip"),
    (b"BZh", "application/x-bzip2"),
    (b"\xfd7zXZ\x00", "application/x-xz"),
    (b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed"),
    (b"Rar!\x1a\x07", "application/vnd.rar"),
    (b"\x7fELF", "application/x-executable"),
    (b"SQLite format 3\x00", "application/vnd.sqlite3"),
    (b"OggS", "audio/ogg"),
    (b"fLaC", "audio/flac"),
    (b"\x00asm", "application/wasm"),
    (b"MZ", "application/vnd.microsoft.portable-executable"),
)


def sniff(head: bytes) -> str | None:
    """只看前几十字节; 认不出返回 None。"""
    data = bytes(head)
    if data.startswith(b"RIFF") and len(data) >= 12:
        form = data[8:12]
        if form == b"WEBP":
            return "image/webp"
        if form == b"WAVE":
            return "audio/wav"
        if form == b"AVI ":
            return "video/x-msvideo"
    for prefix, mime in SIGNATURES:
        if data.startswith(prefix):
            return mime
    return None


def _office_kind(path: Path) -> str:
    """ZIP 只是容器: 看目录里的条目名区分 Office 文档, 不解压内容。"""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return "application/zip"
    if "word/document.xml" in names:
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if "xl/workbook.xml" in names:
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if "ppt/presentation.xml" in names:
        return "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    return "application/zip"


def sniff_file(path: str | Path) -> str | None:
    """读文件头判类型; 是 ZIP 时再看内部条目。"""
    target = Path(path)
    with open(target, "rb") as handle:
        head = handle.read(HEAD_BYTES)
    mime = sniff(head)
    if mime == "application/zip":
        return _office_kind(target)
    return mime


def extension_matches(mime: str | None, filename: str) -> bool:
    """声明的扩展名是否与嗅探结果一致(常见别名视为一致)。"""
    aliases = {
        "image/jpeg": {".jpg", ".jpeg"},
        "image/png": {".png"},
        "image/gif": {".gif"},
        "image/webp": {".webp"},
        "image/bmp": {".bmp"},
        "application/pdf": {".pdf"},
        "application/zip": {".zip"},
        "application/gzip": {".gz", ".tgz"},
        "application/x-bzip2": {".bz2"},
        "application/x-xz": {".xz"},
        "application/x-7z-compressed": {".7z"},
        "application/vnd.rar": {".rar"},
        "audio/ogg": {".ogg", ".oga"},
        "audio/flac": {".flac"},
        "audio/wav": {".wav"},
        "application/wasm": {".wasm"},
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": {".docx"},
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {".xlsx"},
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": {".pptx"},
    }
    if mime is None:
        return False
    suffix = Path(filename).suffix.lower()
    return suffix in aliases.get(mime, set())
