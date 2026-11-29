"""Halaman hasil rekomendasi: tag mood, metrik proses, filter/urutkan/cari, kartu lagu atau tabel."""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Rekomendasi, TuneMatch", layout="wide")

from core.browse import SEARCH_MODES, SORT_OPTIONS, browse, collect_tags  # noqa: E402
from ui import components, state  # noqa: E402
from ui.sidebar import render_sidebar  # noqa: E402


def _table_rows(items: list[dict]) -> list[dict]:
    return [{
        "Rank": s.get("rank"), "Judul": s.get("title"), "Artis": s.get("artist"),
        "Tag": ", ".join(s.get("tags", [])[:5]), "Listeners": s.get("listeners", 0),
        "S_similar": round(float(s.get("s_similar", 0)) * 100, 1), "S_tag": round(float(s.get("s_tag", 0)) * 100, 1),
        "S_pop": round(float(s.get("s_pop", 0)) * 100, 1), "Skor (%)": round(float(s.get("score", 0)) * 100, 1),
        "Penjelasan": s.get("reason", ""), "Last.fm": s.get("url", ""),
    } for s in items]


def main() -> None:
    state.init_state()
    components.inject_css()
    render_sidebar()
    state.show_flash()
    ss = st.session_state

    st.title("Rekomendasi")
    results, meta = ss.results, ss.meta
    if not results:
        components.empty_state("Belum ada hasil. Isi suasana atau lagu favorit di Beranda dulu.")
        return

    mood = meta.get("mood_tags", {})
    st.markdown(f"**Suasana:** {meta.get('description') or 'tidak diisi, berdasarkan lagu favorit'}")
    components.tag_badges(mood.get("lastfm_tags", []), kind="mood")
    tempo = {"slow": "pelan", "medium": "sedang", "fast": "cepat"}.get(mood.get("tempo", ""), "-")
    st.caption(f"Tempo {tempo}, tag dari {mood.get('source', '-')}"
               + (f", artis acuan: {', '.join(mood['artists'])}" if mood.get("artists") else ""))

    c = st.columns(5)
    c[0].metric("Kandidat unik", meta.get("n_candidates", 0))
    c[1].metric("Diperkaya", meta.get("n_enriched", 0))
    c[2].metric("Panggilan API", meta.get("api_calls", 0))
    c[3].metric("Cache hit", meta.get("cache_hits", 0))
    c[4].metric("Waktu", f"{meta.get('elapsed', 0)} s")
    components.show_notices(meta.get("notices", []))

    st.divider()
    f1, f2, f3 = st.columns([3, 2, 2])
    selected_tags = f1.multiselect("Filter tag", options=collect_tags(results, 25), key="rec_tags")
    sort_label = f2.selectbox("Urutkan", list(SORT_OPTIONS), key="rec_sort")
    order = f3.radio("Arah", ["Turun", "Naik"], horizontal=True, key="rec_order")
    s1, s2, s3 = st.columns([3, 2, 2], vertical_alignment="bottom")
    query = s1.text_input("Cari judul", key="rec_query")
    mode = s2.radio("Cocokkan", SEARCH_MODES, horizontal=True, key="rec_mode")
    as_table = s3.toggle("Tabel", key="rec_table")

    items = browse(results, tags=selected_tags, sort_label=sort_label, descending=(order == "Turun"),
                   query=query, mode=mode)
    st.caption(f"{len(items)} dari {len(results)} lagu")
    if not items:
        st.warning("Tidak ada lagu yang cocok.")
        return
    if as_table:
        components.dataframe(_table_rows(items), column_config={
            "Last.fm": st.column_config.LinkColumn("Last.fm", display_text="buka"),
            "Skor (%)": st.column_config.ProgressColumn("Skor (%)", min_value=0, max_value=100, format="%.1f"),
        })
    else:
        for song in items:
            components.song_card(song, prefix="rec")


components.run_page(main)
