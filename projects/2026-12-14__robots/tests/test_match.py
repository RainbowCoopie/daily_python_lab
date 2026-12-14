from robots import parse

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
    robots = parse("User-agent: *\nDisallow: /x\nAllow: /x\n")
    assert robots.allowed("/x") is True


def test_order_in_file_does_not_matter() -> None:
    forward = parse("User-agent: *\nDisallow: /a\nAllow: /a/b\n")
    backward = parse("User-agent: *\nAllow: /a/b\nDisallow: /a\n")
    assert forward.allowed("/a/b") == backward.allowed("/a/b") is True


def test_wildcard_in_middle() -> None:
    robots = parse("User-agent: *\nDisallow: /*.php\n")
    assert robots.allowed("/index.php") is False
    assert robots.allowed("/index.html") is True


def test_dollar_anchors_end() -> None:
    robots = parse("User-agent: *\nDisallow: /*.php$\n")
    assert robots.allowed("/a/b.php") is False
    assert robots.allowed("/a/b.php?x=1") is True


def test_root_only_pattern() -> None:
    robots = parse("User-agent: *\nDisallow: /$\n")
    assert robots.allowed("/") is False
    assert robots.allowed("/sub") is True


def test_no_matching_rule_allows() -> None:
    robots = parse("User-agent: *\nDisallow: /x\n")
    assert robots.allowed("/y/z") is True


def test_disallow_everything() -> None:
    robots = parse("User-agent: *\nDisallow: /\n")
    assert robots.allowed("/") is False
    assert robots.allowed("/anything") is False


def test_same_agent_multiple_groups_are_merged() -> None:
    text = "User-agent: bot\nDisallow: /a\n\nUser-agent: bot\nDisallow: /b\n"
    robots = parse(text)
    assert robots.allowed("/a", "bot") is False
    assert robots.allowed("/b", "bot") is False


def test_wildcard_agent_is_not_captured_by_named_groups() -> None:
    """默认 UA 是 "*", 去掉星号后成了空串; 若不先判空, 它会匹配到所有具名组。"""
    text = "User-agent: BadBot\nDisallow: /\n\nUser-agent: *\nDisallow: /admin\n"
    robots = parse(text)
    assert robots.allowed("/news") is True
    assert robots.allowed("/news", "*") is True
    assert robots.allowed("/news", "BadBot/1.0") is False


def test_crawl_delay_readable_with_named_group_present() -> None:
    text = "User-agent: BadBot\nDisallow: /\n\nUser-agent: *\nCrawl-delay: 3\n"
    assert parse(text).crawl_delay() == 3.0


def test_agent_field_with_trailing_star() -> None:
    robots = parse("User-agent: googlebot*\nDisallow: /x\n")
    assert robots.allowed("/x", "googlebot") is False
