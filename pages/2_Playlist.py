"""Halaman playlist (hapus + Undo via Stack, cari via binary search) dan antrean putar (Queue)."""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Playlist, TuneMatch", layout="wide")

from ui import components, state  # noqa: E402
from ui.sidebar import render_sidebar  # noqa: E402


def _playlist_section() -> None:
    playlist = st.session_state.playlist
    st.subheader(f"Playlist ({len(playlist)})")
    st.button("Undo", key="btn_undo", on_click=state.undo_playlist, disabled=not playlist.can_undo(),
              help=f"Batalkan hapus terakhir ({playlist.undo_stack.size()} di stack)")
    if not len(playlist):
        st.caption("Masih kosong. Tambahkan lagu dari halaman Rekomendasi.")
        return
    s1, s2 = st.columns([3, 2], vertical_alignment="bottom")
    query = s1.text_input("Cari judul", key="pl_query")
    mode = s2.radio("Cocokkan", ["Prefix", "Persis"], horizontal=True, key="pl_mode")
    items = playlist.search(query, prefix=(mode == "Prefix")) if query.strip() else playlist.items
    if query.strip():
        st.caption(f"{len(items)} lagu cocok")
    for i, song in enumerate(items, 1):
        with st.container(border=True):
            a, b, c, d = st.columns([5, 1, 1, 1], vertical_alignment="center")
            score = f", {float(song.get('score', 0)) * 100:.0f}%" if song.get("score") else ""
            a.markdown(f"**{i}. {song['title']}**, {song['artist']}{score}")
            b.button("Antrekan", key=f"pl_q_{song['key']}", on_click=state.enqueue, args=(song,))
            c.button("Hapus", key=f"pl_del_{song['key']}", on_click=state.remove_from_playlist, args=(song["key"],))
            if song.get("url"):
                d.link_button("Last.fm", song["url"])


def _queue_section() -> None:
    player = st.session_state.player
    st.subheader(f"Antrean ({player.queue.size()})")
    c1, c2, c3 = st.columns(3)
    c1.button("Putar berikutnya", key="btn_next", on_click=state.play_next, disabled=player.queue.is_empty(), type="primary")
    c2.button("Antrekan semua", key="btn_queue_all", on_click=state.enqueue_playlist,
              disabled=not len(st.session_state.playlist))
    c3.button("Kosongkan", key="btn_clear_queue", on_click=state.clear_queue,
              disabled=player.queue.is_empty() and player.now_playing is None)

    now = player.now_playing
    if now:
        st.markdown("**Sedang diputar**")
        components.song_card(now, prefix="now", actions=False)
        if not now.get("preview"):
            st.caption("Pratinjau audio tidak tersedia untuk lagu ini.")
    if player.queue.is_empty():
        st.caption("Antrean kosong.")
    else:
        st.markdown("**Berikutnya**")
        for i, song in enumerate(player.queue.to_list(), 1):
            st.markdown(f"{i}. {song['title']}, {song['artist']}")


def main() -> None:
    state.init_state()
    components.inject_css()
    render_sidebar()
    state.show_flash()
    st.title("Playlist")
    left, right = st.columns([3, 2], gap="large")
    with left:
        _playlist_section()
    with right:
        _queue_section()


components.run_page(main)
