'''Base64 变体与规范性校验: 标准字母表 / URL 安全 / 无填充, 以及 "填充位必须为零" 的规范要求。

灵感来源:
- RFC 4648 §3.5: Base64 的**填充位属于规范编码的一部分, 必须为零**。宽松解码器把填充字符当成零位
  却不检查它前面的字符, 于是 `AB==`、`AAB=` 这种非规范拼法也被成功解码 ——
  有项目专门为此提了拒绝补丁
  (https://github.com/TelegramMessenger/Loom/pull/1135)
- CPython 也在推进 `canonical=True` 的严格模式, 拒绝 base32/64 的非规范填充位
  (https://github.com/python/cpython/pull/146312)
- base64url 的差别: `+`→`-`, `/`→`_`, 而 **JWT 省掉了结尾的 `=` 填充**
  (https://pkg.go.dev/github.com/kataras/jwt@v0.1.16)

为什么值得单独做一层: Base64 看起来是"编码不算加密"的简单活, 但它常被当作**标识符**使用 ——
JWT 段、token、缓存键。如果同一个字节串能有两种合法拼法(`AA==` 与 `AB==` 解出的字节相同),
那基于字符串的比较、去重、签名校验就都能被绕过。所以严格模式必须拒绝非规范拼法。
'''

SLUG = "b64x"
TITLE = "Base64 变体与规范校验"
TAGS = ["Base64", "base64url", "RFC 4648", "非规范编码"]
PKG = "b64x"
SUMMARY = '标准/URL 安全/无填充的 Base64 编解码, 并拒绝 "填充位非零" 的非规范拼法(如 AB==)。'
STACK_NOTES = [
    "填充位必须为零: AB== 与 AA== 解出同一个字节, 但只有 AA== 是规范编码",
    "JWT 用无填充的 base64url: 字母表换成 - 与 _, 且没有结尾的 =",
    "严格解码: 输入必须是规范形式(带填充)或其去掉填充的样子, 其它一律拒绝",
]
NOTES = """
**什么是"非规范填充"**: 两个 Base64 字符携带 12 位, 但只装 1 个字节(8 位)时, 剩下的 4 位是填充位。
规范要求它们全为零。`AA==` 的第二个字符是"A"(000000) —— 填充位零;
`AB==` 的第二个字符是"B"(000001) —— 填进了 1, 属于非规范拼法。宽松解码器照样把它解成 0x00。

**为什么要在意**: 如果 `AA==` 与 `AB==` 都被接受, 那么"同一个内容两种写法"就成了绕过字符串比较、
去重、白名单的手段(这就是所谓的编码混淆)。

**本模块的严格解码**: 合法输入只有两种 —— 规范编码本身(带 `=` 填充), 或把结尾 `=` 去掉的同一串。
长度、字母表、填充位任一不合就抛 `Base64Error`。`is_canonical()` 用来做"是不是规范拼法"的判定。

**base64url**: 把 `+` `/` 换成 `-` `_`(以免在 URL 里要转义), JWT 还省掉填充。
本模块的 `encode_urlsafe` 输出无填充形式; 解码同时接受带填充与不带填充。
"""

FILES = {
    "b64x/__init__.py": '''from .codec import (
    Base64Error,
    decode,
    decode_urlsafe,
    encode,
    encode_urlsafe,
    is_canonical,
)

__all__ = [
    "Base64Error",
    "encode",
    "decode",
    "encode_urlsafe",
    "decode_urlsafe",
    "is_canonical",
]
''',
    "b64x/codec.py": '''# Base64 编解码 + 规范性校验。
from __future__ import annotations

import base64
import binascii


class Base64Error(ValueError):
    """不是规范的 Base64 编码。"""


def _encode_bytes(data: bytes, *, urlsafe: bool) -> str:
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("encode 只接受 bytes")
    encoder = base64.urlsafe_b64encode if urlsafe else base64.b64encode
    return encoder(bytes(data)).decode("ascii")


def encode(data: bytes) -> str:
    return _encode_bytes(data, urlsafe=False)


def encode_urlsafe(data: bytes) -> str:
    """URL 安全字母表, 且不带结尾的 = 填充(JWT 的做法)。"""
    return _encode_bytes(data, urlsafe=True).rstrip("=")


def decode(text: str, *, urlsafe: bool = False) -> bytes:
    """严格解码: 只接受规范拼法或其去掉填充的形式。"""
    raw = str(text).strip()
    if raw == "":
        return b""
    padded = raw + "=" * (-len(raw) % 4)
    altchars = b"-_" if urlsafe else None
    try:
        data = base64.b64decode(padded.encode("ascii"), altchars=altchars, validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise Base64Error("不是合法的 Base64: " + repr(text)) from exc

    canonical = _encode_bytes(data, urlsafe=urlsafe)
    if raw not in (canonical, canonical.rstrip("=")):
        raise Base64Error("非规范的编码(填充位非零或填充形式不对): " + repr(text))
    return data


def decode_urlsafe(text: str) -> bytes:
    return decode(text, urlsafe=True)


def is_canonical(text: str, *, urlsafe: bool = False) -> bool:
    try:
        decode(text, urlsafe=urlsafe)
    except Base64Error:
        return False
    return True
''',
    "tests/test_encode.py": '''import base64

from b64x import encode, encode_urlsafe


def test_encode_matches_stdlib() -> None:
    assert encode(b"hello") == base64.b64encode(b"hello").decode()


def test_known_vectors() -> None:
    assert encode(b"") == ""
    assert encode(b"f") == "Zg=="
    assert encode(b"fo") == "Zm8="
    assert encode(b"foo") == "Zm9v"


def test_encode_bytes_with_non_ascii() -> None:
    assert encode("中文".encode("utf-8")) == base64.b64encode("中文".encode()).decode()


def test_urlsafe_uses_dash_and_underscore() -> None:
    raw = b"\\xfb\\xff\\xfe"
    encoded = encode_urlsafe(raw)
    assert "-" in encoded or "_" in encoded
    assert "+" not in encoded and "/" not in encoded


def test_urlsafe_has_no_padding() -> None:
    assert encode_urlsafe(b"f") == "Zg"
    assert "=" not in encode_urlsafe(b"foob")


def test_standard_and_urlsafe_differ_only_in_alphabet() -> None:
    raw = bytes(range(256))
    standard = encode(raw).rstrip("=")
    urlsafe = encode_urlsafe(raw)
    assert standard.replace("+", "-").replace("/", "_") == urlsafe


def test_encode_rejects_str() -> None:
    try:
        encode("text")      # type: ignore[arg-type]
    except TypeError:
        return
    raise AssertionError("str 应当被拒绝")
''',
    "tests/test_decode.py": '''import pytest

from b64x import Base64Error, decode, decode_urlsafe, encode, encode_urlsafe, is_canonical


def test_roundtrip_standard() -> None:
    for raw in (b"", b"f", b"fo", b"foo", b"hello world", bytes(range(256))):
        assert decode(encode(raw)) == raw


def test_roundtrip_urlsafe() -> None:
    raw = b"\\xfb\\xff\\xfe\\x00"
    assert decode_urlsafe(encode_urlsafe(raw)) == raw


def test_decode_accepts_unpadded() -> None:
    assert decode("Zg") == b"f"
    assert decode("Zm8") == b"fo"


def test_decode_accepts_padded() -> None:
    assert decode("Zg==") == b"f"


def test_decode_rejects_nonzero_pad_bits() -> None:
    """AB== 与 AA== 解出同一字节, 但填充位非零 —— 必须拒绝。"""
    assert decode("AA==") == b"\\x00"
    with pytest.raises(Base64Error):
        decode("AB==")


def test_decode_rejects_noncanonical_three_char_tail() -> None:
    assert decode("AAA=") == b"\\x00\\x00"
    with pytest.raises(Base64Error):
        decode("AAB=")


def test_decode_rejects_bad_padding_form() -> None:
    with pytest.raises(Base64Error):
        decode("Zg=")


def test_decode_rejects_invalid_characters() -> None:
    with pytest.raises(Base64Error):
        decode("!!!!")


def test_decode_rejects_impossible_length() -> None:
    with pytest.raises(Base64Error):
        decode("A")


def test_standard_decode_rejects_urlsafe_chars() -> None:
    with pytest.raises(Base64Error):
        decode("ab-_")


def test_urlsafe_decode_rejects_standard_chars() -> None:
    with pytest.raises(Base64Error):
        decode_urlsafe("ab+/")


def test_decode_urlsafe_accepts_padded_and_unpadded() -> None:
    raw = b"\\xfb\\xff"
    padded = encode_urlsafe(raw) + "="
    assert decode_urlsafe(encode_urlsafe(raw)) == raw
    assert decode_urlsafe(padded) == raw


def test_is_canonical() -> None:
    assert is_canonical("AA==") is True
    assert is_canonical("AA") is True
    assert is_canonical("AB==") is False
    assert is_canonical("not base64", urlsafe=False) is False


def test_is_canonical_urlsafe() -> None:
    assert is_canonical("-_8", urlsafe=True) is True
    assert is_canonical("-_8", urlsafe=False) is False


def test_empty_roundtrip() -> None:
    assert encode(b"") == ""
    assert decode("") == b""
    assert encode_urlsafe(b"") == ""
    assert decode_urlsafe("") == b""


def test_whitespace_is_stripped() -> None:
    assert decode("  Zg==  ") == b"f"


def test_two_byte_tail_padding() -> None:
    assert decode("Zm8=") == b"fo"
    assert decode("Zm8") == b"fo"
    with pytest.raises(Base64Error):
        decode("Zm9=")
''',
}

CHALLENGE = {
    "target": "b64x/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 b64x/challenge.py 中实现 diagnose(text: str) -> str: "
        "用 b64x.codec.decode 判断, 合法返回 'ok', 否则返回 'invalid'; 空串返回 'empty'。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from b64x.challenge import diagnose


def test_diagnose() -> None:
    assert diagnose("") == "empty"
    assert diagnose("AA==") == "ok"
    assert diagnose("AB==") == "invalid"
''',
}
