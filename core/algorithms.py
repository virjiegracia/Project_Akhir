"""Algoritma inti  -  GIAN (branch feature/algoritma).

Semuanya ditulis sendiri (TIDAK memakai sorted(), list.sort(), bisect, atau df.sort_values):
- merge_sort            : O(n log n), rekursif, stabil, tidak membedakan huruf besar/kecil untuk teks
- jaccard               : kemiripan dua himpunan tag, O(|A| + |B|)
- min_max / popularity_scores : normalisasi 0..1 (log1p + min-max), O(n)
- similarity_score, combine_score, score_candidates : skor akhir
      Skor = 0,5 x S_similar + 0,3 x S_tag + 0,2 x S_pop
"""
from __future__ import annotations

import math
from typing import Any, Callable

from core.config import WEIGHT_POP, WEIGHT_SIMILAR, WEIGHT_TAG


# ------------------------------------------------------------- merge sort --- #
def _cmp_value(value: Any) -> Any:
    return value.casefold() if isinstance(value, str) else value


def merge_sort(items: list, key: Callable[[Any], Any] | None = None, reverse: bool = False) -> list:
    """Urutkan list (list baru; aslinya tidak diubah). Stabil: elemen berkunci sama tetap pada urutan semula,
    juga saat reverse=True. Teks dibandingkan tanpa membedakan huruf besar/kecil."""
    get = key or (lambda x: x)
    pairs = [(_cmp_value(get(x)), x) for x in items]       # hitung kunci sekali per elemen
    return [x for _, x in _sort_pairs(pairs, reverse)]


def _sort_pairs(pairs: list, reverse: bool) -> list:
    if len(pairs) <= 1:
        return pairs[:]
    mid = len(pairs) // 2
    return _merge(_sort_pairs(pairs[:mid], reverse), _sort_pairs(pairs[mid:], reverse), reverse)


def _merge(left: list, right: list, reverse: bool) -> list:
    merged, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        lk, rk = left[i][0], right[j][0]
        take_left = lk >= rk if reverse else lk <= rk      # '=' mengambil kiri lebih dulu -> stabil
        if take_left:
            merged.append(left[i]); i += 1
        else:
            merged.append(right[j]); j += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged


# ----------------------------------------------------- jaccard & normalisasi --- #
def jaccard(a, b) -> float:
    """|A ∩ B| / |A ∪ B|. Dua himpunan kosong -> 0.0 (tidak ada bukti kemiripan)."""
    sa, sb = set(a), set(b)
    union = len(sa | sb)
    return len(sa & sb) / union if union else 0.0


def min_max(values: list[float]) -> list[float]:
    """Skala ke 0..1. Bila semua nilai sama (atau hanya 1 nilai) -> semuanya 1.0."""
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return [1.0] * len(values)
    return [(v - lo) / (hi - lo) for v in values]


def popularity_scores(listeners: list[int]) -> list[float]:
    """S_pop = min-max( log1p(listeners) ). Log meredam selisih ekstrem antara lagu hits dan lagu kecil."""
    return min_max([math.log1p(max(0, int(n or 0))) for n in listeners])


# ---------------------------------------------------------------- skoring --- #
def similarity_score(candidate_key: str, similar_maps: list[dict[str, float]]) -> float:
    """S_similar = (jumlah favorit yang daftar mirip-nya memuat kandidat / jumlah favorit) x rata-rata match.
    similar_maps: satu dict {kunci_lagu: match} per lagu favorit."""
    if not similar_maps:
        return 0.0
    matches = [m[candidate_key] for m in similar_maps if candidate_key in m]
    if not matches:
        return 0.0
    return (len(matches) / len(similar_maps)) * (sum(matches) / len(matches))


def combine_score(s_similar: float, s_tag: float, s_pop: float) -> float:
    score = WEIGHT_SIMILAR * s_similar + WEIGHT_TAG * s_tag + WEIGHT_POP * s_pop
    return max(0.0, min(1.0, score))


def score_candidates(candidates: list[dict], similar_maps: list[dict[str, float]], reference_tags: set[str]) -> list[dict]:
    """Beri skor ke tiap kandidat (dict harus punya 'key', 'tags', 'listeners'). Mengembalikan salinan
    ber-field s_similar, s_tag, s_pop, score. Urutan masukan dipertahankan (pengurutan oleh pemanggil)."""
    pops = popularity_scores([c.get("listeners", 0) for c in candidates])
    scored = []
    for cand, s_pop in zip(candidates, pops):
        s_sim = similarity_score(cand["key"], similar_maps)
        s_tag = jaccard(cand.get("tags", []), reference_tags)
        scored.append({**cand, "s_similar": s_sim, "s_tag": s_tag, "s_pop": s_pop,
                       "score": combine_score(s_sim, s_tag, s_pop)})
    return scored
