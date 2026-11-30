"""Tes algoritma inti  -  GIAN."""
import math
import pathlib
import re

from core.algorithms import (combine_score, jaccard, merge_sort, min_max, popularity_scores, score_candidates,
                             similarity_score)


# ------------------------------------------------------------ merge sort --- #
def test_merge_sort_empty_single_and_does_not_mutate():
    assert merge_sort([]) == [] and merge_sort([5]) == [5]
    data = [3, 1, 2]
    assert merge_sort(data) == [1, 2, 3] and data == [3, 1, 2]


def test_merge_sort_duplicates_reverse_and_matches_builtin():
    data = [5, 3, 5, 1, 3, 9, 0, 0, -2]
    assert merge_sort(data) == sorted(data)
    assert merge_sort(data, reverse=True) == sorted(data, reverse=True)


def test_merge_sort_random_large_matches_builtin():
    import random
    rnd = random.Random(7)
    data = [rnd.randint(-1000, 1000) for _ in range(2000)]
    assert merge_sort(data) == sorted(data)


def test_merge_sort_is_stable_ascending_and_descending():
    rows = [{"n": "a", "s": 2}, {"n": "b", "s": 1}, {"n": "c", "s": 2}, {"n": "d", "s": 1}]
    assert [r["n"] for r in merge_sort(rows, key=lambda r: r["s"])] == ["b", "d", "a", "c"]
    assert [r["n"] for r in merge_sort(rows, key=lambda r: r["s"], reverse=True)] == ["a", "c", "b", "d"]


def test_merge_sort_strings_case_insensitive():
    assert merge_sort(["banana", "Apple", "cherry", "apple2"]) == ["Apple", "apple2", "banana", "cherry"]
    assert merge_sort(["b", "B", "a"]) == ["a", "b", "B"]          # b & B sama -> urutan semula


# --------------------------------------------------------------- jaccard --- #
def test_jaccard_basic_empty_and_duplicates():
    assert jaccard({"a", "b"}, {"b", "c"}) == 1 / 3
    assert jaccard(["a", "a", "b"], ["a", "b"]) == 1.0           # list dengan duplikat dianggap himpunan
    assert jaccard(set(), {"a"}) == 0.0 and jaccard(set(), set()) == 0.0
    assert jaccard({"a"}, {"b"}) == 0.0


# ------------------------------------------------------------ normalisasi --- #
def test_min_max_range_and_all_equal():
    assert min_max([]) == [] and min_max([7]) == [1.0]
    assert min_max([5, 5, 5]) == [1.0, 1.0, 1.0]
    assert min_max([0, 5, 10]) == [0.0, 0.5, 1.0]


def test_popularity_scores_log_scaled_and_handles_zero_none():
    p = popularity_scores([0, 100, 1_000_000])
    assert p[0] == 0.0 and p[2] == 1.0 and 0 < p[1] < 0.5          # log meredam: 100 jauh di bawah 1 juta
    assert popularity_scores([None, 0]) == [1.0, 1.0]
    assert math.isclose(popularity_scores([10, 1000])[0], 0.0)


# ---------------------------------------------------------------- skoring --- #
def test_similarity_score_formula():
    maps = [{"c": 0.8}, {"c": 0.6}, {}]                              # 2 dari 3 favorit memuat c
    assert math.isclose(similarity_score("c", maps), (2 / 3) * 0.7)
    assert similarity_score("zzz", maps) == 0.0 and similarity_score("c", []) == 0.0


def test_combine_score_weights_and_range():
    assert math.isclose(combine_score(1, 1, 1), 1.0) and combine_score(0, 0, 0) == 0.0
    assert math.isclose(combine_score(1, 0, 0), 0.5)
    assert math.isclose(combine_score(0, 1, 0), 0.3)
    assert math.isclose(combine_score(0, 0, 1), 0.2)
    assert combine_score(5, 5, 5) == 1.0                             # dijepit ke 0..1


def test_score_candidates_adds_fields_keeps_order_and_range():
    cands = [{"key": "a", "tags": ["x", "y"], "listeners": 10}, {"key": "b", "tags": [], "listeners": 1000}]
    out = score_candidates(cands, [{"a": 0.5}], {"x"})
    assert [c["key"] for c in out] == ["a", "b"] and "score" not in cands[0]   # masukan tidak diubah
    for c in out:
        assert all(0 <= c[f] <= 1 for f in ("s_similar", "s_tag", "s_pop", "score"))
    assert math.isclose(out[0]["s_tag"], 0.5) and out[1]["s_pop"] == 1.0


def test_core_does_not_use_builtin_sorting():
    """Fitur inti tidak boleh memakai sorted(), .sort(), bisect, atau sort_values."""
    bad = re.compile(r"\bsorted\s*\(|\.sort\s*\(|\bbisect\b|sort_values|\bheapq\b")
    for path in pathlib.Path("core").glob("*.py"):
        code = "\n".join(line.split("#")[0] for line in path.read_text(encoding="utf-8").splitlines())
        code = re.sub(r'"""[\s\S]*?"""', "", code)                   # abaikan docstring
        assert not bad.search(code), f"{path} memakai pengurutan bawaan"
