"""TuneMatch - Hasil rekomendasi (Fitur 4)  -  OCEAN (branch feature/ui-laporan)."""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Rekomendasi - TuneMatch", layout="wide")

from ui import components, state  # noqa: E402
from ui.sidebar import render_sidebar  # noqa: E402

HOME_PAGE = "app.py"
SOURCE_LABEL = {"gemini": "Gemini", "rule": "berbasis aturan"}


def _reason_box(song: dict) -> None:
    """Kotak 'Penjelasan AI (sumber): ...' sesuai wireframe proposal. Dilewati bila lagu tidak punya penjelasan."""
    reason = song.get("reason")
    if reason:
        label = SOURCE_LABEL.get(song.get("reason_source"), "AI")
        st.info(f"**Penjelasan AI ({label}):** {reason}")


def _song_card(rank: int, song: dict) -> None:
    with st.container(border=True):
        c_cover, c_info, c_score = st.columns([1, 6, 2], vertical_alignment="center")
        with c_cover:
            components.cover(song.get("cover_url"))
        with c_info:
            st.markdown(f"**{rank}. {song['title']}**, {song['artist']}")
            if song.get("tags"):
                st.markdown(f"<div class='tm-tags'>{', '.join(song['tags'][:5])}</div>", unsafe_allow_html=True)
            _reason_box(song)
            if song.get("preview_url"):
                st.audio(song["preview_url"])
        with c_score:
            st.markdown(f"<div class='tm-score'>{song['score'] * 100:.1f}%<small>kemiripan</small></div>",
                        unsafe_allow_html=True)
        with st.expander("Rincian skor"):
            components.dataframe([
                {"Komponen": "Lagu mirip favorit (S_similar)", "Nilai": round(song["s_similar"], 3), "Bobot": 0.5},
                {"Komponen": "Kecocokan tag (S_tag, Jaccard)", "Nilai": round(song["s_tag"], 3), "Bobot": 0.3},
                {"Komponen": "Popularitas (S_pop)", "Nilai": round(song["s_pop"], 3), "Bobot": 0.2},
            ])
            if song.get("listeners"):
                st.caption(f"{song['listeners']:,} pendengar di Last.fm".replace(",", "."))


def main() -> None:
    state.init_state()
    components.inject_css()
    render_sidebar()
    state.show_flash()

    st.title("Hasil rekomendasi")
    ss = st.session_state
    if not ss.results:
        st.info("Belum ada hasil. Isi suasana atau lagu favorit di Beranda, lalu tekan Cari rekomendasi.")
        st.page_link(HOME_PAGE, label="Ke Beranda")
        return

    meta = ss.meta
    st.caption(f"{len(ss.results)} lagu dari {meta.get('n_candidates', '?')} kandidat, "
               f"{meta.get('elapsed', '?')} detik, {meta.get('api_calls', 0)} panggilan API baru.")
    if meta.get("mood_tags"):
        st.markdown("**Tag suasana:** " + ", ".join(meta["mood_tags"]))
    sources = {song.get("reason_source") for song in ss.results if song.get("reason")}
    if sources == {"rule"}:
        st.caption("Penjelasan dibuat oleh AI berbasis aturan (Gemini tidak aktif atau sedang gagal).")
    elif not sources:
        st.caption("Penjelasan AI tidak tersedia untuk hasil ini.")
    components.show_notices(meta.get("notices", []))
    for rank, song in enumerate(ss.results, start=1):
        _song_card(rank, song)
    st.page_link(HOME_PAGE, label="Kembali ke Beranda")



components.run_page(main)
