"""Provider data demo (tanpa jaringan)  -  NATALIA (branch feature/api-gemini-cache).

FakeMusicProvider memuat data/demo_tracks.json dan meniru Last.fm: lagu mirip dihitung dari kemiripan tag
(Jaccard). Dipakai otomatis saat API key kosong (Mode Demo), saat TUNEMATCH_DEMO=1, dan di test.
Catatan: heapq.nlargest dipakai di sini karena ini data tiruan, bukan algoritma inti aplikasi
(pemeringkatan rekomendasi tetap memakai merge_sort buatan sendiri di core/algorithms.py).
"""
from __future__ import annotations

import heapq
import json
from pathlib import Path

from core.config import DEMO_DATA_PATH
from core.models import make_key, normalize_text
from services.base import MusicDataProvider


class FakeMusicProvider(MusicDataProvider):
    name = "Demo"
    is_demo = True

    def __init__(self, path: Path | str = DEMO_DATA_PATH, tracks: list[dict] | None = None):
        if tracks is None:
            tracks = json.loads(Path(path).read_text(encoding="utf-8"))["tracks"]
        self._songs: dict[str, dict] = {}  # kunci 'artis | judul' -> data lagu
        for t in tracks:
            self._songs[make_key(t["title"], t["artist"])] = {
                "title": t["title"], "artist": t["artist"], "listeners": int(t.get("listeners", 0)),
                "tags": [normalize_text(x) for x in t.get("tags", [])]}

    # ----------------------------------------------------------------- util --- #
    @staticmethod
    def _brief(song: dict) -> dict:
        return {"title": song["title"], "artist": song["artist"], "listeners": song["listeners"]}

    @staticmethod
    def _jaccard(a: set, b: set) -> float:
        return len(a & b) / len(a | b) if a and b else 0.0

    # ------------------------------------------------------------ interface --- #
    def search_tracks(self, query: str, limit: int = 10) -> list[dict]:
        tokens = normalize_text(query).split()
        if not tokens:
            return []
        hits = [s for s in self._songs.values()
                if all(tok in normalize_text(f"{s['artist']} {s['title']}") for tok in tokens)]
        return [self._brief(s) for s in heapq.nlargest(limit, hits, key=lambda s: s["listeners"])]

    def get_artist_top_tracks(self, artist: str, limit: int = 10) -> list[dict]:
        wanted = normalize_text(artist)
        hits = [s for s in self._songs.values() if normalize_text(s["artist"]) == wanted]
        return [self._brief(s) for s in heapq.nlargest(limit, hits, key=lambda s: s["listeners"])]

    def get_similar(self, title: str, artist: str, limit: int = 30) -> list[dict]:
        base = self._songs.get(make_key(title, artist))
        if not base:
            return []
        base_tags, scored = set(base["tags"]), []
        for key, s in self._songs.items():
            if key == make_key(title, artist):
                continue
            sim = self._jaccard(base_tags, set(s["tags"]))
            if sim > 0:
                scored.append((sim, s["listeners"], s))
        best = heapq.nlargest(limit, scored, key=lambda x: (x[0], x[1]))
        return [{"title": s["title"], "artist": s["artist"], "match": round(sim, 4)} for sim, _, s in best]

    def get_top_tags(self, title: str, artist: str, limit: int = 8) -> list[str]:
        song = self._songs.get(make_key(title, artist))
        return list(song["tags"][:limit]) if song else []

    def get_track_info(self, title: str, artist: str) -> dict:
        song = self._songs.get(make_key(title, artist))
        return {"title": song["title"], "artist": song["artist"], "listeners": song["listeners"],
                "tags": list(song["tags"])} if song else {}

    def get_tag_top_tracks(self, tag: str, limit: int = 20) -> list[dict]:
        wanted = normalize_text(tag)
        hits = [s for s in self._songs.values() if wanted in s["tags"]]
        return [{"title": s["title"], "artist": s["artist"]} for s in
                heapq.nlargest(limit, hits, key=lambda s: s["listeners"])]
