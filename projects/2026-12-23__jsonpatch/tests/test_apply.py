import pytest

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
