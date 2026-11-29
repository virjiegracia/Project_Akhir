"""Penyedia data untuk Mode Demo - membaca ``data/demo_tracks.json`` tanpa jaringan."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from core.algorithms import merge_sort
from core.config import DEMO_TRACKS_PATH
from core.models import make_key, normalize_text
from services.base import MediaProvider, MusicDataProvider


@lru_cache(maxsize=4)
def load_demo_tracks(path: str = str(DEMO_TRACKS_PATH)) -> tuple[dict, ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tracks = data["tracks"] if isinstance(data, dict) else data
    return tuple(tracks)


class FakeMusicProvider(MusicDataProvider):
    """Meniru Last.fm memakai dataset lokal. Setiap metode menambah ``api_calls``."""

    name = "Last.fm (demo)"
    is_demo = True

    def __init__(self, data_path: Path | str | None = None) -> None:
        self._tracks = load_demo_tracks(str(data_path or DEMO_TRACKS_PATH))
        self._index: dict[str, dict] = {}
        for track in self._tracks:
            self._index[make_key(track["artist"], track["title"])] = track
        self._calls = 0

    @property
    def api_calls(self) -> int:
        return self._calls

    @staticmethod
    def _brief(track: dict) -> dict:
        return {"title": track["title"], "artist": track["artist"], "url": track.get("url", ""),
                "listeners": int(track.get("listeners", 0))}

    def _lookup(self, artist: str, title: str) -> dict | None:
        return self._index.get(make_key(artist, title))

    def search_track(self, query: str, limit: int = 10) -> list[dict]:
        self._calls += 1
        tokens = normalize_text(query).split()
        if not tokens:
            return []
        hits = []
        for track in self._tracks:
            haystack = normalize_text(f"{track['title']} {track['artist']}")
            if all(tok in haystack for tok in tokens):
                hits.append(self._brief(track))
        return merge_sort(hits, key="listeners", reverse=True)[:limit]

    def search_artist(self, query: str, limit: int = 5) -> list[dict]:
        self._calls += 1
        needle = normalize_text(query)
        if not needle:
            return []
        artists: dict[str, dict] = {}
        for track in self._tracks:
            if needle in normalize_text(track["artist"]):
                entry = artists.setdefault(track["artist"], {"name": track["artist"], "listeners": 0, "url": ""})
                entry["listeners"] = max(entry["listeners"], int(track.get("listeners", 0)))
        return merge_sort(list(artists.values()), key="listeners", reverse=True)[:limit]

    def get_artist_top_tracks(self, artist: str, limit: int = 10) -> list[dict]:
        self._calls += 1
        name = normalize_text(artist)
        hits = [self._brief(t) for t in self._tracks if normalize_text(t["artist"]) == name]
        return merge_sort(hits, key="listeners", reverse=True)[:limit]

    def get_track_info(self, artist: str, title: str) -> dict | None:
        self._calls += 1
        track = self._lookup(artist, title)
        if not track:
            return None
        return {**self._brief(track), "playcount": int(track.get("listeners", 0)) * 8,
                "duration": 0, "tags": list(track.get("tags", []))}

    def get_similar(self, artist: str, title: str, limit: int = 50) -> list[dict]:
        self._calls += 1
        track = self._lookup(artist, title)
        if not track:
            return []
        result = []
        for item in track.get("similar", [])[:limit]:
            other = self._index.get(item["key"])
            if other:
                result.append({**self._brief(other), "match": float(item["match"])})
        return result

    def get_top_tags(self, artist: str, title: str, limit: int = 10) -> list[str]:
        self._calls += 1
        track = self._lookup(artist, title)
        return list(track.get("tags", []))[:limit] if track else []

    def get_tag_top_tracks(self, tag: str, limit: int = 50) -> list[dict]:
        self._calls += 1
        needle = normalize_text(tag)
        hits = [self._brief(t) for t in self._tracks if needle in [normalize_text(x) for x in t.get("tags", [])]]
        return merge_sort(hits, key="listeners", reverse=True)[:limit]


class FakeMediaProvider(MediaProvider):
    """Media demo: memakai ``cover``/``preview`` dari dataset bila ada; selain itu placeholder."""

    name = "Deezer (demo)"
    is_demo = True

    def __init__(self, data_path: Path | str | None = None) -> None:
        self._index = {make_key(t["artist"], t["title"]): t
                       for t in load_demo_tracks(str(data_path or DEMO_TRACKS_PATH))}
        self._calls = 0

    @property
    def api_calls(self) -> int:
        return self._calls

    def find_track(self, artist: str, title: str) -> dict | None:
        self._calls += 1
        track = self._index.get(make_key(artist, title))
        if not track or not (track.get("cover") or track.get("preview")):
            return None
        return {"cover": track.get("cover"), "preview": track.get("preview"), "duration": 0, "link": ""}
