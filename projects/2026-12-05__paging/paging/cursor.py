# 游标编码: base64url, 无填充。
from __future__ import annotations

import base64
import json
from typing import Any


def encode_cursor(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(token: str) -> Any:
    body = str(token).strip()
    if not body:
        raise ValueError("空游标")
    if "=" in body:
        raise ValueError("游标不应带填充; 只接受无填充的 base64url")
    if "+" in body or "/" in body:
        raise ValueError("游标必须是 base64url 字符集(- 与 _)")
    padding = "=" * (-len(body) % 4)
    try:
        raw = base64.urlsafe_b64decode(body + padding)
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("无法解析的游标: " + repr(token)) from exc
