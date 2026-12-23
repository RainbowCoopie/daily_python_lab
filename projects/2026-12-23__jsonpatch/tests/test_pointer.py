import pytest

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
