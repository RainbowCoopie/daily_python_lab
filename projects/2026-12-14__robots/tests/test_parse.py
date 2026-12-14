from robots import parse


def test_empty_file_allows_everything() -> None:
    robots = parse("")
    assert robots.allowed("/anything") is True


def test_basic_disallow() -> None:
    robots = parse("User-agent: *\nDisallow: /private\n")
    assert robots.allowed("/private/x") is False
    assert robots.allowed("/public") is True


def test_empty_disallow_means_allow_all() -> None:
    robots = parse("User-agent: *\nDisallow:\n")
    assert robots.allowed("/anything") is True


def test_comments_are_ignored() -> None:
    robots = parse("User-agent: *  # 所有爬虫\nDisallow: /x  # 别来\n")
    assert robots.allowed("/x") is False


def test_multiple_agents_share_group() -> None:
    robots = parse("User-agent: a\nUser-agent: b\nDisallow: /x\n")
    assert robots.allowed("/x", "a") is False
    assert robots.allowed("/x", "b") is False
    assert robots.allowed("/x", "c") is True


def test_named_group_is_not_merged_with_wildcard() -> None:
    text = "User-agent: googlebot\nDisallow: /a\n\nUser-agent: *\nDisallow: /b\n"
    robots = parse(text)
    assert robots.allowed("/a", "googlebot") is False
    assert robots.allowed("/b", "googlebot") is True
    assert robots.allowed("/b", "other") is False


def test_agent_prefix_matching() -> None:
    robots = parse("User-agent: googlebot\nDisallow: /x\n")
    assert robots.allowed("/x", "Googlebot/2.1") is False
    assert robots.allowed("/x", "googlebot*") is False


def test_crawl_delay_and_sitemap() -> None:
    text = "User-agent: *\nCrawl-delay: 2.5\nSitemap: https://t.com/s.xml\n"
    robots = parse(text)
    assert robots.crawl_delay() == 2.5
    assert robots.sitemaps == ["https://t.com/s.xml"]


def test_crawl_delay_absent() -> None:
    assert parse("User-agent: *\nDisallow: /x\n").crawl_delay() is None
