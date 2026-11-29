import math
import re
from pathlib import Path

import pytest

from core.algorithms import (
    binary_search, binary_search_all, binary_search_prefix, combine_score, count_frequencies,
    jaccard, merge_sort, normalize, popularity_scores, score_candidates, similarity_score,
)
from core.config import WEIGHT_POP, WEIGHT_SIMILAR, WEIGHT_TAG


# ----------------------------- merge sort ---------------------------------- #
def test_merge_sort_empty_and_single():
    assert merge_sort([]) == []
    assert merge_sort([5]) == [5]


def test_merge_sort_numbers_and_duplicates():
    data = [5, 3, 9, 1, 3, 7, 1]
    assert merge_sort(data) == [1, 1, 3, 3, 5, 7, 9]
    assert merge_sort(data, reverse=True) == [9, 7, 5, 3, 3, 1, 1]
    assert data == [5, 3, 9, 1, 3, 7, 1], "input tidak boleh diubah"


def test_merge_sort_is_stable_ascending_and_descending():
    items = [{"id": i, "score": s} for i, s in enumerate([0.5, 0.9, 0.5, 0.1, 0.9])]
    asc = merge_sort(items, key="score")
    assert [x["id"] for x in asc] == [3, 0, 2, 1, 4]
    desc = merge_sort(items, key="score", reverse=True)
    assert [x["id"] for x in desc] == [1, 4, 0, 2, 3]


def test_merge_sort_case_insensitive_strings():
    items = [{"title": "banana"}, {"title": "Apple"}, {"title": "cherry"}, {"title": "apple"}]
    result = [x["title"] for x in merge_sort(items, key="title")]
    assert result == ["Apple", "apple", "banana", "cherry"]


def test_merge_sort_callable_key_and_none_values():
    items = [{"v": None}, {"v": 2}, {"v": 1}]
    assert [x["v"] for x in merge_sort(items, key="v")] == [None, 1, 2]
    assert merge_sort(["bb", "a", "ccc"], key=len) == ["a", "bb", "ccc"]


def test_merge_sort_matches_builtin_on_random_data():
    import random

    rng = random.Random(42)
    data = [rng.randint(-1000, 1000) for _ in range(500)]
    expected = sorted(data)  # hanya di tes sebagai pembanding
    assert merge_sort(data) == expected


# ----------------------------- binary search ------------------------------- #
@pytest.fixture
def sorted_songs():
    songs = [{"title": t} for t in ["Weightless", "holocene", "Happy", "Hati-Hati di Jalan",
                                     "Believer", "Happy", "Numb", "夜に駆ける"]]
    return merge_sort(songs, key="title")


def test_binary_search_exact(sorted_songs):
    idx = binary_search(sorted_songs, "HOLOCENE")
    assert idx >= 0 and sorted_songs[idx]["title"] == "holocene"
    assert binary_search(sorted_songs, "tidak ada") == -1
    assert binary_search(sorted_songs, "") == -1
    assert binary_search([], "x") == -1
    assert binary_search(sorted_songs, "夜に駆ける") >= 0


def test_binary_search_returns_first_of_duplicates(sorted_songs):
    idx = binary_search(sorted_songs, "happy")
    assert idx == 0 or sorted_songs[idx - 1]["title"].casefold() != "happy"
    assert len(binary_search_all(sorted_songs, "Happy")) == 2


def test_binary_search_prefix(sorted_songs):
    titles = [s["title"] for s in binary_search_prefix(sorted_songs, "ha")]
    assert titles == ["Happy", "Happy", "Hati-Hati di Jalan"]
    assert binary_search_prefix(sorted_songs, "zzz") == []
    assert len(binary_search_prefix(sorted_songs, "")) == len(sorted_songs)


# ----------------------------- jaccard & normalize ------------------------- #
def test_jaccard():
    assert jaccard([], []) == 0.0
    assert jaccard(["a"], []) == 0.0
    assert jaccard(["Chill", "lo-fi"], ["chill", "LO-FI"]) == 1.0
    assert jaccard(["a", "b"], ["b", "c"]) == pytest.approx(1 / 3)


def test_normalize():
    assert normalize([]) == []
    assert normalize([7, 7, 7]) == [1.0, 1.0, 1.0]
    assert normalize([0, 5, 10]) == [0.0, 0.5, 1.0]


def test_popularity_uses_log1p():
    scores = popularity_scores([0, 9, 99])
    assert scores[0] == 0.0 and scores[-1] == 1.0
    assert scores[1] == pytest.approx(math.log1p(9) / math.log1p(99))


# ----------------------------- skor ---------------------------------------- #
def test_weights_are_fixed():
    assert (WEIGHT_SIMILAR, WEIGHT_TAG, WEIGHT_POP) == (0.5, 0.3, 0.2)
    assert combine_score(1, 1, 1) == pytest.approx(1.0)
    assert combine_score(1, 0, 0) == pytest.approx(0.5)
    assert combine_score(0, 1, 0) == pytest.approx(0.3)
    assert combine_score(0, 0, 1) == pytest.approx(0.2)


def test_similarity_score():
    assert similarity_score([], 3) == 0.0
    assert similarity_score([0.8], 0) == 0.0
    assert similarity_score([1.0, 0.5], 4) == pytest.approx(0.5 * 0.75)


def test_score_candidates_range_and_components():
    cands = [
        {"key": "a | x", "tags": ["chill", "night"], "listeners": 1000},
        {"key": "b | y", "tags": ["rock"], "listeners": 10},
        {"key": "c | z", "tags": [], "listeners": 0},
    ]
    fav_sim = {"f1 | s1": {"a | x": 1.0, "b | y": 0.5}, "f2 | s2": {"a | x": 0.6}}
    score_candidates(cands, fav_sim, ["chill", "night", "study"], n_favorites=2)
    for c in cands:
        for field in ("s_similar", "s_tag", "s_pop", "score"):
            assert 0.0 <= c[field] <= 1.0
        assert c["score"] == pytest.approx(0.5 * c["s_similar"] + 0.3 * c["s_tag"] + 0.2 * c["s_pop"], abs=1e-5)
    assert cands[0]["s_similar"] == pytest.approx(0.8)
    assert cands[1]["s_similar"] == pytest.approx(0.25)
    assert cands[0]["s_tag"] == pytest.approx(2 / 3)
    assert cands[0]["score"] > cands[1]["score"] > 0


def test_count_frequencies_desc():
    assert count_frequencies(["a", "b", "a", "c", "a", "b"]) == [("a", 3), ("b", 2), ("c", 1)]


def test_core_does_not_use_builtin_sorting():
    """Fitur inti tidak boleh memakai sorted(), .sort(), bisect, atau sort_values."""
    root = Path(__file__).resolve().parent.parent
    forbidden = re.compile(r"\bsorted\(|\.sort\(|\bimport bisect\b|from bisect|sort_values\(")
    offenders = []
    for folder in ("core", "services", "ui", "reports", "pages"):
        for path in (root / folder).glob("*.py"):
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0]
                if forbidden.search(code):
                    offenders.append(f"{path.name}:{lineno}")
    for path in [root / "app.py"]:
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if forbidden.search(line.split("#", 1)[0]):
                offenders.append(f"{path.name}:{lineno}")
    assert offenders == []
