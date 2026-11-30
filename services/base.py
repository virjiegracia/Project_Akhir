"""Interface (ABC) untuk semua penyedia data. Core hanya bergantung pada kelas-kelas ini.

Bentuk data yang dikembalikan (semua berupa dict sederhana agar mudah di-cache):

- track ringkas  : {"title", "artist", "url", "listeners"?}
- similar        : {"title", "artist", "url", "match"}       (match 0–1)
- track info     : {"title", "artist", "url", "listeners", "playcount", "duration", "tags"}
- media          : {"cover", "preview", "duration", "link"}   atau None
- mood tags      : {"genres": [], "moods": [], "tempo": "slow|medium|fast", "lastfm_tags": []}
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class ProviderError(Exception):
    """Kesalahan umum dari penyedia data/API."""


class ProviderAuthError(ProviderError):
    """API key salah / ditolak / akun ditangguhkan."""


class ProviderQuotaError(ProviderError):
    """Batas kuota/rate limit terlampaui."""


class MusicDataProvider(ABC):
    """Sumber metadata musik (Last.fm atau data demo)."""

    name: str = "music"
    is_demo: bool = False

    @property
    @abstractmethod
    def api_calls(self) -> int:
        """Jumlah panggilan nyata (bukan dari cache) sejak objek dibuat."""

    @abstractmethod
    def search_track(self, query: str, limit: int = 10) -> list[dict]:
        """Cari lagu berdasarkan judul/artis."""

    @abstractmethod
    def search_artist(self, query: str, limit: int = 5) -> list[dict]:
        """Cari artis: [{"name", "listeners", "url"}]."""

    @abstractmethod
    def get_artist_top_tracks(self, artist: str, limit: int = 10) -> list[dict]:
        """Lagu terpopuler seorang artis: [{"title", "artist", "url", "listeners"}]."""

    @abstractmethod
    def get_track_info(self, artist: str, title: str) -> dict | None:
        """Metadata lagu, atau None bila tidak ditemukan."""

    @abstractmethod
    def get_similar(self, artist: str, title: str, limit: int = 50) -> list[dict]:
        """Lagu mirip beserta nilai ``match``."""

    @abstractmethod
    def get_top_tags(self, artist: str, title: str, limit: int = 10) -> list[str]:
        """Tag teratas sebuah lagu (huruf kecil)."""

    @abstractmethod
    def get_tag_top_tracks(self, tag: str, limit: int = 50) -> list[dict]:
        """Lagu teratas untuk sebuah tag."""


class MediaProvider(ABC):
    """Sumber sampul album & pratinjau audio (Deezer atau placeholder)."""

    name: str = "media"
    is_demo: bool = False

    @property
    @abstractmethod
    def api_calls(self) -> int:
        """Jumlah panggilan nyata."""

    @property
    def is_available(self) -> bool:
        return True

    @abstractmethod
    def find_track(self, artist: str, title: str) -> dict | None:
        """Cari media untuk lagu; None bila tidak ditemukan/gagal."""


class AIProvider(ABC):
    """Penyedia kecerdasan buatan (Gemini atau berbasis aturan)."""

    name: str = "ai"
    is_demo: bool = False

    @property
    @abstractmethod
    def api_calls(self) -> int:
        """Jumlah panggilan nyata."""

    @abstractmethod
    def mood_to_tags(self, description: str, favorites: list[dict]) -> dict:
        """Ubah deskripsi suasana menjadi tag terstruktur."""

    @abstractmethod
    def explain_recommendations(self, description: str, mood_tags: dict, favorites: list[dict],
                                songs: list[dict]) -> dict[str, str]:
        """Penjelasan per lagu (satu panggilan batch): {key: alasan}."""

    @abstractmethod
    def summarize_taste(self, favorites: list[dict], results: list[dict], mood_tags: dict) -> str:
        """Paragraf ringkasan profil selera (3–5 kalimat)."""
