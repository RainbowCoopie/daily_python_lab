'''文件类型嗅探: 只看文件头, 不信扩展名与 Content-Type。

灵感来源:
- MIME 嗅探的魔数表: PNG 以 `89 50 4E 47 0D 0A` 开头, JPEG 是 `FF D8 FF`,
  PDF 是 `%PDF-`, GIF 是 `GIF87a`/`GIF89a`……
  (https://datatracker.ietf.org/doc/pdf/draft-abarth-mime-sniff-06)
- 标准库的 `imghdr` 在 Python 3.13 被移除了(PEP 594), 官方建议改用 filetype / puremagic /
  python-magic 这类第三方库 —— 只认魔数这件事本身很小, 完全可以自己写
  (https://docs.python.org/3.14/library/imghdr.html)
- 一个必须知道的例外: **docx / xlsx / pptx 都是 ZIP 包**。只看魔数只能判成 application/zip;
  要继续区分, 得打开 zip 看它的条目(只读目录, 不解压)
  (https://inspector.pypi.io/project/rag-blocks/0.7/packages/1b/86/8b1ca6fe286aeb3004578df601ad1ed19f322fc8b112f99c7e6a7dd721/rag_blocks-0.7.0-py3-none-any.whl/rag_blocks/ingestion/detection.py)
- 上传校验的常识: 扩展名与 Content-Type 都是客户端说了算, 只有内容是真话
  (https://owasp.org/www-chapter-pune/meetups/2023/Jan/File-upload-Vulnerability-Praveen-Sutar.pptx.pdf)

为什么值得单独做一层: 上传校验、日志脱敏、数据管道分流都要先回答"这是什么文件"。
按扩展名判断等于把决定权交给发送方; 而按魔数判断有两个已知的边界要处理:
RIFF 容器要再看偏移 8 才知道是 WAV 还是 WEBP, ZIP 家族要再看内部条目才知道是哪种 Office 文档。
'''

SLUG = "magic"
TITLE = "文件类型嗅探（魔数）"
TAGS = ["magic bytes", "MIME", "上传校验", "ZIP 家族"]
PKG = "magic"
SUMMARY = "按文件头魔数判类型; 处理 RIFF 变体、ZIP 家族(Office 文档)与弱签名 MZ 的边界。"
STACK_NOTES = [
    "只看文件头: 扩展名与 Content-Type 都由客户端决定, 不能作为依据",
    "RIFF 容器要看偏移 8 的第四段才能分清 WAVE / WEBP / AVI",
    "docx/xlsx/pptx 都是 ZIP —— 要区分得读 zip 的条目名, 不代表要解压",
]
NOTES = """
**为什么不用扩展名/Content-Type**: 两者都是发送方给的。一个 `.png` 文件里可以是任何东西;
真正的类型只能从内容开头判断。

**两处必须多看一眼的边界**:
1. **RIFF 容器**: `RIFF` 只是容器头, 偏移 8 处的四个字节才是类型 —— `WEBP` 是图片,
   `WAVE` 是音频, `AVI ` 是视频。
2. **ZIP 家族**: `PK\\x03\\x04` 开头的可能是普通 zip, 也可能是 docx/xlsx/pptx/odt。
   本模块会在文件路径可用时打开 zip 读**目录**(不解压任何内容): 有 `word/document.xml` 判 docx,
   有 `xl/workbook.xml` 判 xlsx, 有 `ppt/presentation.xml` 判 pptx。

**弱签名**: `MZ` 只有两个字节, 一个恰好以 MZ 开头的纯文本也会被认成 Windows 可执行文件。
本模块保留它(确实常用), 但在文档里标明是弱签名 —— 用于安全判断时要再确认。
"""

FILES = {
    "magic/__init__.py": '''from .sniff import SIGNATURES, sniff, sniff_file

__all__ = ["SIGNATURES", "sniff", "sniff_file"]
''',
    "magic/sniff.py": '''# 魔数嗅探: 只读文件头, 不依赖扩展名。
from __future__ import annotations

import zipfile
from pathlib import Path

HEAD_BYTES = 16

# (前缀, MIME); 顺序有讲究: 更长的前缀要排在更短的前面
SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\\x89PNG\\r\\n\\x1a\\n", "image/png"),
    (b"\\xff\\xd8\\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"BM", "image/bmp"),
    (b"%PDF-", "application/pdf"),
    (b"PK\\x03\\x04", "application/zip"),
    (b"PK\\x05\\x06", "application/zip"),
    (b"\\x1f\\x8b", "application/gzip"),
    (b"BZh", "application/x-bzip2"),
    (b"\\xfd7zXZ\\x00", "application/x-xz"),
    (b"7z\\xbc\\xaf\\x27\\x1c", "application/x-7z-compressed"),
    (b"Rar!\\x1a\\x07", "application/vnd.rar"),
    (b"\\x7fELF", "application/x-executable"),
    (b"SQLite format 3\\x00", "application/vnd.sqlite3"),
    (b"OggS", "audio/ogg"),
    (b"fLaC", "audio/flac"),
    (b"\\x00asm", "application/wasm"),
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
''',
    "tests/test_sniff.py": '''import pytest

from magic import sniff

VECTORS = [
    (b"\\x89PNG\\r\\n\\x1a\\n" + b"\\x00" * 8, "image/png"),
    (b"\\xff\\xd8\\xff\\xe0" + b"\\x00" * 8, "image/jpeg"),
    (b"GIF87a" + b"\\x00" * 8, "image/gif"),
    (b"GIF89a" + b"\\x00" * 8, "image/gif"),
    (b"%PDF-1.7\\n", "application/pdf"),
    (b"PK\\x03\\x04" + b"\\x00" * 8, "application/zip"),
    (b"\\x1f\\x8b\\x08\\x00", "application/gzip"),
    (b"BZh9\\x00\\x00", "application/x-bzip2"),
    (b"\\xfd7zXZ\\x00\\x00", "application/x-xz"),
    (b"7z\\xbc\\xaf\\x27\\x1c\\x00", "application/x-7z-compressed"),
    (b"Rar!\\x1a\\x07\\x00", "application/vnd.rar"),
    (b"\\x7fELF\\x02\\x01", "application/x-executable"),
    (b"SQLite format 3\\x00", "application/vnd.sqlite3"),
    (b"OggS\\x00\\x02", "audio/ogg"),
    (b"fLaC\\x00\\x00", "audio/flac"),
    (b"\\x00asm\\x01\\x00", "application/wasm"),
]


@pytest.mark.parametrize("head,mime", VECTORS)
def test_signature_table(head: bytes, mime: str) -> None:
    assert sniff(head) == mime


def test_riff_webp() -> None:
    assert sniff(b"RIFF\\x20\\x00\\x00\\x00WEBPVP8 ") == "image/webp"


def test_riff_wave() -> None:
    assert sniff(b"RIFF\\x20\\x00\\x00\\x00WAVEfmt ") == "audio/wav"


def test_riff_avi() -> None:
    assert sniff(b"RIFF\\x20\\x00\\x00\\x00AVI LIST") == "video/x-msvideo"


def test_riff_without_form_is_unknown() -> None:
    assert sniff(b"RIFF\\x00\\x00\\x00\\x00JUNK") is None


def test_riff_too_short() -> None:
    assert sniff(b"RIFF") is None


def test_unknown_data_returns_none() -> None:
    assert sniff(b"hello, world") is None


def test_empty_input() -> None:
    assert sniff(b"") is None


def test_mz_weak_signature() -> None:
    assert sniff(b"MZ\\x90\\x00") == "application/vnd.microsoft.portable-executable"


def test_only_prefix_matters() -> None:
    assert sniff(b"%PDF-" + b"garbage" * 100) == "application/pdf"
''',
    "tests/test_file.py": '''import zipfile
from pathlib import Path

from magic import sniff_file
from magic.sniff import extension_matches


def _make_zip(path: Path, names: list[str]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "x")


def test_sniff_png_file(tmp_path: Path) -> None:
    target = tmp_path / "a.bin"
    target.write_bytes(b"\\x89PNG\\r\\n\\x1a\\n" + b"\\x00" * 100)
    assert sniff_file(target) == "image/png"


def test_plain_zip(tmp_path: Path) -> None:
    target = tmp_path / "a.zip"
    _make_zip(target, ["readme.txt"])
    assert sniff_file(target) == "application/zip"


def test_docx_detected_from_zip_entries(tmp_path: Path) -> None:
    target = tmp_path / "a.docx"
    _make_zip(target, ["word/document.xml", "[Content_Types].xml"])
    assert sniff_file(target).endswith("wordprocessingml.document")


def test_xlsx_detected_from_zip_entries(tmp_path: Path) -> None:
    target = tmp_path / "a.xlsx"
    _make_zip(target, ["xl/workbook.xml"])
    assert sniff_file(target).endswith("spreadsheetml.sheet")


def test_pptx_detected_from_zip_entries(tmp_path: Path) -> None:
    target = tmp_path / "a.pptx"
    _make_zip(target, ["ppt/presentation.xml"])
    assert sniff_file(target).endswith("presentationml.presentation")


def test_corrupt_zip_falls_back_to_zip(tmp_path: Path) -> None:
    target = tmp_path / "broken.zip"
    target.write_bytes(b"PK\\x03\\x04" + b"\\x00" * 32)
    assert sniff_file(target) == "application/zip"


def test_extension_matches_aliases() -> None:
    assert extension_matches("image/jpeg", "photo.JPG") is True
    assert extension_matches("image/jpeg", "photo.jpeg") is True


def test_extension_mismatch() -> None:
    assert extension_matches("image/png", "photo.jpg") is False
    assert extension_matches("image/png", "photo") is False


def test_extension_matches_none_mime() -> None:
    assert extension_matches(None, "a.png") is False


def test_extension_matches_docx() -> None:
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert extension_matches(mime, "报告.docx") is True
''',
}

CHALLENGE = {
    "target": "magic/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 magic/challenge.py 中实现 describe(head: bytes) -> str: "
        "用 magic.sniff.sniff, 认得出返回 MIME, 认不出返回 'unknown'。不得修改其他模块。"
    ),
    "tests_content": '''from magic.challenge import describe


def test_describe() -> None:
    assert describe(b"%PDF-1.4") == "application/pdf"
    assert describe(b"nope") == "unknown"
''',
}
