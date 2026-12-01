"""Kontrak (interface) semua layanan eksternal. KERANGKA BERSAMA.

core/ hanya boleh bergantung pada kelas di file ini, bukan pada klien nyata. Karena itu pipeline yang sama bisa
dipakai oleh API asli, Mode Demo, dan unit test.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class ServiceError(Exception):
    """Galat layanan eksternal. Pesannya (Bahasa Indonesia) aman ditampilkan ke pengguna."""


class MusicDataProvider(ABC):
    """Sumber data lagu (Last.fm atau data demo). Semua metode mengembalikan list/dict kosong bila tidak ada data."""

    name: str = "music"
    is_demo: bool = False

    @abstractmethod
    def search_tracks(self, query: str, limit: int = 10) -> list[dict]:
        """Cari lagu. -> [{"title", "artist", "listeners"}]"""

    @abstractmethod
    def get_artist_top_tracks(self, artist: str, limit: int = 10) -> list[dict]:
        """Lagu terpopuler seorang artis. -> [{"title", "artist", "listeners"}]"""

    @abstractmethod
    def get_similar(self, title: str, artist: str, limit: int = 30) -> list[dict]:
        """Lagu mirip. -> [{"title", "artist", "match"}] dengan match 0..1"""

    @abstractmethod
    def get_top_tags(self, title: str, artist: str, limit: int = 8) -> list[str]:
        """Tag teratas sebuah lagu (huruf kecil)."""

    @abstractmethod
    def get_track_info(self, title: str, artist: str) -> dict:
        """-> {"title", "artist", "listeners": int, "tags": [str]} (dict kosong bila tidak ditemukan)"""

    @abstractmethod
    def get_tag_top_tracks(self, tag: str, limit: int = 20) -> list[dict]:
        """Lagu teratas untuk sebuah tag. -> [{"title", "artist"}]"""


class MediaProvider(ABC):
    """Sumber sampul & pratinjau audio (Deezer)."""

    name: str = "media"

    @abstractmethod
    def get_media(self, title: str, artist: str) -> dict | None:
        """-> {"cover_url", "preview_url", "duration"} atau None bila tidak ketemu."""


class AIProvider(ABC):
    """Layanan AI (Gemini atau AI berbasis aturan)."""

    name: str = "ai"

    @abstractmethod
    def mood_to_tags(self, description: str) -> dict:
        """Ubah deskripsi suasana menjadi tag Last.fm. -> {"tags": [str, ...]} (list kosong bila tidak dikenali)"""

    def explain(self, context: dict, songs: list[dict]) -> dict[str, dict]:
        """Tulis alasan 1-2 kalimat (Bahasa Indonesia) untuk tiap lagu rekomendasi, dalam SATU panggilan.

        context : {"description": str, "mood_tags": [str], "favorites": [judul favorit]}
        songs   : [{"key", "title", "artist", "tags", "similar_to", "shared_tags", "score"}]
        return  : {key_lagu: {"text": str, "source": "gemini" | "rule"}}   (lagu tanpa penjelasan boleh dilewati)

        Bukan metode abstrak: AI yang belum mendukung penjelasan cukup mengembalikan {}.
        """
        return {}
