import pytest

from configmerge import Layer, deep_merge, resolve

DEFAULTS = Layer("defaults", {"host": "localhost", "port": 5432, "debug": False})
FILE = Layer("file", {"host": "db.internal"})
ENV = Layer("env", {"port": "6543", "debug": "0"})


def test_precedence_later_layer_wins() -> None:
    result = resolve(DEFAULTS, FILE, ENV)
    assert result.values["host"] == "db.internal"
    assert result.values["port"] == 6543
    assert result.values["debug"] is False


def test_sources_tracked_per_key() -> None:
    result = resolve(DEFAULTS, FILE, ENV)
    assert result.source_of("host") == "file"
    assert result.source_of("port") == "env"
    assert result.source_of("debug") == "env"


def test_string_coerced_to_default_value_type() -> None:
    """环境变量都是字符串, 要靠默认值的类型把它转回来。"""
    result = resolve(Layer("d", {"port": 5432}), Layer("env", {"port": "6543"}))
    assert result.values["port"] == 6543
    assert isinstance(result.values["port"], int)


def test_unknown_key_passes_through() -> None:
    result = resolve(DEFAULTS, Layer("env", {"extra": "x"}))
    assert result.values["extra"] == "x"
    assert result.source_of("extra") == "env"


def test_empty_layers() -> None:
    assert resolve().values == {}
    assert resolve(DEFAULTS).values["host"] == "localhost"


def test_explicit_types_override_inference() -> None:
    result = resolve(Layer("env", {"timeout": "30"}), types={"timeout": float})
    assert result.values["timeout"] == 30.0
    assert isinstance(result.values["timeout"], float)


def test_deep_merge_keeps_sibling_keys() -> None:
    """只想改 db.host, 不能把 db.port 一起抹掉。"""
    result = resolve(
        Layer("defaults", {"db": {"host": "localhost", "port": 5432}}),
        Layer("env", {"db": {"host": "db.internal"}}),
    )
    assert result.values["db"] == {"host": "db.internal", "port": 5432}


def test_deep_merge_helper() -> None:
    assert deep_merge({"a": 1, "d": {"x": 1}}, {"d": {"y": 2}}) == {"a": 1, "d": {"x": 1, "y": 2}}


def test_source_is_the_highest_layer() -> None:
    result = resolve(Layer("low", {"k": "1"}), Layer("mid", {"k": "2"}), Layer("high", {"k": "3"}))
    assert result.values["k"] == "3"
    assert result.source_of("k") == "high"


def test_missing_key_has_no_source() -> None:
    assert resolve(DEFAULTS).source_of("nope") is None


def test_bad_value_raises_during_resolve() -> None:
    with pytest.raises(ValueError):
        resolve(Layer("d", {"debug": False}), Layer("env", {"debug": "maybe"}))
