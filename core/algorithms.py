"""Algoritma inti TuneMatch - semuanya ditulis manual.

DILARANG untuk fitur inti: fungsi bawaan ``sorted``, metode ``list.sort``, modul ``bisect``,
dan ``DataFrame.sort_values`` - semua pengurutan & pencarian memakai fungsi di bawah.

| Fungsi                 | Algoritma                         | Kompleksitas waktu |
|------------------------|-----------------------------------|--------------------|
| merge_sort             | Merge sort rekursif, stabil       | O(n log n)         |
| binary_search          | Binary search (lower bound) exact | O(log n)           |
| binary_search_prefix   | Lower bound + scan prefix         | O(log n + k)       |
| jaccard                | |A∩B| / |A∪B| berbasis set         | O(|A| + |B|)       |
| normalize              | Min-max scaling                   | O(n)               |
| score_candidates       | Skor gabungan 0.5/0.3/0.2         | O(c · f + c · t)   |
"""
from __future__ import annotations

import math
from typing import Any, Callable, Iterable, Sequence

from core.config import WEIGHT_POP, WEIGHT_SIMILAR, WEIGHT_TAG
from core.models import normalize_text

KeyLike = str | Callable[[Any], Any] | None


# --------------------------------------------------------------------------- #
# Utilitas kunci perbandingan
# --------------------------------------------------------------------------- #
def _resolve_key(key: KeyLike) -> Callable[[Any], Any]:
    if key is None:
        return lambda item: item
    if callable(key):
        return key
    field_name = key

    def getter(item: Any) -> Any:
        if isinstance(item, dict):
            return item.get(field_name)
        return getattr(item, field_name, None)

    return getter


def _comparable(value: Any) -> tuple:
    """Ubah nilai menjadi tuple yang aman dibandingkan antar tipe.

    None < angka < string; string dibandingkan case-insensitive (casefold).
    """
    if value is None:
        return (0, 0)
    if isinstance(value, bool):
        return (1, int(value))
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return (0, 0)
        return (1, value)
    return (2, str(value).strip().casefold())


# --------------------------------------------------------------------------- #
# 1. Merge sort
# --------------------------------------------------------------------------- #
def merge_sort(items: Sequence[Any], key: KeyLike = None, reverse: bool = False) -> list[Any]:
    """Urutkan ``items`` dengan merge sort rekursif yang STABIL.

    Args:
        items: urutan yang akan diurutkan (tidak diubah; hasil berupa list baru).
        key: nama field dict/atribut (mis. ``"score"``, ``"listeners"``, ``"title"``,
            ``"artist"``) atau fungsi kunci. String dibandingkan case-insensitive.
        reverse: ``True`` untuk menurun (descending), tetap stabil.

    Kompleksitas: waktu O(n log n), ruang O(n).
    """
    get_key = _resolve_key(key)
    decorated = [(_comparable(get_key(item)), item) for item in items]
    return [item for _, item in _merge_sort_decorated(decorated, reverse)]


def _merge_sort_decorated(seq: list[tuple], reverse: bool) -> list[tuple]:
    if len(seq) <= 1:
        return list(seq)
    mid = len(seq) // 2
    left = _merge_sort_decorated(seq[:mid], reverse)
    right = _merge_sort_decorated(seq[mid:], reverse)
    return _merge(left, right, reverse)


def _merge(left: list[tuple], right: list[tuple], reverse: bool) -> list[tuple]:
    merged: list[tuple] = []
    i = j = 0
    while i < len(left) and j < len(right):
        left_key, right_key = left[i][0], right[j][0]
        # Ambil dari kiri saat sama -> stabil (urutan asli dipertahankan).
        take_left = left_key >= right_key if reverse else left_key <= right_key
        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    while i < len(left):
        merged.append(left[i])
        i += 1
    while j < len(right):
        merged.append(right[j])
        j += 1
    return merged


# --------------------------------------------------------------------------- #
# 2. Binary search (exact & prefix)
# --------------------------------------------------------------------------- #
def _search_key(value: Any) -> str:
    return str(value or "").strip().casefold()


def _lower_bound(sorted_items: Sequence[Any], target: str, get_key: Callable[[Any], Any]) -> int:
    """Indeks pertama dengan kunci >= target. O(log n)."""
    low, high = 0, len(sorted_items)
    while low < high:
        mid = (low + high) // 2
        if _search_key(get_key(sorted_items[mid])) < target:
            low = mid + 1
        else:
            high = mid
    return low


def binary_search(sorted_items: Sequence[Any], title: str, key: KeyLike = "title") -> int:
    """Cari judul yang sama persis (case-insensitive) pada list TERURUT menurut ``key``.

    Mengembalikan indeks kemunculan PERTAMA, atau -1 bila tidak ada.
    Kompleksitas: O(log n).
    """
    target = _search_key(title)
    if not target:
        return -1
    get_key = _resolve_key(key)
    index = _lower_bound(sorted_items, target, get_key)
    if index < len(sorted_items) and _search_key(get_key(sorted_items[index])) == target:
        return index
    return -1


def binary_search_all(sorted_items: Sequence[Any], title: str, key: KeyLike = "title") -> list[Any]:
    """Semua elemen dengan judul sama persis (bisa >1 bila beda artis). O(log n + k)."""
    get_key = _resolve_key(key)
    index = binary_search(sorted_items, title, key)
    if index < 0:
        return []
    target = _search_key(title)
    found = []
    while index < len(sorted_items) and _search_key(get_key(sorted_items[index])) == target:
        found.append(sorted_items[index])
        index += 1
    return found


def binary_search_prefix(sorted_items: Sequence[Any], prefix: str, key: KeyLike = "title") -> list[Any]:
    """Semua elemen yang judulnya diawali ``prefix`` (case-insensitive).

    Langkah: lower bound untuk prefix (O(log n)), lalu kumpulkan elemen berurutan
    selama masih diawali prefix (O(k)). Total O(log n + k).
    """
    target = _search_key(prefix)
    if not target:
        return list(sorted_items)
    get_key = _resolve_key(key)
    index = _lower_bound(sorted_items, target, get_key)
    found = []
    while index < len(sorted_items) and _search_key(get_key(sorted_items[index])).startswith(target):
        found.append(sorted_items[index])
        index += 1
    return found


# --------------------------------------------------------------------------- #
# 3. Jaccard & 4. Normalisasi
# --------------------------------------------------------------------------- #
def jaccard(a: Iterable[Any], b: Iterable[Any]) -> float:
    """Kemiripan Jaccard |A ∩ B| / |A ∪ B| (tag dinormalisasi). 0.0 bila keduanya kosong.

    Kompleksitas: O(|A| + |B|) memakai operasi set.
    """
    set_a = {normalize_text(x) for x in (a or []) if normalize_text(x)}
    set_b = {normalize_text(x) for x in (b or []) if normalize_text(x)}
    union = set_a | set_b
    if not union:
        return 0.0
    return len(set_a & set_b) / len(union)


def normalize(values: Sequence[float]) -> list[float]:
    """Min-max scaling ke rentang [0, 1]. Semua nilai sama -> semuanya 1.0. O(n)."""
    if not values:
        return []
    low, high = min(values), max(values)
    if high == low:
        return [1.0 for _ in values]
    span = high - low
    return [(v - low) / span for v in values]


def popularity_scores(listeners: Sequence[int | float]) -> list[float]:
    """Popularitas ternormalisasi: min-max dari ``log1p(listeners)``. O(n)."""
    return normalize([math.log1p(max(0.0, float(x or 0))) for x in listeners])


# --------------------------------------------------------------------------- #
# 5. Skoring
# --------------------------------------------------------------------------- #
def combine_score(s_similar: float, s_tag: float, s_pop: float) -> float:
    """Skor = 0.5×S_similar + 0.3×S_tag + 0.2×S_pop (bobot tetap)."""
    return WEIGHT_SIMILAR * s_similar + WEIGHT_TAG * s_tag + WEIGHT_POP * s_pop


def similarity_score(matches: Sequence[float], n_favorites: int) -> float:
    """S_similar = (jumlah favorit yang memuat kandidat ÷ jumlah favorit) × rata-rata match."""
    if n_favorites <= 0 or not matches:
        return 0.0
    coverage = len(matches) / n_favorites
    mean_match = sum(matches) / len(matches)
    return max(0.0, min(1.0, coverage * mean_match))


def score_candidates(candidates: list[dict], favorite_similar: dict[str, dict[str, float]],
                     target_tags: Iterable[str], n_favorites: int) -> list[dict]:
    """Hitung s_similar, s_tag, s_pop, dan score untuk tiap kandidat (in-place + return).

    Args:
        candidates: list dict lagu; wajib berisi ``key``, ``tags``, ``listeners``.
        favorite_similar: {kunci_favorit: {kunci_kandidat: match}} dari track.getSimilar.
        target_tags: tag favorit ∪ lastfm_tags dari AI.
        n_favorites: jumlah lagu favorit.

    Kompleksitas: O(c·f) untuk S_similar + O(c·t) untuk Jaccard + O(c) normalisasi,
    dengan c = kandidat, f = favorit, t = rata-rata jumlah tag.
    """
    target = set(normalize_text(t) for t in target_tags if normalize_text(t))
    pops = popularity_scores([c.get("listeners", 0) for c in candidates])
    for cand, s_pop in zip(candidates, pops):
        matches = []
        for sim_map in favorite_similar.values():
            if cand["key"] in sim_map:
                matches.append(float(sim_map[cand["key"]]))
        s_similar = similarity_score(matches, n_favorites)
        s_tag = jaccard(cand.get("tags", []), target)
        cand["s_similar"] = round(s_similar, 6)
        cand["s_tag"] = round(s_tag, 6)
        cand["s_pop"] = round(s_pop, 6)
        cand["score"] = round(combine_score(s_similar, s_tag, s_pop), 6)
        cand["similar_hits"] = len(matches)
    return candidates


def count_frequencies(items: Iterable[str]) -> list[tuple[str, int]]:
    """Hitung frekuensi (dict) lalu urutkan menurun dengan merge_sort. O(n + u log u)."""
    counts: dict[str, int] = {}
    for item in items:
        counts[item] = counts.get(item, 0) + 1
    return [(k, v) for k, v in merge_sort(list(counts.items()), key=lambda kv: kv[1], reverse=True)]
