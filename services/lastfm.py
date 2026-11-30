<<<<<<< Updated upstream
"""Klien Last.fm API (https://www.last.fm/api).

Fitur: requests.Session, timeout 10 detik, User-Agent "TuneMatch/1.0", throttle ±5 req/detik,
retry dengan exponential backoff 3x (error jaringan, HTTP 5xx, kode Last.fm 29/11/16),
kode 6 (tidak ditemukan / parameter salah) -> hasil kosong, normalisasi dict-vs-list,
dan cache ``st.cache_data(ttl=3600)`` (lihat ``core.caching``).
"""
from __future__ import annotations

import hashlib
import threading
import time
from typing import Any

import requests

from core.caching import cache_data
from core.config import CACHE_TTL_SECONDS
from core.models import normalize_tags, normalize_text
from services.base import MusicDataProvider, ProviderAuthError, ProviderError, ProviderQuotaError

API_URL = "https://ws.audioscrobbler.com/2.0/"
USER_AGENT = "TuneMatch/1.0 (Praktikum ASD UKDW)"
TIMEOUT = 10
MAX_RETRIES = 3
MIN_INTERVAL = 0.2  # 5 permintaan per detik

RETRY_CODES = {11, 16, 29}          # service offline, temporary error, rate limit
NOT_FOUND_CODES = {6}               # invalid parameters / track not found
AUTH_CODES = {4, 9, 10, 14, 26}     # auth gagal, sesi, API key salah, key ditangguhkan

JUNK_TAGS = {"seen live", "favorites", "favourites", "favorite", "favourite", "favorite songs",
             "favourite songs", "my favorite", "love at first listen", "awesome", "beautiful",
             "amazing", "best", "cool", "good", "great", "loved", "spotify", "under 2000 listeners",
             "albums i own", "vinyl", "male vocalists", "female vocalists", "check out"}

_session_lock = threading.Lock()
_throttle_lock = threading.Lock()
_session: requests.Session | None = None
_last_request_at = 0.0


class LastFMError(ProviderError):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class LastFMAuthError(LastFMError, ProviderAuthError):
    pass


class LastFMQuotaError(LastFMError, ProviderQuotaError):
    pass


def _get_session() -> requests.Session:
    global _session
    with _session_lock:
        if _session is None:
            _session = requests.Session()
            _session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        return _session


def _throttle() -> None:
    global _last_request_at
    with _throttle_lock:
        wait = MIN_INTERVAL - (time.monotonic() - _last_request_at)
        if wait > 0:
            time.sleep(wait)
        _last_request_at = time.monotonic()


def as_list(value: Any) -> list:
    """Last.fm mengembalikan dict bila hasilnya 1 item dan list bila banyak - samakan jadi list."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    return [value]


def _to_int(value: Any) -> int:
=======
"""Klien Last.fm API  -  VIRJIE (branch feature/api-lastfm-deezer).

Mengimplementasikan MusicDataProvider memakai requests. Fitur penting:
- pembatas laju (maks. ~5 panggilan/detik sesuai aturan Last.fm),
- coba ulang 1x untuk galat sementara (HTTP 429/5xx, error Last.fm 8/11/16/29),
- semua galat diubah menjadi ServiceError berpesan Bahasa Indonesia,
- respons Last.fm yang berisi 1 item (dict, bukan list) ditangani oleh _as_list().
"""
from __future__ import annotations

import logging
import time

import requests

from services.base import MusicDataProvider, ServiceError

log = logging.getLogger(__name__)

BASE_URL = "https://ws.audioscrobbler.com/2.0/"
RETRY_CODES = {8, 11, 16, 29}  # operasi gagal, layanan offline, sementara tidak tersedia, batas laju


def _as_list(value) -> list:
    """Last.fm mengirim dict (bukan list) bila hanya ada 1 item, dan string kosong bila tidak ada."""
    if not value:
        return []
    return value if isinstance(value, list) else [value]


def _dig(data, *keys):
    """Telusuri dict bersarang dengan aman; berhenti (None) bila ada level yang bukan dict (mis. string kosong)."""
    for key in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def _to_int(value) -> int:
>>>>>>> Stashed changes
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


<<<<<<< Updated upstream
def _to_float(value: Any) -> float:
    try:
        return float(value)
=======
def _to_float(value) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
>>>>>>> Stashed changes
    except (TypeError, ValueError):
        return 0.0


<<<<<<< Updated upstream
def _artist_name(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or value.get("#text") or "")
    return str(value or "")


def clean_tags(tags: list[str], artist: str = "") -> list[str]:
    """Buang tag sampah (seen live, favorites, nama artis, angka tahun)."""
    artist_norm = normalize_text(artist)
    result = []
    for tag in normalize_tags(tags):
        if tag in JUNK_TAGS or tag == artist_norm or tag.isdigit() or len(tag) > 30:
            continue
        result.append(tag)
    return result


def raw_request(api_key: str, method: str, params: dict, stats: dict | None = None) -> dict:
    """Satu panggilan Last.fm dengan throttle + retry. Mengembalikan JSON dict.

    Raises:
        LastFMAuthError: key salah/ditangguhkan.
        LastFMError: gagal setelah retry habis.
        (kode 6 -> mengembalikan {} sehingga pemanggil menghasilkan list kosong)
    """
    if not api_key:
        raise LastFMAuthError("LASTFM_API_KEY belum diisi.", code=10)
    query = {"method": method, "api_key": api_key, "format": "json", **params}
    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        if attempt:
            time.sleep(0.5 * (2 ** (attempt - 1)))  # 0.5s, 1s, 2s
        _throttle()
        if stats is not None:
            stats["calls"] = stats.get("calls", 0) + 1
        try:
            response = _get_session().get(API_URL, params=query, timeout=TIMEOUT)
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_error = LastFMError(f"Gangguan jaringan ke Last.fm: {exc.__class__.__name__}")
            continue
        if response.status_code >= 500:
            last_error = LastFMError(f"Server Last.fm error (HTTP {response.status_code}).")
            continue
        try:
            data = response.json()
        except ValueError:
            last_error = LastFMError(f"Respons Last.fm bukan JSON (HTTP {response.status_code}).")
            continue
        if isinstance(data, dict) and "error" in data:
            code = _to_int(data.get("error"))
            message = str(data.get("message", ""))
            if code in NOT_FOUND_CODES:
                return {}
            if code in AUTH_CODES:
                raise LastFMAuthError(f"API key Last.fm ditolak (kode {code}): {message}", code=code)
            if code in RETRY_CODES:
                last_error = (LastFMQuotaError if code == 29 else LastFMError)(
                    f"Last.fm sementara tidak tersedia (kode {code}): {message}", code=code)
                continue
            raise LastFMError(f"Last.fm error kode {code}: {message}", code=code)
        if response.status_code >= 400:
            raise LastFMError(f"Last.fm HTTP {response.status_code}.")
        return data if isinstance(data, dict) else {}
    raise last_error or LastFMError("Last.fm gagal setelah beberapa percobaan.")


@cache_data(ttl=CACHE_TTL_SECONDS)
def cached_request(key_fingerprint: str, method: str, params: tuple,
                   _api_key: str = "", _stats: dict | None = None) -> dict:
    """Versi ter-cache. Argumen berawalan '_' tidak dijadikan kunci cache (nilai key tidak di-hash)."""
    return raw_request(_api_key, method, dict(params), _stats)
=======
def _artist_name(raw) -> str:
    """Nama artis bisa berupa string (track.search) atau dict {"name": ...} (endpoint lain)."""
    if isinstance(raw, dict):
        return str(raw.get("name", "")).strip()
    return str(raw or "").strip()
>>>>>>> Stashed changes


class LastFMClient(MusicDataProvider):
    name = "Last.fm"
    is_demo = False

<<<<<<< Updated upstream
    def __init__(self, api_key: str, use_cache: bool = True) -> None:
        self._api_key = api_key
        self._fingerprint = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]
        self._stats: dict = {"calls": 0}
        self._use_cache = use_cache

    def __repr__(self) -> str:  # jangan pernah tampilkan key
        return "LastFMClient(api_key=***)"

    @property
    def api_calls(self) -> int:
        return int(self._stats.get("calls", 0))

    def _call(self, method: str, **params: Any) -> dict:
        clean = tuple((k, str(v)) for k, v in params.items() if v is not None and v != "")
        if self._use_cache:
            return cached_request(self._fingerprint, method, clean, _api_key=self._api_key, _stats=self._stats)
        return raw_request(self._api_key, method, dict(clean), self._stats)

    # ------------------------------------------------------------------ #
    def search_track(self, query: str, limit: int = 10) -> list[dict]:
        if not str(query or "").strip():
            return []
        data = self._call("track.search", track=query.strip(), limit=limit)
        items = as_list(((data.get("results") or {}).get("trackmatches") or {}).get("track"))
        return [{"title": str(t.get("name", "")), "artist": _artist_name(t.get("artist")),
                 "url": str(t.get("url", "")), "listeners": _to_int(t.get("listeners"))}
                for t in items if t.get("name")][:limit]

    def search_artist(self, query: str, limit: int = 5) -> list[dict]:
        if not str(query or "").strip():
            return []
        data = self._call("artist.search", artist=query.strip(), limit=limit)
        items = as_list(((data.get("results") or {}).get("artistmatches") or {}).get("artist"))
        return [{"name": str(a.get("name", "")), "listeners": _to_int(a.get("listeners")),
                 "url": str(a.get("url", ""))} for a in items if a.get("name")][:limit]

    def get_artist_top_tracks(self, artist: str, limit: int = 10) -> list[dict]:
        data = self._call("artist.getTopTracks", artist=artist, limit=limit, autocorrect=1)
        items = as_list((data.get("toptracks") or {}).get("track")) if data else []
        return [{"title": str(t.get("name", "")), "artist": _artist_name(t.get("artist")) or artist,
                 "url": str(t.get("url", "")), "listeners": _to_int(t.get("listeners"))}
                for t in items if isinstance(t, dict) and t.get("name")][:limit]

    def get_track_info(self, artist: str, title: str) -> dict | None:
        data = self._call("track.getInfo", artist=artist, track=title, autocorrect=1)
        track = data.get("track") if data else None
        if not isinstance(track, dict) or not track.get("name"):
            return None
        canonical_artist = _artist_name(track.get("artist")) or artist
        tags = [t.get("name", "") for t in as_list((track.get("toptags") or {}).get("tag")) if isinstance(t, dict)]
        return {
            "title": str(track.get("name") or title),
            "artist": canonical_artist,
            "url": str(track.get("url", "")),
            "listeners": _to_int(track.get("listeners")),
            "playcount": _to_int(track.get("playcount")),
            "duration": _to_int(track.get("duration")) // 1000,
            "tags": clean_tags(tags, canonical_artist),
        }

    def get_similar(self, artist: str, title: str, limit: int = 50) -> list[dict]:
        data = self._call("track.getSimilar", artist=artist, track=title, limit=limit, autocorrect=1)
        items = as_list((data.get("similartracks") or {}).get("track")) if data else []
        result = []
        for item in items:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            result.append({"title": str(item["name"]), "artist": _artist_name(item.get("artist")),
                           "url": str(item.get("url", "")),
                           "match": max(0.0, min(1.0, _to_float(item.get("match"))))})
        return result[:limit]

    def get_top_tags(self, artist: str, title: str, limit: int = 10) -> list[str]:
        data = self._call("track.getTopTags", artist=artist, track=title, autocorrect=1)
        items = as_list((data.get("toptags") or {}).get("tag")) if data else []
        names = [t.get("name", "") for t in items if isinstance(t, dict) and _to_int(t.get("count", 1)) > 0]
        return clean_tags(names, artist)[:limit]

    def get_tag_top_tracks(self, tag: str, limit: int = 50) -> list[dict]:
        data = self._call("tag.getTopTracks", tag=tag, limit=limit)
        container = (data.get("tracks") or data.get("toptracks") or {}) if data else {}
        items = as_list(container.get("track"))
        return [{"title": str(t.get("name", "")), "artist": _artist_name(t.get("artist")),
                 "url": str(t.get("url", "")), "rank": _to_int((t.get("@attr") or {}).get("rank"))}
                for t in items if isinstance(t, dict) and t.get("name")][:limit]
=======
    def __init__(self, api_key: str, session: requests.Session | None = None, timeout: float = 10.0,
                 min_interval: float = 0.21, retry_wait: float = 1.5):
        if not api_key:
            raise ServiceError("API key Last.fm belum diisi.")
        self.api_key = api_key
        self.session = session or requests.Session()
        self.timeout = timeout
        self.min_interval = min_interval
        self.retry_wait = retry_wait
        self._last_call = 0.0

    # ------------------------------------------------------------- HTTP --- #
    def _throttle(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    def _call(self, method: str, **params) -> dict:
        """Satu panggilan API (dengan 1x coba ulang). Mengembalikan {} bila lagu/artis tidak ditemukan."""
        query = {"method": method, "api_key": self.api_key, "format": "json", **params}
        for attempt in (1, 2):
            self._throttle()
            try:
                resp = self.session.get(BASE_URL, params=query, timeout=self.timeout)
            except requests.Timeout as exc:
                if attempt == 2:
                    raise ServiceError("Last.fm tidak merespons (timeout). Coba lagi sebentar lagi.") from exc
                time.sleep(self.retry_wait)
                continue
            except requests.RequestException as exc:
                raise ServiceError("Tidak dapat terhubung ke Last.fm. Periksa koneksi internet.") from exc

            if resp.status_code in (429, 500, 502, 503, 504) and attempt == 1:
                time.sleep(self.retry_wait)
                continue
            try:
                data = resp.json()
            except ValueError as exc:
                raise ServiceError(f"Respons Last.fm tidak dapat dibaca (HTTP {resp.status_code}).") from exc

            if not isinstance(data, dict):
                raise ServiceError("Respons Last.fm tidak sesuai format yang diharapkan.")
            code = data.get("error")
            if code is None:
                if resp.status_code >= 400:
                    raise ServiceError(f"Last.fm menolak permintaan (HTTP {resp.status_code}).")
                return data
            code = _to_int(code)
            if code in RETRY_CODES and attempt == 1:
                time.sleep(self.retry_wait)
                continue
            if code == 6:  # parameter tidak valid / lagu atau artis tidak ditemukan
                return {}
            if code in (10, 26):
                raise ServiceError("API key Last.fm tidak valid atau ditangguhkan.")
            if code == 29:
                raise ServiceError("Batas permintaan Last.fm tercapai. Tunggu sebentar lalu coba lagi.")
            raise ServiceError(f"Last.fm mengembalikan galat {code}: {data.get('message', 'tidak diketahui')}")
        return {}  # tidak tercapai, untuk kelengkapan

    # ---------------------------------------------------------- endpoint --- #
    def search_tracks(self, query: str, limit: int = 10) -> list[dict]:
        data = self._call("track.search", track=query, limit=limit)
        items = _as_list(_dig(data, "results", "trackmatches", "track"))
        return [{"title": t.get("name", "").strip(), "artist": _artist_name(t.get("artist")),
                 "listeners": _to_int(t.get("listeners"))}
                for t in items if t.get("name") and _artist_name(t.get("artist"))]

    def get_artist_top_tracks(self, artist: str, limit: int = 10) -> list[dict]:
        data = self._call("artist.getTopTracks", artist=artist, limit=limit, autocorrect=1)
        items = _as_list(_dig(data, "toptracks", "track"))
        return [{"title": t.get("name", "").strip(), "artist": _artist_name(t.get("artist")) or artist,
                 "listeners": _to_int(t.get("listeners"))} for t in items if t.get("name")]

    def get_similar(self, title: str, artist: str, limit: int = 30) -> list[dict]:
        data = self._call("track.getSimilar", track=title, artist=artist, limit=limit, autocorrect=1)
        items = _as_list(_dig(data, "similartracks", "track"))
        return [{"title": t.get("name", "").strip(), "artist": _artist_name(t.get("artist")),
                 "match": _to_float(t.get("match"))}
                for t in items if t.get("name") and _artist_name(t.get("artist"))]

    def get_top_tags(self, title: str, artist: str, limit: int = 8) -> list[str]:
        data = self._call("track.getTopTags", track=title, artist=artist, autocorrect=1)
        items = _as_list(_dig(data, "toptags", "tag"))
        tags = [str(t.get("name", "")).strip().lower() for t in items if t.get("name")]
        return tags[:limit]

    def get_track_info(self, title: str, artist: str) -> dict:
        data = self._call("track.getInfo", track=title, artist=artist, autocorrect=1)
        track = data.get("track")
        if not track:
            return {}
        tags = [str(t.get("name", "")).strip().lower() for t in _as_list(_dig(track, "toptags", "tag"))]
        return {"title": track.get("name", title).strip(), "artist": _artist_name(track.get("artist")) or artist,
                "listeners": _to_int(track.get("listeners")), "tags": [t for t in tags if t]}

    def get_tag_top_tracks(self, tag: str, limit: int = 20) -> list[dict]:
        data = self._call("tag.getTopTracks", tag=tag, limit=limit)
        items = _as_list(_dig(data, "tracks", "track"))
        return [{"title": t.get("name", "").strip(), "artist": _artist_name(t.get("artist"))}
                for t in items if t.get("name") and _artist_name(t.get("artist"))]
>>>>>>> Stashed changes
