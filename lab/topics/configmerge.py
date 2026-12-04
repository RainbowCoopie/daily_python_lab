'''分层配置合并: 默认值 -> 配置文件 -> 环境变量, 合并、转型、并记录每个值的来源。

灵感来源:
- confstack 的六层优先级: 代码默认 < 配置文件 < 小写点号环境变量 < 大写下划线环境变量
  < 程序覆盖 < 命令行参数
  (https://pypi.org/project/confstack/)
- pydantic-settings 的 source 顺序: 初始化参数 > 环境变量 > .env > secrets > 默认值
  (https://github.com/pydantic/pydantic-settings/commit/7a6e96e)
- env_utils 的存在理由把话挑明了: 环境变量永远是字符串, 而 Python 里 **任何非空字符串
  转 bool 都是 True** —— 于是 `DEBUG="0"`、`DEBUG="false"` 全都被当成真值
  (https://libraries.io/pypi/env_utils)
- 同一类问题在 PowerShell 里也成立: `"False"` 非空即真
  (https://www.volcengine.com/article/3980114)

为什么值得单独做一层: 配置出错的排查成本极高, 因为"最后一个覆盖它的来源"往往看不见 ——
你改了配置文件没生效, 是因为环境变量里还留着一个旧值。所以本模块除了合并, 还**记录每个键
最终来自哪一层**, 让"这个值到底从哪来的"变成一次查询, 而不是一场考古。
'''

SLUG = "configmerge"
TITLE = "分层配置合并与来源追踪"
TAGS = ["配置分层", "环境变量", "类型转换", "来源追踪"]
PKG = "configmerge"
SUMMARY = "多层配置按优先级合并, 字符串自动转成默认值声明的类型, 并记下每个键最终来自哪一层。"
STACK_NOTES = [
    "布尔解析走显式白名单: 1/true/yes/on 为真, 0/false/no/off/空串为假, 其余报错",
    "转型依据最低层的值类型推断, 也可以用 types 显式覆盖",
    "每个键都记来源层名 —— 「改了不生效」时能立刻看出是谁覆盖的",
]
NOTES = """
两件事容易做错, 这里都显式处理:

**一、布尔解析不能靠 `bool(text)`**。Python 里 `bool("0")` 是 True、`bool("false")` 也是 True,
因为只有空串是假。所以 `DEBUG="0"` 这种写法会让调试模式一直开着。
正确的做法是白名单: 只有 `1/true/yes/on` 算真, `0/false/no/off/空串` 算假, 其他一律报错 ——
报错比猜安全, 拼错的 `ture` 应该立刻被发现, 而不是被默默当成假值。

**二、嵌套配置要深合并, 而不是整块覆盖**。配置文件里有 `{"db": {"host": "a", "port": 5432}}`,
环境变量只想改 `db.host`; 如果按整块覆盖, `port` 会被一起抹掉。

**三、来源追踪**。`Resolution.sources` 记录每个键的最终来源。排查"我改了配置为什么没生效"时,
看一眼 sources 就知道是不是被更高的层覆盖了 —— 这是本模块最实用的部分。
"""

FILES = {
    "configmerge/__init__.py": '''from .merge import Layer, Resolution, coerce, deep_merge, parse_bool, resolve

__all__ = ["Layer", "Resolution", "parse_bool", "coerce", "deep_merge", "resolve"]
''',
    "configmerge/merge.py": '''# 分层合并: 后面的层覆盖前面的层。
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

TRUE_WORDS = frozenset({"1", "true", "yes", "on"})
FALSE_WORDS = frozenset({"0", "false", "no", "off", ""})


@dataclass(frozen=True)
class Layer:
    name: str
    values: dict[str, Any] = field(default_factory=dict)


@dataclass
class Resolution:
    values: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)

    def source_of(self, key: str) -> str | None:
        return self.sources.get(key)


def parse_bool(value: Any) -> bool:
    """显式白名单; 认不出就报错, 不猜。"""
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in TRUE_WORDS:
        return True
    if text in FALSE_WORDS:
        return False
    raise ValueError("无法解析的布尔值 " + repr(value) + ", 支持 1/true/yes/on 与 0/false/no/off")


def coerce(value: Any, target: type) -> Any:
    """按目标类型转型。已经是目标类型就原样返回。"""
    if target is bool:
        return parse_bool(value)
    if isinstance(value, target) and not isinstance(value, bool):
        return value
    if target is int:
        return int(str(value).strip())
    if target is float:
        return float(str(value).strip())
    if target is str:
        return str(value)
    return value


def deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """嵌套字典逐层合并, 其余类型直接覆盖。"""
    merged = dict(base)
    for key, value in overlay.items():
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            merged[key] = deep_merge(current, value)
        else:
            merged[key] = value
    return merged


def _infer_types(layers: Iterable[Layer]) -> dict[str, type]:
    """用最先出现的非字符串值推断类型 —— 通常是默认值那一层。"""
    inferred: dict[str, type] = {}
    for layer in layers:
        for key, value in layer.values.items():
            if key not in inferred and isinstance(value, (bool, int, float, str)):
                if not isinstance(value, str) or isinstance(value, bool):
                    inferred[key] = bool if isinstance(value, bool) else type(value)
    return inferred


def resolve(
    *layers: Layer,
    types: dict[str, type] | None = None,
) -> Resolution:
    """按「先低后高」的顺序合并; 后面出现的层覆盖前面的。"""
    merged: dict[str, Any] = {}
    sources: dict[str, str] = {}
    for layer in layers:
        for key, value in layer.values.items():
            if isinstance(merged.get(key), dict) and isinstance(value, dict):
                merged[key] = deep_merge(merged[key], value)
            else:
                merged[key] = value
            sources[key] = layer.name

    targets = _infer_types(layers)
    if types:
        targets.update(types)

    for key, target in targets.items():
        if key in merged:
            merged[key] = coerce(merged[key], target)
    return Resolution(values=merged, sources=sources)
''',
    "tests/test_bool.py": '''import pytest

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
''',
    "tests/test_merge.py": '''import pytest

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
''',
}

CHALLENGE = {
    "target": "configmerge/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 configmerge/challenge.py 中实现 explain(resolution, key) -> str: "
        "返回 'host = db.internal (来自 file)' 这种说明; 键不存在时返回 '未设置'。"
        "复用 configmerge.merge.Resolution, 不得修改其他模块。"
    ),
    "tests_content": '''from configmerge import Layer, resolve
from configmerge.challenge import explain


def test_explain_existing() -> None:
    result = resolve(Layer("defaults", {"host": "localhost"}), Layer("file", {"host": "db"}))
    assert explain(result, "host") == "host = db (来自 file)"


def test_explain_missing() -> None:
    assert explain(resolve(), "nope") == "未设置"
''',
}
