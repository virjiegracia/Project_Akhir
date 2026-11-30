"""Pencarian lagu & artis (Fitur 3)  -  VIRJIE (branch feature/api-lastfm-deezer).

search_songs() dipanggil UI. Fungsi ini TIDAK melempar galat: hasilnya selalu (list_lagu, pesan_galat_atau_None).
Struktur data: list untuk hasil, set untuk membuang duplikat (kunci 'artis | judul').
"""
from __future__ import annotations

import logging

from core.config import MAX_TEXT_LEN, MIN_QUERY_LEN, SEARCH_LIMIT
from core.models import make_song, normalize_text
from services.base import ServiceError

log = logging.getLogger(__name__)


def search_songs(providers, query: str) -> tuple[list[dict], str | None]:
    """Cari lagu. Bila kata kunci persis sama dengan nama artis, lagu terpopuler artis itu ditampilkan lebih dulu."""
    query = " ".join(str(query or "").split())
    if len(query) < MIN_QUERY_LEN:
        return [], f"Ketik minimal {MIN_QUERY_LEN} karakter untuk mencari."
    if len(query) > MAX_TEXT_LEN:
        return [], f"Kata kunci terlalu panjang (maksimal {MAX_TEXT_LEN} karakter)."

    music = providers.music
    try:
        artist_hits = [s for s in music.get_artist_top_tracks(query, limit=SEARCH_LIMIT)
                       if normalize_text(s.get("artist")) == normalize_text(query)]
        title_hits = music.search_tracks(query, limit=SEARCH_LIMIT)
    except ServiceError as exc:
        return [], str(exc)
    except Exception:  # galat tak terduga tidak boleh merusak halaman
        log.exception("Pencarian gagal")
        return [], "Pencarian gagal karena kesalahan tak terduga. Coba lagi."

    seen: set[str] = set()
    results: list[dict] = []
    for raw in artist_hits + title_hits:  # artis dulu, lalu hasil pencarian judul
        title, artist = str(raw.get("title", "")).strip(), str(raw.get("artist", "")).strip()
        if not title or not artist:
            continue
        song = make_song(title, artist, listeners=int(raw.get("listeners") or 0), source="search")
        if song["key"] in seen:
            continue
        seen.add(song["key"])
        results.append(song)
        if len(results) >= SEARCH_LIMIT:
            break

    if results:
        return results, None
    if getattr(music, "is_demo", False):
        return [], (f"Tidak ada hasil untuk '{query}'. Mode Demo hanya berisi sejumlah kecil lagu contoh; "
                    "isi API key Last.fm di .env untuk mencari seluruh katalog.")
    return [], f"Tidak ada hasil untuk '{query}'. Coba judul atau nama artis lain."
