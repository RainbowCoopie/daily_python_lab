# Base64 编解码 + 规范性校验。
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
