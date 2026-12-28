from ignorefile import Matcher


def test_simple_ignore() -> None:
    matcher = Matcher(["*.log"])
    assert matcher.ignored("app.log") is True
    assert matcher.ignored("src/app.log") is True
    assert matcher.ignored("app.txt") is False


def test_directory_only_does_not_match_file() -> None:
    matcher = Matcher(["build/"])
    assert matcher.ignored("build", is_dir=True) is True
    assert matcher.ignored("build", is_dir=False) is False


def test_children_of_ignored_dir_are_ignored() -> None:
    matcher = Matcher(["build/"])
    assert matcher.ignored("build/a.o") is True
    assert matcher.ignored("src/build/x/y.txt") is True


def test_negation_keeps_file() -> None:
    matcher = Matcher(["*.log", "!keep.log"])
    assert matcher.ignored("a.log") is True
    assert matcher.ignored("keep.log") is False
    assert matcher.ignored("dir/keep.log") is False


def test_last_match_wins() -> None:
    matcher = Matcher(["!*.log", "*.log"])
    assert matcher.ignored("a.log") is True


def test_cannot_reinclude_inside_excluded_directory() -> None:
    """git 的语义: 父目录被排除, 里面的文件重新包含不回来。"""
    matcher = Matcher(["build/", "!build/keep.txt"])
    assert matcher.ignored("build/keep.txt") is True


def test_dotfiles_are_not_mangled() -> None:
    """归一化不能用 lstrip("./"), 那会把 .env 剥成 env。"""
    matcher = Matcher([".env", "*.log"])
    assert matcher.ignored(".env") is True
    assert matcher.ignored(".hidden") is False
    assert matcher.ignored("sub/.env") is True


def test_anchored_leading_slash() -> None:
    matcher = Matcher(["/build"])
    assert matcher.ignored("build", is_dir=True) is True
    assert matcher.ignored("src/build", is_dir=True) is False


def test_pattern_with_slash_is_anchored() -> None:
    matcher = Matcher(["doc/*.txt"])
    assert matcher.ignored("doc/a.txt") is True
    assert matcher.ignored("x/doc/a.txt") is False


def test_leading_dot_slash_normalised() -> None:
    matcher = Matcher(["*.log"])
    assert matcher.ignored("./a.log") is True


def test_backslashes_in_path_normalised() -> None:
    matcher = Matcher(["*.log"])
    assert matcher.ignored("dir\\sub\\a.log") is True


def test_empty_rules_ignore_nothing() -> None:
    matcher = Matcher([])
    assert matcher.ignored("anything") is False


def test_raw_match_ignores_ancestors() -> None:
    matcher = Matcher(["build/"])
    assert matcher.raw_match("build/a.o") is False
    assert matcher.ignored("build/a.o") is True
