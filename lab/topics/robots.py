'''robots.txt 解析与判定: 按 RFC 9309 的语义实现(最长匹配、同长 Allow 优先、组合并)。

灵感来源:
- Google 对 ROBOTS 的解释有几条容易写错的规则: **最长匹配优先**; 同长度时 **Allow 胜过 Disallow**;
  同一个 UA 的多个组会合并, 但具名组与 `*` 组**不合并**; UA 匹配是**前缀**匹配,
  所以 `googlebot/1.2` 与 `googlebot*` 都等价于 `googlebot`; 组的先后顺序无关
  (https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec)
- RFC 9309 的正式身份: robots.txt 在 2022 年成为标准, 但在此之前它已经跑了 28 年;
  `crawl-delay` 与 `clean-param` **不在 RFC 里**, `sitemap` 也不在, 但主流引擎都支持
  (https://developers.google.com/search/blog/2025/03/robots-future)
- 通配符只有两个: `*` 表示零个或多个字符, `$` 表示 URL 结尾; `/*` 与 `/` 等价(尾部通配符被忽略)
  (https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec)

为什么值得单独做一层: robots 写错的两个方向都很糟 —— 要么该抓的没抓(数据缺一半),
要么不该抓的抓了(直接吃律师函)。而"最长匹配 + 同长允许优先"这套规则不看文档几乎猜不到,
凭直觉写出来的解析器在多层目录的场景下基本都是错的。
'''

SLUG = "robots"
TITLE = "robots.txt 解析与判定"
TAGS = ["robots.txt", "RFC 9309", "最长匹配", "爬虫合规"]
PKG = "robots"
SUMMARY = "解析 robots.txt: UA 前缀匹配与组合并、路径最长匹配、同长 Allow 优先、* 与 $ 通配。"
STACK_NOTES = [
    "路径规则按字面长度取最长匹配, 同长度时 Allow 胜过 Disallow",
    "同一 UA 的多个组会合并, 但具名组不会与 * 组合并",
    "crawl-delay 与 sitemap 明确标注为「不在 RFC 里但广泛支持」",
]
NOTES = """
四条必须按规范实现的规则, 少一条行为就不对:

1. **最长匹配**。`Disallow: /a` 加 `Allow: /a/b`, 那么 `/a/b/c` 允许、`/a/c` 禁止。
   如果只按"文件里出现的第一条"判断, 结果取决于书写顺序 —— 而规范说顺序无关。
2. **同长度 Allow 优先**。`Allow: /x` 与 `Disallow: /x` 同时存在时, 允许。
3. **组合并**。同一个 UA 出现多个组时, 规则合并; 但具名组与 `*` 组是两回事 ——
   只要有具名组匹配上, `*` 组就完全不参与。
4. **UA 前缀匹配**。`User-agent: Googlebot` 匹配 `Googlebot/2.1`; 反过来写 `googlebot*` 也等价。

还有一个实用提醒: `crawl-delay` 和 `sitemap` 都不在 RFC 9309 里。前者只被部分引擎支持
(Google 明确不支持), 后者被主流引擎支持。把它们当成"约定"而不是"标准"来用。
"""

FILES = {
    "robots/__init__.py": '''from .rules import Robots, Rule, parse

__all__ = ["Rule", "Robots", "parse"]
''',
    "robots/rules.py": '''# robots.txt 解析: 分组 -> 合并 -> 最长匹配。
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
    return (regex + r"\\Z" if anchored else regex), anchored


@dataclass
class Robots:
    groups: dict[str, list[Rule]] = field(default_factory=dict)
    crawl_delays: dict[str, float] = field(default_factory=dict)
    sitemaps: list[str] = field(default_factory=list)

    def _matching_agents(self, user_agent: str) -> list[str]:
        target = str(user_agent).lower().rstrip("*").strip()
        # 注意: 默认 UA 是 "*", 去掉星号后是空串, 而任何字符串都以空串开头 ——
        # 必须先判空, 否则 "*" 会匹配到所有具名组, 结果整站被别人的 Disallow 带走
        if not target or target == "*":
            return ["*"] if "*" in self.groups else []
        matched = [
            agent for agent in self.groups if agent != "*" and (target.startswith(agent) or agent.startswith(target))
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
            agent = value.lower()
            if agent not in ("*", ""):
                agent = agent.rstrip("*")     # googlebot* 与 googlebot 等价
            current_agents.append(agent)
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
''',
    "tests/test_parse.py": '''from robots import parse


def test_empty_file_allows_everything() -> None:
    robots = parse("")
    assert robots.allowed("/anything") is True


def test_basic_disallow() -> None:
    robots = parse("User-agent: *\\nDisallow: /private\\n")
    assert robots.allowed("/private/x") is False
    assert robots.allowed("/public") is True


def test_empty_disallow_means_allow_all() -> None:
    robots = parse("User-agent: *\\nDisallow:\\n")
    assert robots.allowed("/anything") is True


def test_comments_are_ignored() -> None:
    robots = parse("User-agent: *  # 所有爬虫\\nDisallow: /x  # 别来\\n")
    assert robots.allowed("/x") is False


def test_multiple_agents_share_group() -> None:
    robots = parse("User-agent: a\\nUser-agent: b\\nDisallow: /x\\n")
    assert robots.allowed("/x", "a") is False
    assert robots.allowed("/x", "b") is False
    assert robots.allowed("/x", "c") is True


def test_named_group_is_not_merged_with_wildcard() -> None:
    text = "User-agent: googlebot\\nDisallow: /a\\n\\nUser-agent: *\\nDisallow: /b\\n"
    robots = parse(text)
    assert robots.allowed("/a", "googlebot") is False
    assert robots.allowed("/b", "googlebot") is True
    assert robots.allowed("/b", "other") is False


def test_agent_prefix_matching() -> None:
    robots = parse("User-agent: googlebot\\nDisallow: /x\\n")
    assert robots.allowed("/x", "Googlebot/2.1") is False
    assert robots.allowed("/x", "googlebot*") is False


def test_crawl_delay_and_sitemap() -> None:
    text = "User-agent: *\\nCrawl-delay: 2.5\\nSitemap: https://t.com/s.xml\\n"
    robots = parse(text)
    assert robots.crawl_delay() == 2.5
    assert robots.sitemaps == ["https://t.com/s.xml"]


def test_crawl_delay_absent() -> None:
    assert parse("User-agent: *\\nDisallow: /x\\n").crawl_delay() is None
''',
    "tests/test_match.py": '''from robots import parse

MULTI = """
User-agent: *
Disallow: /a
Allow: /a/b
"""


def test_longest_match_wins() -> None:
    """最长匹配优先: /a/b 比 /a 更具体, 所以允许。"""
    robots = parse(MULTI)
    assert robots.allowed("/a/b/c") is True
    assert robots.allowed("/a/c") is False


def test_allow_wins_on_equal_length() -> None:
    robots = parse("User-agent: *\\nDisallow: /x\\nAllow: /x\\n")
    assert robots.allowed("/x") is True


def test_order_in_file_does_not_matter() -> None:
    forward = parse("User-agent: *\\nDisallow: /a\\nAllow: /a/b\\n")
    backward = parse("User-agent: *\\nAllow: /a/b\\nDisallow: /a\\n")
    assert forward.allowed("/a/b") == backward.allowed("/a/b") is True


def test_wildcard_in_middle() -> None:
    robots = parse("User-agent: *\\nDisallow: /*.php\\n")
    assert robots.allowed("/index.php") is False
    assert robots.allowed("/index.html") is True


def test_dollar_anchors_end() -> None:
    robots = parse("User-agent: *\\nDisallow: /*.php$\\n")
    assert robots.allowed("/a/b.php") is False
    assert robots.allowed("/a/b.php?x=1") is True


def test_root_only_pattern() -> None:
    robots = parse("User-agent: *\\nDisallow: /$\\n")
    assert robots.allowed("/") is False
    assert robots.allowed("/sub") is True


def test_no_matching_rule_allows() -> None:
    robots = parse("User-agent: *\\nDisallow: /x\\n")
    assert robots.allowed("/y/z") is True


def test_disallow_everything() -> None:
    robots = parse("User-agent: *\\nDisallow: /\\n")
    assert robots.allowed("/") is False
    assert robots.allowed("/anything") is False


def test_same_agent_multiple_groups_are_merged() -> None:
    text = "User-agent: bot\\nDisallow: /a\\n\\nUser-agent: bot\\nDisallow: /b\\n"
    robots = parse(text)
    assert robots.allowed("/a", "bot") is False
    assert robots.allowed("/b", "bot") is False


def test_wildcard_agent_is_not_captured_by_named_groups() -> None:
    """默认 UA 是 "*", 去掉星号后成了空串; 若不先判空, 它会匹配到所有具名组。"""
    text = "User-agent: BadBot\\nDisallow: /\\n\\nUser-agent: *\\nDisallow: /admin\\n"
    robots = parse(text)
    assert robots.allowed("/news") is True
    assert robots.allowed("/news", "*") is True
    assert robots.allowed("/news", "BadBot/1.0") is False


def test_crawl_delay_readable_with_named_group_present() -> None:
    text = "User-agent: BadBot\\nDisallow: /\\n\\nUser-agent: *\\nCrawl-delay: 3\\n"
    assert parse(text).crawl_delay() == 3.0


def test_agent_field_with_trailing_star() -> None:
    robots = parse("User-agent: googlebot*\\nDisallow: /x\\n")
    assert robots.allowed("/x", "googlebot") is False
''',
}

CHALLENGE = {
    "target": "robots/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 robots/challenge.py 中实现 audit(text, paths) -> list[str]: "
        "用 robots.rules.parse, 对每个路径返回 '路径 -> 允许/禁止'; 不得修改其他模块。"
    ),
    "tests_content": '''from robots.challenge import audit


def test_audit() -> None:
    text = "User-agent: *\\nDisallow: /a\\n"
    assert audit(text, ["/a", "/b"]) == ["/a -> 禁止", "/b -> 允许"]
''',
}
