from fuzzy import closest

WORDS = ["apple", "apply", "apples", "banana", "apricot", "maple"]


def test_closest_finds_typo() -> None:
    got = closest("aplpe", WORDS)
    assert got[0] == "apple"


def test_closest_respects_limit() -> None:
    assert len(closest("appl", WORDS, limit=2)) == 2


def test_closest_filters_by_cutoff() -> None:
    assert closest("zzzzzz", WORDS) == []


def test_closest_empty_candidates() -> None:
    assert closest("abc", []) == []


def test_closest_limit_zero() -> None:
    assert closest("abc", WORDS, limit=0) == []


def test_closest_is_sorted_by_score() -> None:
    got = closest("apple", WORDS, cutoff=0.0, limit=6)
    assert got[0] == "apple"


def test_ties_keep_candidate_order() -> None:
    """ac 与 ad 到 ab 的距离都是 1 —— 同分时按候选给出的顺序。"""
    got = closest("ab", ["ac", "ad"], cutoff=0.0, limit=2)
    assert got == ["ac", "ad"]


def test_cutoff_is_inclusive() -> None:
    # "abc" 与 "abd" 的相似度是 2/3
    assert closest("abc", ["abd"], cutoff=2 / 3) == ["abd"]
    assert closest("abc", ["abd"], cutoff=0.7) == []


def test_exact_match_first() -> None:
    got = closest("banana", WORDS, cutoff=0.0, limit=3)
    assert got[0] == "banana"


def test_cjk_candidates() -> None:
    got = closest("对帐完成", ["对账完成", "对账", "报销单"])
    assert got[0] == "对账完成"
