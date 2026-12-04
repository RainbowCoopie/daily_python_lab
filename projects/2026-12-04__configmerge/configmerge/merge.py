# 分层合并: 后面的层覆盖前面的层。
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
