"""Model data & utilitas kecil yang dipakai semua lapisan (KERANGKA BERSAMA).

Format lagu (dict) di seluruh aplikasi:
    {"key": "artis | judul", "title": ..., "artist": ..., "listeners": int, "tags": [..], ...}
"""
from __future__ import annotations

import re
import unicodedata


class ValidationError(ValueError):
    """Input pengguna tidak valid. Pesannya aman ditampilkan langsung ke pengguna."""


def normalize_text(text: str) -> str:
    """Huruf kecil, spasi dirapikan, Unicode dinormalkan (NFKC)."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"\s+", " ", text).strip().casefold()


def make_key(title: str, artist: str) -> str:
    """Kunci unik lagu untuk dictionary/set: 'artis | judul' ternormalisasi."""
    return f"{normalize_text(artist)} | {normalize_text(title)}"


def make_song(title: str, artist: str, **extra) -> dict:
    """Buat dict lagu standar (key dihitung otomatis)."""
    song = {"key": make_key(title, artist), "title": str(title).strip(), "artist": str(artist).strip()}
    song.update(extra)
    return song
