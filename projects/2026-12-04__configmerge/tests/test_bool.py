import pytest

from configmerge import coerce, parse_bool


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on", " on ", True])
def test_truthy_spellings(value) -> None:
    assert parse_bool(value) is True


@pytest.mark.parametrize("value", ["0", "false", "FALSE", "no", "off", "", False])
def test_falsy_spellings(value) -> None:
    assert parse_bool(value) is False


def test_empty_string_is_false_not_true() -> None:
    """这是最经典的那个坑: bool("") 是 False 但 bool("0") 是 True。"""
    assert parse_bool("") is False
    assert bool("0") is True          # 说明为什么不能用 bool(text)


def test_unknown_spelling_raises() -> None:
    with pytest.raises(ValueError):
        parse_bool("ture")            # 拼错就该报错, 而不是默默当假


def test_coerce_int_and_float() -> None:
    assert coerce("8080", int) == 8080
    assert coerce(" 1.5 ", float) == 1.5
    assert coerce("abc", str) == "abc"


def test_coerce_keeps_existing_type() -> None:
    assert coerce(8080, int) == 8080
    assert coerce(1.5, float) == 1.5


def test_coerce_bool_from_string() -> None:
    assert coerce("no", bool) is False
    assert coerce("yes", bool) is True
