'''JSON Patch (RFC 6902) 与 JSON Pointer (RFC 6901): 应用补丁, 失败整份回滚。

灵感来源:
- RFC 6901: 引用记号里的 `~` 写作 `~0`, `/` 写作 `~1`, 而且**解码顺序不能反** ——
  必须先把 `~1` 换成 `/`, 再把 `~0` 换成 `~`。反过来做, `~01` 会先变成 `~1` 再被解成 `/`,
  而它本来的意思是字面量 `~1`
  (https://www.rfc-editor.org/info/rfc6901/)
- RFC 6902 的错误处理: 只要有一个操作违反规范, 整份补丁就应当终止;
  "整个 patch 要么全做, 要么全不做" —— HTTP PATCH 本身是原子的
  (https://www.rfc-editor.org/info/rfc6902/)
- add 到数组的细节: 指定的索引不得大于数组长度; 用 `-` 表示追加到末尾
  (https://learn.microsoft.com/zh-cn/dotnet/api/microsoft.aspnetcore.jsonpatch.adapters.objectadapter.add)

为什么值得单独做一层: 补丁常被用来做"增量更新"或"审计记录", 而最常见的实现错误有两个:
一是**失败时留下一半改动** —— 前面几步已经改完, 第 5 步的 test 失败, 文档就成了中间状态;
二是**相等判断用 Python 的 `==`** —— 于是 `True == 1` 让 test 操作放过了不该放过的补丁。
'''

SLUG = "jsonpatch"
TITLE = "JSON Patch (RFC 6902)"
TAGS = ["JSON Patch", "JSON Pointer", "RFC 6902", "原子性"]
PKG = "jsonpatch"
SUMMARY = "应用 add/remove/replace/move/copy/test 六种操作, 失败整份回滚, 相等判断按 JSON 语义。"
STACK_NOTES = [
    "指针解码先 ~1 再 ~0 —— 顺序反了会把字面量 ~1 误当成斜杠",
    "整个 patch 在深拷贝上执行, 任何一步失败原文档纹丝不动",
    "test 操作按 JSON 语义判等: 1 == 1.0, 但 True != 1 (Python 的 == 会误判)",
]
NOTES = """
**六个操作**: add / remove / replace / move / copy / test。

**几个容易写错的点**:
- **指针解码顺序**: 先 `~1` -> `/`, 再 `~0` -> `~`。反过来, 键名 `~01` 会被解成 `/`。
- **test 的相等**: RFC 说"数字按数值相等", 而 JSON 里布尔不是数字。
  直接 `==` 的话 `True == 1` 为真, 会让本该失败的 test 通过 —— 必须单独处理布尔。
- **数组的 `-`**: 只在 add 的最后一个 token 有意义, 表示追加; 出现在别处应报错。
- **原子性**: 任何一步失败, 整份补丁不生效。实现上先 deepcopy 再逐步应用, 出错抛异常、
  调用方拿到的还是原对象。
- **move 的限制**: `from` 不能是 `path` 的严格前缀(不能把节点移进它自己的子树)。
"""

FILES = {
    "jsonpatch/__init__.py": '''from .patch import PatchError, apply_patch, parse_pointer, resolve

__all__ = ["PatchError", "parse_pointer", "resolve", "apply_patch"]
''',
    "jsonpatch/patch.py": '''# JSON Patch: 六个操作 + 原子性。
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
''',
    "tests/test_pointer.py": '''import pytest

from jsonpatch import PatchError, parse_pointer, resolve


def test_empty_pointer_is_root() -> None:
    assert parse_pointer("") == []
    assert resolve({"a": 1}, "") == {"a": 1}


def test_simple_pointer() -> None:
    assert parse_pointer("/a/b") == ["a", "b"]


def test_escape_slash() -> None:
    assert parse_pointer("/a~1b") == ["a/b"]


def test_escape_tilde() -> None:
    assert parse_pointer("/m~0n") == ["m~n"]


def test_escape_order_matters() -> None:
    """~01 应当解成字面量 ~1, 而不是 / —— 所以必须先解 ~1 再解 ~0。"""
    assert parse_pointer("/~01") == ["~1"]


def test_pointer_must_start_with_slash() -> None:
    with pytest.raises(PatchError):
        parse_pointer("a/b")


def test_resolve_nested() -> None:
    doc = {"a": {"b": [10, 20, 30]}}
    assert resolve(doc, "/a/b/1") == 20


def test_resolve_missing_key() -> None:
    with pytest.raises(PatchError):
        resolve({"a": 1}, "/b")


def test_resolve_array_index_out_of_range() -> None:
    with pytest.raises(PatchError):
        resolve({"a": [1]}, "/a/5")


def test_resolve_rejects_leading_zero_index() -> None:
    with pytest.raises(PatchError):
        resolve({"a": [1, 2]}, "/a/01")


def test_resolve_dash_is_not_an_index() -> None:
    with pytest.raises(PatchError):
        resolve({"a": [1]}, "/a/-")


def test_resolve_into_scalar_fails() -> None:
    with pytest.raises(PatchError):
        resolve({"a": 1}, "/a/b")
''',
    "tests/test_apply.py": '''import pytest

from jsonpatch import PatchError, apply_patch


def test_add_object_key() -> None:
    assert apply_patch({"a": 1}, [{"op": "add", "path": "/b", "value": 2}]) == {"a": 1, "b": 2}


def test_remove_object_key() -> None:
    assert apply_patch({"a": 1, "b": 2}, [{"op": "remove", "path": "/a"}]) == {"b": 2}


def test_replace_value() -> None:
    assert apply_patch({"a": 1}, [{"op": "replace", "path": "/a", "value": 9}]) == {"a": 9}


def test_add_to_array_inserts() -> None:
    assert apply_patch({"a": [1, 2]}, [{"op": "add", "path": "/a/1", "value": 9}]) == {"a": [1, 9, 2]}


def test_add_dash_appends() -> None:
    assert apply_patch({"a": [1]}, [{"op": "add", "path": "/a/-", "value": 2}]) == {"a": [1, 2]}


def test_add_index_beyond_length_fails() -> None:
    with pytest.raises(PatchError):
        apply_patch({"a": [1]}, [{"op": "add", "path": "/a/5", "value": 0}])


def test_remove_array_element() -> None:
    assert apply_patch({"a": [1, 2, 3]}, [{"op": "remove", "path": "/a/1"}]) == {"a": [1, 3]}


def test_remove_missing_fails() -> None:
    with pytest.raises(PatchError):
        apply_patch({"a": 1}, [{"op": "remove", "path": "/b"}])


def test_replace_missing_key_fails() -> None:
    """replace 要求目标已存在, 不会退化成 add。"""
    with pytest.raises(PatchError):
        apply_patch({"a": 1}, [{"op": "replace", "path": "/b", "value": 2}])


def test_move_value() -> None:
    doc = {"a": {"x": 1}, "b": {}}
    assert apply_patch(doc, [{"op": "move", "from": "/a/x", "path": "/b/y"}]) == {"a": {}, "b": {"y": 1}}


def test_move_into_own_subtree_fails() -> None:
    doc = {"a": {"b": 1}}
    with pytest.raises(PatchError):
        apply_patch(doc, [{"op": "move", "from": "/a", "path": "/a/b/c"}])


def test_copy_is_deep() -> None:
    doc = {"a": {"x": [1]}}
    result = apply_patch(doc, [{"op": "copy", "from": "/a", "path": "/b"}])
    result["b"]["x"].append(2)
    assert result["a"]["x"] == [1]


def test_test_operation_passes() -> None:
    doc = {"a": 1}
    assert apply_patch(doc, [{"op": "test", "path": "/a", "value": 1}]) == {"a": 1}


def test_test_operation_fails() -> None:
    with pytest.raises(PatchError):
        apply_patch({"a": 1}, [{"op": "test", "path": "/a", "value": 2}])


def test_test_numbers_numerically_equal() -> None:
    assert apply_patch({"a": 1}, [{"op": "test", "path": "/a", "value": 1.0}]) == {"a": 1}


def test_test_bool_is_not_number() -> None:
    """Python 里 True == 1, 但 JSON 里布尔不是数字 —— 这条最容易被 == 放过。"""
    with pytest.raises(PatchError):
        apply_patch({"a": True}, [{"op": "test", "path": "/a", "value": 1}])


def test_patch_is_atomic_on_failure() -> None:
    """前面的步骤成功、后面 test 失败: 原文档必须纹丝不动。"""
    doc = {"a": 1, "b": {"c": 2}}
    operations = [
        {"op": "replace", "path": "/a", "value": 99},
        {"op": "add", "path": "/b/d", "value": 3},
        {"op": "test", "path": "/a", "value": 1},      # 必然失败
    ]
    with pytest.raises(PatchError):
        apply_patch(doc, operations)
    assert doc == {"a": 1, "b": {"c": 2}}


def test_input_is_not_mutated_on_success() -> None:
    doc = {"a": 1}
    result = apply_patch(doc, [{"op": "replace", "path": "/a", "value": 2}])
    assert doc == {"a": 1}
    assert result == {"a": 2}


def test_unknown_operation_rejected() -> None:
    with pytest.raises(PatchError):
        apply_patch({"a": 1}, [{"op": "explode", "path": "/a"}])


def test_missing_field_rejected() -> None:
    with pytest.raises(PatchError):
        apply_patch({"a": 1}, [{"op": "add", "path": "/b"}])      # 缺 value


def test_error_message_mentions_step_number() -> None:
    with pytest.raises(PatchError, match="第 2 步"):
        apply_patch({"a": 1}, [{"op": "test", "path": "/a", "value": 1}, {"op": "remove", "path": "/zzz"}])


def test_multi_step_patch() -> None:
    doc = {"users": [{"name": "a"}]}
    ops = [
        {"op": "add", "path": "/users/-", "value": {"name": "b"}},
        {"op": "test", "path": "/users/1/name", "value": "b"},
        {"op": "replace", "path": "/users/0/name", "value": "A"},
    ]
    assert apply_patch(doc, ops) == {"users": [{"name": "A"}, {"name": "b"}]}
''',
}

CHALLENGE = {
    "target": "jsonpatch/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 jsonpatch/challenge.py 中实现 summary(operations) -> str: "
        "用 jsonpatch.patch.parse_pointer 统计各操作类型, 返回 'add:1 remove:2'; 空列表返回 '(空)'。"
        "不得修改其他模块。"
    ),
    "tests_content": '''from jsonpatch.challenge import summary


def test_summary() -> None:
    ops = [{"op": "add", "path": "/a"}, {"op": "remove", "path": "/b"}, {"op": "remove", "path": "/c"}]
    assert summary(ops) == "add:1 remove:2"


def test_summary_empty() -> None:
    assert summary([]) == "(空)"
''',
}
