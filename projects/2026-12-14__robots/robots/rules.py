# robots.txt 解析: 分组 -> 合并 -> 最长匹配。
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rule:
    allow: bool
    pattern: str

    @property
    def weight(self) -> int:
        """字面长度(去掉通配符)用来排优先级。"""
        return len(self.pattern.replace("*", "").rstrip("$"))

    def matches(self, path: str) -> bool:
        regex, _ = _to_regex(self.pattern)
        return re.match(regex, path) is not None


def _to_regex(pattern: str) -> tuple[str, bool]:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    parts = [re.escape(piece) for piece in body.split("*")]
    regex = ".*".join(parts)
    return (regex + r"\Z" if anchored else regex), anchored


@dataclass
class Robots:
    groups: dict[str, list[Rule]] = field(default_factory=dict)
    crawl_delays: dict[str, float] = field(default_factory=dict)
    sitemaps: list[str] = field(default_factory=list)

    def _matching_agents(self, user_agent: str) -> list[str]:
        target = str(user_agent).lower()
        matched = [
            agent
            for agent in self.groups
            if agent != "*" and (target.startswith(agent) or agent.startswith(target.rstrip("*")))
        ]
        if matched:
            return matched
        return ["*"] if "*" in self.groups else []

    def rules_for(self, user_agent: str = "*") -> list[Rule]:
        collected: list[Rule] = []
        for agent in self._matching_agents(user_agent):
            collected.extend(self.groups.get(agent, []))
        return collected

    def allowed(self, path: str, user_agent: str = "*") -> bool:
        target = str(path) or "/"
        best: Rule | None = None
        for rule in self.rules_for(user_agent):
            if not rule.matches(target):
                continue
            if best is None or rule.weight > best.weight:
                best = rule
            elif rule.weight == best.weight and rule.allow and not best.allow:
                best = rule
        return True if best is None else best.allow

    def crawl_delay(self, user_agent: str = "*") -> float | None:
        for agent in self._matching_agents(user_agent):
            if agent in self.crawl_delays:
                return self.crawl_delays[agent]
        return None


def parse(text: str) -> Robots:
    """解析 robots.txt 文本。空行终止当前组, 与主流实现一致。"""
    robots = Robots()
    current_agents: list[str] = []
    pending: list[Rule] = []
    in_group = False

    def flush() -> None:
        if not current_agents:
            return
        for agent in current_agents:
            robots.groups.setdefault(agent, []).extend(pending)
        current_agents.clear()
        pending.clear()

    for raw in str(text).splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            flush()
            in_group = False
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()

        if key == "user-agent":
            if in_group and pending:
                flush()
            in_group = True
            current_agents.append(value.lower())
            continue
        if key in ("allow", "disallow"):
            if not in_group:
                continue
            if value == "":
                continue                 # 空的 Disallow 表示"不限制", 不产生规则
            pending.append(Rule(allow=(key == "allow"), pattern=value))
            continue
        if key == "crawl-delay" and in_group:
            try:
                delay = float(value)
            except ValueError:
                continue
            for agent in current_agents:
                robots.crawl_delays[agent] = delay
            continue
        if key == "sitemap":
            if value:
                robots.sitemaps.append(value)

    flush()
    return robots
