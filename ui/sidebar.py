"""Sidebar untuk semua halaman: navigasi, status sumber data, panduan API key, statistik cache, reset sesi."""
from __future__ import annotations

import streamlit as st

from ui import state

PAGES = (
    ("app.py", "Beranda"),
    ("pages/1_Rekomendasi.py", "Rekomendasi"),
    ("pages/2_Playlist.py", "Playlist"),
    ("pages/3_Dashboard.py", "Dashboard"),
)
SERVICE_NAMES = (("lastfm", "Last.fm"), ("gemini", "Gemini"), ("deezer", "Deezer"))
STATUS_TEXT = {"api": "API asli", "demo": "demo", "fallback": "gagal, pakai cadangan"}


def render_sidebar() -> None:
    ss = st.session_state
    providers = ss.providers
    status = providers.status()
    with st.sidebar:
        for path, label in PAGES:
            st.page_link(path, label=label)
        st.divider()

        st.markdown("**Sumber data**")
        for key, name in SERVICE_NAMES:
            st.markdown(f"{name}: {STATUS_TEXT.get(status.get(key, 'demo'), 'demo')}")

        if set(status.values()) != {"api"}:
            with st.expander("Cara pakai API asli"):
                st.markdown(
                    "1. Salin `.env.example` menjadi `.env`.\n"
                    "2. Isi `LASTFM_API_KEY` dan `GEMINI_API_KEY`.\n"
                    "3. Pastikan `TUNEMATCH_DEMO=0`.\n"
                    "4. Cek dengan `python scripts/check_api.py`.\n"
                    "5. Jalankan ulang aplikasi atau tekan Reset sesi.\n\n"
                    "Deezer tidak perlu key.")

        st.divider()
        stats = ss.song_cache.stats()
        st.caption(f"Cache: {stats['hits']} hit, {stats['misses']} miss, {stats['size']} entri "
                   f"({stats['hit_rate'] * 100:.0f}%)")
        st.caption(f"Panggilan API sesi ini: {providers.total_api_calls()}")
        st.caption(f"Favorit {len(ss.favorites)}, Playlist {len(ss.playlist)}, Antrean {ss.player.queue.size()}")
        if st.button("Reset sesi", key="btn_reset", help="Hapus favorit, hasil, playlist, dan cache sesi."):
            state.reset_session()
            st.rerun()
