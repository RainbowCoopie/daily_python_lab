# Cache-Control 解析 / 新鲜度 / ETag 比较。
from __future__ import annotations


def _split_outside_quotes(text: str, separator: str) -> list[str]:
    """只在引号外切分; 引号内的 \\" 是转义。"""
    parts: list[str] = []
    buffer: list[str] = []
    in_quotes = False
    index = 0
    while index < len(text):
        char = text[index]
        if in_quotes and char == "\\" and index + 1 < len(text):
            buffer.append(char)
            buffer.append(text[index + 1])
            index += 2
            continue
        if char == '"':
            in_quotes = not in_quotes
        if char == separator and not in_quotes:
            parts.append("".join(buffer))
            buffer = []
        else:
            buffer.append(char)
        index += 1
    parts.append("".join(buffer))
    return parts


def _unquote(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        inner = raw[1:-1]
        return inner.replace('\\"', '"').replace("\\\\", "\\")
    return raw


def parse_cache_control(value: str) -> dict[str, str | None]:
    """解析 Cache-Control; 指令名小写, 无值指令为 None。"""
    directives: dict[str, str | None] = {}
    for token in _split_outside_quotes(str(value), ","):
        piece = token.strip()
        if not piece:
            continue
        if "=" in piece:
            name, _, raw = piece.partition("=")
            directives[name.strip().lower()] = _unquote(raw.strip())
        else:
            directives[piece.lower()] = None
    return directives


def _seconds(directives: dict[str, str | None], name: str) -> int | None:
    value = directives.get(name)
    if value is None or not str(value).strip().lstrip("-").isdigit():
        return None
    number = int(str(value).strip())
    return number if number >= 0 else None


def freshness_lifetime(directives: dict[str, str | None], *, shared: bool = False) -> int | None:
    """新鲜度寿命(秒): 共享缓存优先 s-maxage, 否则 max-age; 都没有返回 None。"""
    if shared:
        shared_age = _seconds(directives, "s-maxage")
        if shared_age is not None:
            return shared_age
    return _seconds(directives, "max-age")


def is_fresh(age: int, directives: dict[str, str | None], *, shared: bool = False) -> bool:
    """age 严格小于寿命才算新鲜; 等于即已过期。"""
    lifetime = freshness_lifetime(directives, shared=shared)
    if lifetime is None:
        return False
    return age < lifetime


def parse_etag(value: str) -> tuple[str, bool]:
    """返回(不透明标签(含引号), 是否弱标签)。"""
    text = str(value).strip()
    weak = text.startswith("W/")
    if weak:
        text = text[2:].strip()
    if len(text) < 2 or text[0] != '"' or text[-1] != '"':
        raise ValueError("ETag 必须是用双引号包住的不透明标签: " + repr(value))
    return text, weak


def _candidates(header_value: str) -> list[str]:
    return [piece.strip() for piece in _split_outside_quotes(str(header_value), ",") if piece.strip()]


def etag_matches(if_none_match: str, etag: str) -> bool:
    """If-None-Match 的匹配: 弱比较, 只要不透明标签相同就算匹配。"""
    header = str(if_none_match).strip()
    if header == "*":
        return True
    opaque, _ = parse_etag(etag)
    for candidate in _candidates(header):
        try:
            other, _ = parse_etag(candidate)
        except ValueError:
            continue
        if other == opaque:
            return True
    return False


def etag_strong_match(left: str, right: str) -> bool:
    """强比较: 两边都不能是弱标签, 且不透明标签逐字符相同。"""
    left_tag, left_weak = parse_etag(left)
    right_tag, right_weak = parse_etag(right)
    if left_weak or right_weak:
        return False
    return left_tag == right_tag
