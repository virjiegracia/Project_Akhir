"""Filter, pengurutan (merge sort), dan pencarian judul (binary search) untuk halaman hasil."""
from __future__ import annotations

from core.algorithms import binary_search_all, binary_search_prefix, count_frequencies, merge_sort
from core.models import normalize_tags

SORT_OPTIONS = {"Skor": "score", "Popularitas (listeners)": "listeners", "Judul": "title", "Artis": "artist"}
SEARCH_MODES = ("Prefix", "Persis")


def collect_tags(results: list[dict], limit: int | None = None) -> list[str]:
    """Tag yang muncul di hasil, urut dari yang paling sering."""
    tags: list[str] = []
    for song in results or []:
        tags.extend(normalize_tags(song.get("tags", [])))
    ordered = [tag for tag, _ in count_frequencies(tags)]
    return ordered[:limit] if limit else ordered


def filter_by_tags(results: list[dict], tags: list[str]) -> list[dict]:
    """Pertahankan lagu yang memiliki minimal satu tag terpilih (operasi set)."""
    wanted = set(normalize_tags(tags))
    if not wanted:
        return list(results or [])
    return [s for s in results or [] if wanted & set(normalize_tags(s.get("tags", [])))]


def search_title(results: list[dict], query: str, mode: str = "Prefix") -> list[dict]:
    """Urutkan menurut judul (merge sort) lalu cari dengan binary search."""
    if not str(query or "").strip():
        return list(results or [])
    by_title = merge_sort(results or [], key="title")
    if mode == "Persis":
        return binary_search_all(by_title, query, key="title")
    return binary_search_prefix(by_title, query, key="title")


def browse(results: list[dict], tags: list[str] | None = None, sort_label: str = "Skor",
           descending: bool = True, query: str = "", mode: str = "Prefix") -> list[dict]:
    """Gabungan: filter tag -> cari judul (binary search) -> urutkan (merge sort)."""
    items = filter_by_tags(results, tags or [])
    items = search_title(items, query, mode)
    sort_key = SORT_OPTIONS.get(sort_label, "score")
    return merge_sort(items, key=sort_key, reverse=descending)
