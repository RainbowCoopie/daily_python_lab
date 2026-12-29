'''编辑距离与模糊匹配: 两行 DP 的 Levenshtein、Damerau 换位、归一化相似度与最近候选。

灵感来源:
- 滚动两行即可, 内存从 O(mn) 降到 O(m); 而且**当前行的最小值已经超过阈值时就可以提前终止** ——
  后面的行只会更大
  (https://cloud.tencent.cn/developer/ask/sof/1663087)
- Damerau-Levenshtein 把相邻换位也算一次编辑; 它的"受限版"(Optimal String Alignment)只允许
  原本就相邻的一对字符换位, 不受限版允许换位前后还有增删。两者在 `ca`/`abc` 这类输入上才会分叉
  (https://dl.acm.org/doi/pdf/10.1145/1963190.1963191)
- 归一化相似度的常用写法: 1 − 编辑距离 / 两个字符串中的较长者
  (https://www.volcengine.com/article/5243272)

为什么值得单独做一层: "这个名字是不是刚才那个打错了"——错别字纠正、OCR 后处理、
模糊去重、命令建议都要这个问题。而最容易忽略的是**代价**: 朴素实现是 O(mn) 时间 + O(mn) 内存,
在几千个候选里找最像的那个, 往往只需要"距离不超过 2 的那些", 带了阈值就能提前收工。
'''

SLUG = "fuzzy"
TITLE = "编辑距离与模糊匹配"
TAGS = ["Levenshtein", "Damerau", "相似度", "模糊匹配"]
PKG = "fuzzy"
SUMMARY = "Levenshtein(带阈值提前退出)、Damerau 换位、归一化相似度、在候选里找最像的那几个。"
STACK_NOTES = [
    "Levenshtein 用两行滚动数组, 内存 O(m); 当前行最小值超过阈值即可提前返回「超限」",
    "Damerau 换位算一次编辑 —— ab 与 ba 距离是 1 而不是 2",
    "相似度 = 1 - 距离/较长长度; 两个空串的相似度定义为 1",
]
NOTES = """
**三个函数**:
- `levenshtein(a, b)` —— 插入/删除/替换各算 1;
- `damerau_levenshtein(a, b)` —— 再多一种: 相邻两字符换位算 1。`ab` ↔ `ba` 是 1 而不是 2;
- `similarity(a, b)` —— `1 - 距离/较长长度`, 落在 [0,1]。

**提前退出**: 传了 `max_distance` 时, 一旦某一行里的最小值已经超过它, 就直接返回
`max_distance + 1` 作为"超限"的哨兵值 —— 后面的行只会更大, 没必要再算。
注意返回值是**哨兵**而不是精确距离: 只需要知道"超没超"的场景够用。

**关于受限版 Damerau**: 本模块实现的是受限版(OSA), 换位只发生在相邻字符之间。
对绝大多数"找错别字"的场景够用; 不受限版在换位前后还允许增删, 结果可能更小 ——
只有像 `ca` → `abc` 这样的输入才会看到两者不同。

**`closest` 的排序**: 按相似度降序, 同分时按候选原始顺序(稳定), 低于 cutoff 的丢弃。
"""

FILES = {
    "fuzzy/__init__.py": '''from .distance import closest, damerau_levenshtein, levenshtein, similarity

__all__ = ["levenshtein", "damerau_levenshtein", "similarity", "closest"]
''',
    "fuzzy/distance.py": '''# 编辑距离与模糊匹配。
from __future__ import annotations

from typing import Sequence


def levenshtein(a: str, b: str, *, max_distance: int | None = None) -> int:
    """编辑距离; 传 max_distance 时超限就提前返回 max_distance + 1 作为哨兵。"""
    first, second = str(a), str(b)
    if first == second:
        return 0
    if len(first) < len(second):
        first, second = second, first
    if max_distance is not None and abs(len(first) - len(second)) > max_distance:
        return max_distance + 1

    previous = list(range(len(second) + 1))
    for i, left in enumerate(first, 1):
        current = [i] + [0] * len(second)
        for j, right in enumerate(second, 1):
            cost = 0 if left == right else 1
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
        if max_distance is not None and min(current) > max_distance:
            return max_distance + 1
        previous = current
    return previous[len(second)]


def damerau_levenshtein(a: str, b: str) -> int:
    """受限 Damerau-Levenshtein(OSA): 相邻换位算一次编辑。"""
    first, second = str(a), str(b)
    rows, cols = len(first), len(second)
    table = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows + 1):
        table[i][0] = i
    for j in range(cols + 1):
        table[0][j] = j

    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            cost = 0 if first[i - 1] == second[j - 1] else 1
            table[i][j] = min(
                table[i - 1][j] + 1,
                table[i][j - 1] + 1,
                table[i - 1][j - 1] + cost,
            )
            if i > 1 and j > 1 and first[i - 1] == second[j - 2] and first[i - 2] == second[j - 1]:
                table[i][j] = min(table[i][j], table[i - 2][j - 2] + cost)
    return table[rows][cols]


def similarity(a: str, b: str) -> float:
    """1 - 距离 / 较长长度; 两个空串算 1。"""
    first, second = str(a), str(b)
    longest = max(len(first), len(second))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(first, second) / longest


def closest(word: str, candidates: Sequence[str], *, cutoff: float = 0.6, limit: int = 3) -> list[str]:
    """按相似度降序取前 limit 个; 同分保持候选原顺序。"""
    scored = [(similarity(word, candidate), index, candidate) for index, candidate in enumerate(candidates)]
    kept = [item for item in scored if item[0] >= cutoff]
    kept.sort(key=lambda item: (-item[0], item[1]))
    return [candidate for _, _, candidate in kept[: max(limit, 0)]]
''',
    "tests/test_distance.py": '''import pytest

from fuzzy import damerau_levenshtein, levenshtein, similarity


def test_identical() -> None:
    assert levenshtein("abc", "abc") == 0


def test_empty_vs_nonempty() -> None:
    assert levenshtein("", "abc") == 3
    assert levenshtein("abc", "") == 3


def test_both_empty() -> None:
    assert levenshtein("", "") == 0


def test_classic_kitten_sitting() -> None:
    assert levenshtein("kitten", "sitting") == 3


def test_single_substitution() -> None:
    assert levenshtein("flaw", "lawn") == 2


def test_symmetric() -> None:
    assert levenshtein("kitten", "sitting") == levenshtein("sitting", "kitten")


def test_cjk_characters_count_as_single_edits() -> None:
    assert levenshtein("对账完成", "对帐完成") == 1
    assert levenshtein("中文", "中文abc") == 3


def test_threshold_returns_sentinel_when_exceeded() -> None:
    assert levenshtein("kitten", "sitting", max_distance=2) == 3


def test_threshold_returns_exact_when_within() -> None:
    assert levenshtein("kitten", "sitting", max_distance=3) == 3


def test_threshold_zero_on_different_strings() -> None:
    assert levenshtein("abc", "abd", max_distance=0) == 1
    assert levenshtein("abc", "abc", max_distance=0) == 0


def test_length_difference_shortcut() -> None:
    assert levenshtein("abc", "abcdef", max_distance=1) == 2


def test_damerau_transposition_is_one_edit() -> None:
    assert damerau_levenshtein("ab", "ba") == 1
    assert levenshtein("ab", "ba") == 2


def test_damerau_matches_levenshtein_without_transpositions() -> None:
    assert damerau_levenshtein("kitten", "sitting") == 3


def test_damerau_identical_and_empty() -> None:
    assert damerau_levenshtein("abc", "abc") == 0
    assert damerau_levenshtein("", "abc") == 3


def test_damerau_symmetric() -> None:
    assert damerau_levenshtein("ca", "abc") == damerau_levenshtein("abc", "ca")


def test_similarity_identical() -> None:
    assert similarity("abc", "abc") == 1.0


def test_similarity_disjoint() -> None:
    assert similarity("abc", "xyz") == 0.0


def test_similarity_both_empty() -> None:
    assert similarity("", "") == 1.0


def test_similarity_values() -> None:
    assert similarity("abc", "abd") == pytest.approx(2 / 3)


def test_similarity_cjk() -> None:
    assert similarity("对账完成", "对帐完成") == pytest.approx(0.75)


def test_similarity_is_symmetric() -> None:
    assert similarity("hello", "hallo") == similarity("hallo", "hello")
''',
    "tests/test_closest.py": '''from fuzzy import closest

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
''',
}

CHALLENGE = {
    "target": "fuzzy/challenge.py",
    "tests": "tests/test_challenge.py",
    "prompt": (
        "在 fuzzy/challenge.py 中实现 suggest(word, vocabulary) -> str: "
        "用 fuzzy.distance.closest, 没有候选时返回 '(无建议)', 否则返回 '最接近: xxx'。不得修改其他模块。"
    ),
    "tests_content": '''from fuzzy.challenge import suggest


def test_suggest() -> None:
    assert suggest("aplpe", ["apple", "apply"]) == "最接近: apple"


def test_suggest_none() -> None:
    assert suggest("zzzz", []) == "(无建议)"
''',
}
