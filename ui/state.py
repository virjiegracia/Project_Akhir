"""Pengelolaan ``st.session_state``: inisialisasi, callback tombol, dan pesan kilat.

Tidak berisi logika bisnis - hanya meneruskan aksi pengguna ke objek core
(FavoriteList, Playlist, Player, Stack, SongCache).
"""
from __future__ import annotations

import logging

import streamlit as st

from core.config import HISTORY_SIZE, TOP_N_DEFAULT
from core.data_structures import SongCache, Stack
from core.playlist import FavoriteList, Player, Playlist
from core.validators import ValidationError, validate_song
from services.factory import get_providers

log = logging.getLogger("tunematch")


def init_state() -> None:
    """Buat semua objek sesi sekali saja."""
    ss = st.session_state
    if ss.get("initialized"):
        return
    ss.providers = get_providers()
    ss.song_cache = SongCache()
    ss.favorites = FavoriteList()
    ss.playlist = Playlist()
    ss.player = Player()
    ss.history = Stack(maxsize=HISTORY_SIZE)   # riwayat pencarian (5 terakhir)
    ss.description = ""
    ss.top_n = TOP_N_DEFAULT
    ss.results = []
    ss.meta = {}
    ss.search_results = []
    ss.search_error = None
    ss.last_query = ""
    ss.csv_report = None
    ss.processed_upload = None
    ss.summary = None
    ss.summary_sig = None
    ss.report_files = {}
    ss.flash = []
    ss.initialized = True


def flash(message: str, kind: str = "success") -> None:
    st.session_state.flash.append((kind, message))


def show_flash() -> None:
    """Tampilkan pesan kilat (toast) yang dikumpulkan callback pada rerun sebelumnya."""
    for _kind, message in st.session_state.get("flash", []):
        st.toast(message)
    st.session_state.flash = []


def reset_session() -> None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]


# ------------------------------------------------------------------ favorit --- #
def add_favorite(song: dict) -> None:
    try:
        title, artist = validate_song(song.get("title"), song.get("artist"))
    except ValidationError as exc:
        flash(str(exc), "warning")
        return
    ok, message = st.session_state.favorites.add({**song, "title": title, "artist": artist})
    flash(message, "success" if ok else "warning")


def remove_favorite(index: int) -> None:
    song = st.session_state.favorites.remove(index)
    if song:
        flash(f"{song['title']} dihapus dari favorit.", "info")


def push_history(query: str) -> None:
    history: Stack = st.session_state.history
    query = " ".join(str(query or "").split())
    if not query:
        return
    if not history.is_empty() and history.peek().casefold() == query.casefold():
        return
    history.push(query)


# ----------------------------------------------------------------- playlist --- #
def add_to_playlist(song: dict) -> None:
    ok, message = st.session_state.playlist.add(song)
    flash(message, "success" if ok else "warning")
    st.session_state.report_files = {}


def remove_from_playlist(key: str) -> None:
    playlist: Playlist = st.session_state.playlist
    for index, song in enumerate(playlist.items):
        if song["key"] == key:
            playlist.remove(index)
            flash(f"{song['title']} dihapus dari playlist.", "info")
            break
    st.session_state.report_files = {}


def undo_playlist() -> None:
    song = st.session_state.playlist.undo()
    if song:
        flash(f"{song['title']} dikembalikan.", "success")
    else:
        flash("Tidak ada yang bisa di-undo.", "info")
    st.session_state.report_files = {}


# ----------------------------------------------------------------- antrean --- #
def enqueue(song: dict) -> None:
    st.session_state.player.enqueue(song)
    flash(f"{song['title']} masuk antrean.", "success")


def enqueue_playlist() -> None:
    count = st.session_state.player.enqueue_many(st.session_state.playlist.items)
    flash(f"{count} lagu masuk antrean." if count else "Playlist masih kosong.",
          "success" if count else "info")


def play_next() -> None:
    song = st.session_state.player.play_next()
    if song is None:
        flash("Antrean kosong.", "info")


def clear_queue() -> None:
    st.session_state.player.clear()
    flash("Antrean dikosongkan.", "info")


# ------------------------------------------------------------------ hasil --- #
def store_results(results: list[dict], meta: dict) -> None:
    ss = st.session_state
    ss.results = results
    ss.meta = meta
    ss.summary = None
    ss.summary_sig = None
    ss.report_files = {}
    tags_by_key = {f["key"]: f.get("tags", []) for f in meta.get("favorites", [])}
    for fav in ss.favorites.items:  # simpan tag favorit untuk ringkasan & laporan
        if fav["key"] in tags_by_key:
            fav["tags"] = tags_by_key[fav["key"]]
