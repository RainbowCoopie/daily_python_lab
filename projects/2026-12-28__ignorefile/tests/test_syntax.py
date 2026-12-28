from ignorefile import compile_pattern, parse_rules


def test_comment_and_blank_lines_ignored() -> None:
    rules = parse_rules("# 注释\n\n*.log\n")
    assert len(rules) == 1 and rules[0].pattern == "*.log"


def test_negation_flag() -> None:
    rules = parse_rules("!keep.log")
    assert rules[0].negated is True


def test_directory_only_flag() -> None:
    rules = parse_rules("build/")
    assert rules[0].directory_only is True
    assert rules[0].pattern == "build"


def test_trailing_spaces_trimmed() -> None:
    rules = parse_rules("*.log   \n")
    assert rules[0].pattern == "*.log"


def test_escaped_hash_is_literal() -> None:
    rules = parse_rules("\\#notes.txt")
    assert rules[0].pattern == "#notes.txt"
    assert rules[0].matches("#notes.txt") is True


def test_escaped_bang_is_literal() -> None:
    rules = parse_rules("\\!important")
    assert rules[0].negated is False
    assert rules[0].pattern == "!important"


def test_star_does_not_cross_slash() -> None:
    regex = compile_pattern("doc/*.txt")
    assert regex.match("doc/a.txt")
    assert not regex.match("doc/sub/a.txt")


def test_basename_pattern_matches_any_depth() -> None:
    regex = compile_pattern("*.log")
    assert regex.match("a.log")
    assert regex.match("x/y/a.log")


def test_single_char_wildcard() -> None:
    regex = compile_pattern("a?.txt")
    assert regex.match("ab.txt")
    assert not regex.match("abc.txt")
    assert not regex.match("a/.txt")


def test_character_class() -> None:
    regex = compile_pattern("[ab].txt")
    assert regex.match("a.txt")
    assert not regex.match("c.txt")


def test_double_star_prefix() -> None:
    regex = compile_pattern("**/foo")
    assert regex.match("foo")
    assert regex.match("a/foo")
    assert regex.match("a/b/foo")


def test_double_star_middle_matches_zero_dirs() -> None:
    regex = compile_pattern("a/**/b")
    assert regex.match("a/b")
    assert regex.match("a/x/b")
    assert regex.match("a/x/y/b")


def test_double_star_suffix() -> None:
    regex = compile_pattern("abc/**")
    assert regex.match("abc/x")
    assert regex.match("abc/x/y")
    assert not regex.match("abc")
