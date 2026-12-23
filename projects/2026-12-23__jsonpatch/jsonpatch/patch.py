# JSON Patch: 六个操作 + 原子性。
from __future__ import annotations

import copy
from typing import Any


class PatchError(ValueError):
    """补丁不合规范。"""


def _decode(token: str) -> str:
    # 顺序不能反: 先 ~1 再 ~0
    return token.replace("~1", "/").replace("~0", "~")


def parse_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise PatchError("JSON Pointer 必须以 / 开头: " + repr(pointer))
    return [_decode(token) for token in pointer[1:].split("/")]


def _array_index(token: str, length: int, *, allow_end: bool) -> int:
    if token == "-":
        if allow_end:
            return length
        raise PatchError("- 只能用在 add 的末尾")
    if not token.isdigit() or (len(token) > 1 and token[0] == "0"):
        raise PatchError("数组下标不合法: " + repr(token))
    index = int(token)
    limit = length if allow_end else length - 1
    if index > limit:
        raise PatchError("数组下标越界: " + token)
    return index


def resolve(document: Any, pointer: str) -> Any:
    """按指针取值; 取不到抛 PatchError。"""
    current = document
    for token in parse_pointer(pointer):
        if isinstance(current, dict):
            if token not in current:
                raise PatchError("键不存在: " + repr(token))
            current = current[token]
        elif isinstance(current, list):
            current = current[_array_index(token, len(current), allow_end=False)]
        else:
            raise PatchError("无法继续取值: " + repr(token))
    return current


def _parent_of(document: Any, tokens: list[str]) -> tuple[Any, str]:
    if not tokens:
        raise PatchError("根文档不能被定位为父节点")
    parent = document
    for token in tokens[:-1]:
        if isinstance(parent, dict):
            if token not in parent:
                raise PatchError("键不存在: " + repr(token))
            parent = parent[token]
        elif isinstance(parent, list):
            parent = parent[_array_index(token, len(parent), allow_end=False)]
        else:
            raise PatchError("无法继续取值: " + repr(token))
    return parent, tokens[-1]


def _add(document: Any, tokens: list[str], value: Any) -> None:
    if not tokens:
        raise PatchError("不能用 add 替换整个文档, 请用 replace")
    parent, last = _parent_of(document, tokens)
    if isinstance(parent, dict):
        parent[last] = value
    elif isinstance(parent, list):
        parent.insert(_array_index(last, len(parent), allow_end=True), value)
    else:
        raise PatchError("父节点既不是对象也不是数组")


def _remove(document: Any, tokens: list[str]) -> Any:
    parent, last = _parent_of(document, tokens)
    if isinstance(parent, dict):
        if last not in parent:
            raise PatchError("要删除的键不存在: " + repr(last))
        return parent.pop(last)
    if isinstance(parent, list):
        return parent.pop(_array_index(last, len(parent), allow_end=False))
    raise PatchError("父节点既不是对象也不是数组")


def _replace(document: Any, tokens: list[str], value: Any) -> None:
    parent, last = _parent_of(document, tokens)
    if isinstance(parent, dict):
        if last not in parent:
            raise PatchError("要替换的键不存在: " + repr(last))
        parent[last] = value
    elif isinstance(parent, list):
        parent[_array_index(last, len(parent), allow_end=False)] = value
    else:
        raise PatchError("父节点既不是对象也不是数组")


def _json_equal(left: Any, right: Any) -> bool:
    """按 JSON 语义判等: 数字按数值; 布尔与数字不相等。"""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_json_equal(left[k], right[k]) for k in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right))
    return type(left) is type(right) and left == right


def apply_patch(document: Any, operations: list[dict[str, Any]]) -> Any:
    """应用补丁并返回新文档; 任何一步失败都不产生副作用。"""
    working = copy.deepcopy(document)
    for number, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict) or "op" not in operation or "path" not in operation:
            raise PatchError(f"第 {number} 个操作缺少 op 或 path")
        op = operation["op"]
        tokens = parse_pointer(operation["path"])
        try:
            if op == "add":
                _add(working, tokens, copy.deepcopy(operation["value"]))
            elif op == "remove":
                _remove(working, tokens)
            elif op == "replace":
                _replace(working, tokens, copy.deepcopy(operation["value"]))
            elif op == "move":
                source = parse_pointer(operation["from"])
                if len(source) < len(tokens) and tokens[: len(source)] == source:
                    raise PatchError("不能把节点移动到它自己的子树里")
                value = _remove(working, source)
                _add(working, tokens, value)
            elif op == "copy":
                value = copy.deepcopy(resolve(working, operation["from"]))
                _add(working, tokens, value)
            elif op == "test":
                if not _json_equal(resolve(working, operation["path"]), operation["value"]):
                    raise PatchError("test 操作不相等: " + operation["path"])
            else:
                raise PatchError("未知操作: " + repr(op))
        except PatchError as exc:
            raise PatchError(f"第 {number} 步失败: {exc}") from None
        except KeyError as exc:
            raise PatchError(f"第 {number} 步缺少字段: {exc}") from None
    return working
