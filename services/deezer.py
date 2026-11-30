<<<<<<< Updated upstream
"""Klien Deezer Search API (tanpa key) untuk sampul album & pratinjau 30 detik.

Endpoint: ``https://api.deezer.com/search?q=artist:"A" track:"T"``.
Semua kegagalan -> ``None`` (UI menampilkan placeholder). Setelah 2 kegagalan jaringan
beruntun klien menonaktifkan diri untuk sesi itu agar aplikasi tidak lambat saat offline.
"""
from __future__ import annotations

import threading
import time

import requests

from core.caching import cache_data
from core.config import CACHE_TTL_SECONDS
from core.models import normalize_text
from services.base import MediaProvider

SEARCH_URL = "https://api.deezer.com/search"
TIMEOUT = 6
MIN_INTERVAL = 0.12  # batas Deezer 50 req / 5 detik
USER_AGENT = "TuneMatch/1.0 (Praktikum ASD UKDW)"

_lock = threading.Lock()
_last_at = 0.0
_session: requests.Session | None = None


class DeezerNetworkError(Exception):
    pass


def _session_get() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": USER_AGENT})
    return _session


def _throttle() -> None:
    global _last_at
    with _lock:
        wait = MIN_INTERVAL - (time.monotonic() - _last_at)
        if wait > 0:
            time.sleep(wait)
        _last_at = time.monotonic()


def raw_search(query: str, stats: dict | None = None) -> list[dict]:
    """Panggil Deezer; kembalikan list item (bisa kosong). Raise DeezerNetworkError bila jaringan gagal."""
    for attempt in range(2):
        _throttle()
        if stats is not None:
            stats["calls"] = stats.get("calls", 0) + 1
        try:
            response = _session_get().get(SEARCH_URL, params={"q": query, "limit": 5}, timeout=TIMEOUT)
        except (requests.ConnectionError, requests.Timeout) as exc:
            if attempt == 1:
                raise DeezerNetworkError(str(exc.__class__.__name__)) from exc
            continue
        if response.status_code >= 500:
            continue
        try:
            data = response.json()
        except ValueError:
            return []
        if isinstance(data, dict) and data.get("error"):
            error = data["error"]
            if isinstance(error, dict) and error.get("code") == 4 and attempt == 0:  # quota
                time.sleep(1.0)
                continue
            return []
        items = data.get("data") if isinstance(data, dict) else None
        return items if isinstance(items, list) else []
    return []


@cache_data(ttl=CACHE_TTL_SECONDS)
def cached_search(query: str, _stats: dict | None = None) -> list[dict]:
    return raw_search(query, _stats)


def _clean_for_query(text: str) -> str:
    return " ".join(str(text or "").replace('"', " ").split())


def _pick_best(items: list[dict], artist: str, title: str) -> dict | None:
    if not items:
        return None
    artist_n, title_n = normalize_text(artist), normalize_text(title)
    for item in items:
        item_artist = normalize_text((item.get("artist") or {}).get("name"))
        item_title = normalize_text(item.get("title"))
        if artist_n and artist_n in item_artist and title_n and title_n[:12] in item_title:
            return item
    for item in items:
        if artist_n and artist_n in normalize_text((item.get("artist") or {}).get("name")):
            return item
    return items[0]
=======
"""Klien Deezer API (tanpa API key)  -  VIRJIE (branch feature/api-lastfm-deezer).

Dipakai untuk sampul album, pratinjau audio 30 detik, dan durasi. Deezer hanya pelengkap tampilan, jadi semua
galat DIABAIKAN: get_media() mengembalikan None dan UI memakai sampul placeholder.
"""
from __future__ import annotations

import logging

import requests

from services.base import MediaProvider

log = logging.getLogger(__name__)
SEARCH_URL = "https://api.deezer.com/search"
>>>>>>> Stashed changes


class DeezerClient(MediaProvider):
    name = "Deezer"
<<<<<<< Updated upstream
    is_demo = False

    def __init__(self, use_cache: bool = True, max_network_failures: int = 2) -> None:
        self._stats: dict = {"calls": 0}
        self._use_cache = use_cache
        self._failures = 0
        self._max_failures = max_network_failures
        self.disabled_reason: str | None = None

    @property
    def api_calls(self) -> int:
        return int(self._stats.get("calls", 0))

    @property
    def is_available(self) -> bool:
        return self.disabled_reason is None

    def _search(self, query: str) -> list[dict]:
        if self._use_cache:
            return cached_search(query, _stats=self._stats)
        return raw_search(query, self._stats)

    def find_track(self, artist: str, title: str) -> dict | None:
        if not self.is_available:
            return None
        a, t = _clean_for_query(artist), _clean_for_query(title)
        if not t:
            return None
        try:
            items = self._search(f'artist:"{a}" track:"{t}"')
            if not items:
                items = self._search(f"{a} {t}".strip())
            self._failures = 0
        except DeezerNetworkError as exc:
            self._failures += 1
            if self._failures >= self._max_failures:
                self.disabled_reason = f"Deezer tidak dapat dihubungi ({exc})."
            return None
        except Exception:
            return None
        best = _pick_best(items, artist, title)
        if not best:
            return None
        album = best.get("album") or {}
        return {
            "cover": album.get("cover_medium") or album.get("cover") or None,
            "preview": best.get("preview") or None,
            "duration": int(best.get("duration") or 0),
            "link": best.get("link") or "",
        }
=======

    def __init__(self, session: requests.Session | None = None, timeout: float = 8.0):
        self.session = session or requests.Session()
        self.timeout = timeout

    def get_media(self, title: str, artist: str) -> dict | None:
        # Query terstruktur Deezer: artist:"..." track:"..."  (tanda kutip ganda di dalam nilai dibuang)
        q = f'artist:"{artist.replace(chr(34), "")}" track:"{title.replace(chr(34), "")}"'
        try:
            resp = self.session.get(SEARCH_URL, params={"q": q, "limit": 1}, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            log.warning("Deezer gagal untuk %s - %s: %s", artist, title, exc)
            return None
        items = data.get("data") if isinstance(data, dict) else None  # galat kuota: {"error": {...}}
        if not items:
            return None
        track = items[0]
        album = track.get("album") or {}
        cover = album.get("cover_medium") or album.get("cover") or ""
        preview = track.get("preview") or ""
        if not cover and not preview:
            return None
        return {"cover_url": cover, "preview_url": preview, "duration": int(track.get("duration") or 0)}
>>>>>>> Stashed changes
