"""TuneMatch - Beranda: input suasana, lagu favorit (cari/manual/CSV), dan tombol rekomendasi.

Jalankan:  streamlit run app.py
"""
from __future__ import annotations

import logging

import streamlit as st

st.set_page_config(page_title="TuneMatch", layout="wide")

from core.config import APP_TAGLINE, MAX_FAVORITES, SAMPLE_CSV_PATH, TOP_N_MAX, TOP_N_MIN  # noqa: E402
from core.recommender import RecommendationError, Recommender  # noqa: E402
from core.search import search_songs  # noqa: E402
from core.validators import ValidationError, parse_favorites_csv, validate_song  # noqa: E402
from ui import components, state  # noqa: E402
from ui.sidebar import render_sidebar  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("tunematch")
REC_PAGE = "pages/1_Rekomendasi.py"


# ---------------------------------------------------------------- callback --- #
def _sync_description() -> None:
    st.session_state.description = st.session_state.get("_desc_widget", "")


def _sync_top_n() -> None:
    st.session_state.top_n = int(st.session_state.get("_topn_widget", st.session_state.top_n))


def _run_search(query: str) -> None:
    results, error = search_songs(st.session_state.providers, query)
    st.session_state.search_results = results
    st.session_state.search_error = error
    st.session_state.last_query = query
    state.push_history(query)


def _submit_search() -> None:
    _run_search(st.session_state.get("_search_widget", ""))


def _add_manual() -> None:
    title = st.session_state.get("_manual_title", "")
    artist = st.session_state.get("_manual_artist", "")
    try:
        title, artist = validate_song(title, artist)
    except ValidationError as exc:
        state.flash(str(exc), "warning")
        return
    state.add_favorite({"title": title, "artist": artist, "source": "manual"})
    st.session_state["_manual_title"] = ""
    st.session_state["_manual_artist"] = ""


# ---------------------------------------------------------------- bagian --- #
def _section_mood() -> None:
    st.subheader("Suasana")
    # Isi ulang nilai widget hanya bila key-nya hilang (Streamlit menghapusnya saat pindah halaman).
    if "_desc_widget" not in st.session_state:
        st.session_state["_desc_widget"] = st.session_state.description
    st.text_area(
        "Lagi ngapain, atau lagi pengin suasana seperti apa?", key="_desc_widget", on_change=_sync_description,
        height=100, max_chars=500, placeholder="mis. lagu untuk belajar malam hari yang tenang",
        help="Boleh dikosongkan kalau sudah ada lagu favorit.")


def _section_top_n() -> None:
    st.subheader("Jumlah rekomendasi")
    if "_topn_widget" not in st.session_state:
        st.session_state["_topn_widget"] = st.session_state.top_n
    st.slider("Top-N", min_value=TOP_N_MIN, max_value=TOP_N_MAX, key="_topn_widget", on_change=_sync_top_n,
              label_visibility="collapsed")


def _section_search() -> None:
    ss = st.session_state
    with st.form("search_form", clear_on_submit=False, border=False):
        c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
        c1.text_input("Cari lagu atau artis", key="_search_widget", placeholder="mis. Bon Iver Holocene")
        c2.form_submit_button("Cari", on_click=_submit_search)
    if not ss.history.is_empty():
        hist = ss.history.to_list()
        st.caption("Pencarian terakhir")
        cols = st.columns(len(hist))
        for i, (col, query) in enumerate(zip(cols, hist)):
            col.button(query, key=f"hist_{i}_{query}", on_click=_run_search, args=(query,))
    if ss.search_error:
        st.warning(ss.search_error)
    for i, song in enumerate(ss.search_results):
        c1, c2 = st.columns([5, 1], vertical_alignment="center")
        listeners = f" ({song['listeners']:,} listeners)".replace(",", ".") if song.get("listeners") else ""
        c1.markdown(f"**{song['title']}**, {song['artist']}{listeners}")
        c2.button("Tambah", key=f"add_{i}_{song['key']}", on_click=state.add_favorite, args=(song,))


def _section_manual() -> None:
    with st.expander("Tambah manual"):
        c1, c2, c3 = st.columns([3, 3, 1], vertical_alignment="bottom")
        c1.text_input("Judul", key="_manual_title")
        c2.text_input("Artis", key="_manual_artist")
        c3.button("Tambah", key="manual_add", on_click=_add_manual)


def _section_csv() -> None:
    ss = st.session_state
    with st.expander("Unggah CSV"):
        st.caption(f"Kolom `judul,artis` atau `title,artist`, maksimal {MAX_FAVORITES} lagu.")
        st.download_button("Unduh contoh CSV", data=SAMPLE_CSV_PATH.read_bytes(),
                           file_name="contoh_favorit_tunematch.csv", mime="text/csv")
        uploaded = st.file_uploader("File CSV", type=["csv"], key="csv_upload")
        if uploaded is not None:
            signature = (uploaded.name, uploaded.size, getattr(uploaded, "file_id", ""))
            if signature != ss.processed_upload:
                result = parse_favorites_csv(uploaded.getvalue(), existing_keys=ss.favorites.keys())
                added = 0
                for song in result.valid:
                    ok, _ = ss.favorites.add(song)
                    added += int(ok)
                ss.csv_report = {"added": added, "rejected": result.rejected, "error": result.error,
                                 "name": uploaded.name}
                ss.processed_upload = signature
        report = ss.csv_report
        if report:
            if report["error"]:
                st.error(f"{report['name']}: {report['error']}")
            else:
                st.success(f"{report['added']} lagu dari {report['name']} ditambahkan.")
            if report["rejected"]:
                st.warning(f"{len(report['rejected'])} baris ditolak:")
                components.dataframe([{"Baris": r["row"], "Alasan": r["reason"], "Isi": r["raw"]}
                                      for r in report["rejected"]])


def _section_favorites() -> None:
    favorites = st.session_state.favorites
    st.markdown(f"**Daftar favorit ({len(favorites)}/{MAX_FAVORITES})**")
    if not len(favorites):
        st.caption("Belum ada. Cari lagu, tambah manual, atau unggah CSV.")
        return
    for i, song in enumerate(favorites.items):
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        c1.markdown(f"{i + 1}. **{song['title']}**, {song['artist']}")
        c2.button("Hapus", key=f"del_fav_{song['key']}", on_click=state.remove_favorite, args=(i,))


def _run_recommendation() -> None:
    ss = st.session_state
    recommender = Recommender(ss.providers, cache=ss.song_cache)
    with st.status("Mencari rekomendasi...", expanded=True) as status:
        bar = st.progress(0.0, text="Mulai...")
        try:
            results, meta = recommender.recommend(ss.description, favorites=ss.favorites.items, top_n=ss.top_n,
                                                  progress_cb=lambda f, t: bar.progress(f, text=t))
        except ValidationError as exc:
            status.update(label="Input belum lengkap", state="error")
            st.warning(str(exc))
            return
        except RecommendationError as exc:
            status.update(label="Belum ada rekomendasi", state="error")
            st.warning(str(exc))
            return
        except Exception:
            log.exception("Pipeline rekomendasi gagal")
            status.update(label="Gagal", state="error")
            st.error("Terjadi kesalahan saat mencari rekomendasi. Coba lagi sebentar lagi.")
            return
        status.update(label=f"{len(results)} lagu ditemukan ({meta['elapsed']} detik)", state="complete")
    state.store_results(results, meta)
    st.switch_page(REC_PAGE)


def main() -> None:
    state.init_state()
    components.inject_css()
    render_sidebar()
    state.show_flash()

    st.title("TuneMatch")
    st.caption(APP_TAGLINE)
    components.show_notices(st.session_state.providers.drain_notices())

    left, right = st.columns([1, 1], gap="large")
    with left:
        _section_mood()
        _section_top_n()
        if st.button("Cari rekomendasi", key="btn_recommend", type="primary"):
            _run_recommendation()
        if st.session_state.results:
            st.page_link(REC_PAGE, label="Lihat hasil terakhir")
    with right:
        st.subheader("Lagu favorit")
        _section_search()
        _section_manual()
        _section_csv()
        _section_favorites()


components.run_page(main)
