"""Komponen tampilan yang dipakai ulang di semua halaman."""
from __future__ import annotations

import html
import logging
from typing import Callable

import streamlit as st

from ui import state

log = logging.getLogger("tunematch")
HOME_PAGE = "app.py"

CSS = """
<style>
.tm-badge{display:inline-block;padding:1px 8px;margin:2px 4px 2px 0;border-radius:4px;
  background:rgba(128,128,128,.12);font-size:.8rem}
.tm-badge.mood{background:rgba(37,125,224,.12)}
.tm-cover{width:110px;height:110px;border-radius:6px;background:rgba(128,128,128,.15);
  display:flex;align-items:center;justify-content:center;font-size:.75rem;opacity:.6}
.tm-title{font-size:1.05rem;font-weight:600;margin:0}
.tm-artist{opacity:.7;margin:0 0 4px 0}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def run_page(main: Callable[[], None]) -> None:
    """Jalankan isi halaman; error tak terduga tampil sebagai pesan singkat, tanpa stack trace."""
    try:
        main()
    except Exception:  # st.stop/st.rerun/switch_page bukan turunan Exception, jadi tetap jalan
        log.exception("Error pada halaman")
        st.error("Terjadi kesalahan. Muat ulang halaman atau tekan Reset sesi di sidebar.")


def plotly(fig) -> None:
    try:
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
    except TypeError:
        st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False})


def dataframe(df, **kwargs) -> None:
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kwargs)
    except TypeError:
        st.dataframe(df, use_container_width=True, hide_index=True, **kwargs)


def tag_badges(tags: list[str], kind: str = "") -> None:
    if not tags:
        return
    spans = "".join(f'<span class="tm-badge {kind}">{html.escape(str(t))}</span>' for t in tags)
    st.markdown(spans, unsafe_allow_html=True)


def show_notices(notices: list[str]) -> None:
    for notice in notices or []:
        st.info(notice)


def empty_state(message: str) -> None:
    st.info(message)
    st.page_link(HOME_PAGE, label="Kembali ke Beranda")


def cover(song: dict) -> None:
    if song.get("cover"):
        st.image(song["cover"], width=110)
    else:
        st.markdown('<div class="tm-cover">tanpa sampul</div>', unsafe_allow_html=True)


def score_breakdown(song: dict) -> None:
    rows = [("Kemiripan dengan favorit (bobot 0.5)", song.get("s_similar", 0)),
            ("Kecocokan tag (bobot 0.3)", song.get("s_tag", 0)),
            ("Popularitas (bobot 0.2)", song.get("s_pop", 0))]
    for label, value in rows:
        value = float(value or 0)
        st.progress(min(1.0, max(0.0, value)), text=f"{label}: {value * 100:.0f}%")
    st.caption(f"Skor = 0.5 x {float(song.get('s_similar', 0)):.2f} + 0.3 x {float(song.get('s_tag', 0)):.2f}"
               f" + 0.2 x {float(song.get('s_pop', 0)):.2f} = {float(song.get('score', 0)):.3f}")
    if song.get("sources"):
        st.caption("Sumber kandidat: " + "; ".join(song["sources"][:6]))


def song_card(song: dict, prefix: str = "rec", actions: bool = True) -> None:
    """Kartu lagu: sampul, judul, artis, tag, skor, rincian skor, penjelasan, audio, link, tombol."""
    with st.container(border=True):
        left, right = st.columns([1, 4], vertical_alignment="top")
        with left:
            cover(song)
        with right:
            rank = f'{song["rank"]}. ' if song.get("rank") else ""
            st.markdown(f'<p class="tm-title">{rank}{html.escape(song.get("title", ""))}</p>'
                        f'<p class="tm-artist">{html.escape(song.get("artist", ""))}</p>', unsafe_allow_html=True)
            tag_badges(song.get("tags", [])[:6])
            score = float(song.get("score", 0) or 0)
            st.progress(min(1.0, score), text=f"Skor: {score * 100:.1f}%")
            if song.get("reason"):
                st.write(song["reason"])
            with st.expander("Rincian skor"):
                score_breakdown(song)
            if song.get("preview"):
                st.audio(song["preview"])
            links = []
            if song.get("url"):
                links.append(f"[Last.fm]({song['url']})")
            if song.get("deezer_link"):
                links.append(f"[Deezer]({song['deezer_link']})")
            if links:
                st.caption(", ".join(links))
            if actions:
                c1, c2, _ = st.columns([1, 1, 2])
                c1.button("Tambah ke playlist", key=f"{prefix}_pl_{song['key']}", on_click=state.add_to_playlist,
                          args=(song,), disabled=st.session_state.playlist.contains(song))
                c2.button("Masukkan antrean", key=f"{prefix}_q_{song['key']}", on_click=state.enqueue, args=(song,))
