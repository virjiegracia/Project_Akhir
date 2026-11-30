"""Session state & pembantu UI  -  OCEAN (branch feature/ui-laporan).

Semua nilai awal dibuat sekali di init_state(). Fungsi callback (add_favorite, remove_favorite, ...) dipanggil
Streamlit SEBELUM skrip dijalankan ulang, sehingga aman memodifikasi st.session_state di dalamnya.
"""
from __future__ import annotations

import logging

import streamlit as st

from core.caching import SongCache
from core.config import TOP_N_DEFAULT
from core.favorites import FavoriteList, SearchHistory
from services.factory import get_providers

log = logging.getLogger(__name__)


def init_state() -> None:
    ss = st.session_state
    if "providers" not in ss:
        try:
            ss.providers = get_providers()
        except Exception:
            log.exception("Provider gagal dibuat; beralih ke Mode Demo")
            ss.providers = get_providers(demo=True)
            ss.providers.notices.append("Konfigurasi API bermasalah, aplikasi berjalan di Mode Demo.")
    defaults = {
        "description": "", "top_n": TOP_N_DEFAULT, "favorites": FavoriteList(), "history": SearchHistory(),
        "search_results": [], "search_error": None, "last_query": "", "song_cache": SongCache(),
        "results": [], "meta": {}, "processed_upload": None, "csv_report": None, "_flash": None,
    }
    for key, value in defaults.items():
        if key not in ss:
            ss[key] = value


def reset_session() -> None:
    """Callback tombol 'Reset sesi': hapus semua state (provider dibaca ulang dari .env)."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def flash(message: str, level: str = "info") -> None:
    """Simpan pesan singkat untuk ditampilkan pada render berikutnya (level: info/success/warning/error)."""
    st.session_state["_flash"] = (message, level)


def show_flash() -> None:
    item = st.session_state.get("_flash")
    if item:
        message, level = item
        getattr(st, level, st.info)(message)
        st.session_state["_flash"] = None


def push_history(query: str) -> None:
    st.session_state.history.push(query)


def add_favorite(song: dict) -> None:
    ok, message = st.session_state.favorites.add(song)
    flash(message, "success" if ok else "warning")


def remove_favorite(index: int) -> None:
    st.session_state.favorites.remove(index)


def store_results(results: list[dict], meta: dict) -> None:
    st.session_state.results = results
    st.session_state.meta = meta
