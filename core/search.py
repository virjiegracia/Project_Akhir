"""Pencarian lagu/artis lewat penyedia aktif, dengan pesan error yang ramah pengguna."""
from __future__ import annotations

import logging
from typing import Any

from core.models import make_key, normalize_text
from services.base import ProviderAuthError, ProviderError

log = logging.getLogger("tunematch")


def search_songs(providers: Any, query: str, limit: int = 10) -> tuple[list[dict], str | None]:
    """Cari lagu; bila hasil lagu kosong, coba cari artis lalu tampilkan lagu teratas dari tag artis.

    Returns:
        (hasil, pesan_error). Hasil berupa list dict {title, artist, listeners, url, key}.
    """
    query = " ".join(str(query or "").split())
    if len(query) < 2:
        return [], "Ketik minimal 2 karakter untuk mencari."
    music = providers.music
    try:
        # track.search hanya mencocokkan JUDUL, jadi nama artis ("Tulus") memberi lagu berjudul "Tulus".
        # Bila query = nama artis, tampilkan dulu lagu terpopuler artis itu.
        artists = music.search_artist(query, limit=1)
        is_artist = bool(artists) and normalize_text(artists[0]["name"]) == normalize_text(query)
        tracks = music.get_artist_top_tracks(artists[0]["name"], limit=limit) if is_artist else []
        tracks += music.search_track(query, limit=limit)
        if not tracks and artists:
            tracks = music.get_artist_top_tracks(artists[0]["name"], limit=limit)
    except ProviderAuthError:
        return [], f"API key {music.name} ditolak. Periksa file .env."
    except ProviderError as exc:
        return [], f"Pencarian gagal: {exc}"
    except Exception:
        log.exception("Pencarian gagal")
        return [], "Pencarian gagal karena kesalahan tak terduga. Coba lagi."
    results = []
    seen: set[str] = set()
    for track in tracks:
        key = make_key(track.get("artist"), track.get("title"))
        if key in seen or not track.get("title"):
            continue
        seen.add(key)
        results.append({**track, "key": key})
    if not results:
        if music.is_demo:
            return [], (f"Tidak ada hasil untuk {query}. Mode Demo hanya berisi 80 lagu contoh; "
                        "isi LASTFM_API_KEY di .env lalu jalankan ulang aplikasi untuk mencari semua lagu/artis.")
        return [], f"Tidak ada hasil untuk {query}."
    return results, None
