"""Konfigurasi bersama TuneMatch (konstanta + pembacaan setting/API key).

File ini bagian KERANGKA BERSAMA (commit awal ke main). Ubah lewat Pull Request agar semua anggota tahu.
Urutan pembacaan setting: st.secrets -> .env -> variabel lingkungan.
"""
from __future__ import annotations

import os
from pathlib import Path

try:  # .env opsional; tanpa python-dotenv aplikasi tetap jalan memakai variabel lingkungan
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parent.parent
DEMO_DATA_PATH = ROOT / "data" / "demo_tracks.json"
SAMPLE_CSV_PATH = ROOT / "data" / "sample_favorites.csv"

APP_NAME = "TuneMatch"
APP_TAGLINE = "Ceritakan suasanamu, kami carikan lagunya."

# Input pengguna
MAX_FAVORITES = 20
MAX_DESCRIPTION_LEN = 500
MAX_TEXT_LEN = 150          # panjang maksimum judul / artis
MAX_CSV_BYTES = 1_000_000   # 1 MB
TOP_N_MIN, TOP_N_MAX, TOP_N_DEFAULT = 5, 30, 10
HISTORY_SIZE = 5

# Pencarian
SEARCH_LIMIT = 10
MIN_QUERY_LEN = 2

# Pemeringkatan (bobot tetap sesuai proposal: 0,5 / 0,3 / 0,2)
WEIGHT_SIMILAR = 0.5
WEIGHT_TAG = 0.3
WEIGHT_POP = 0.2
PRE_RANK_LIMIT = 60         # jumlah kandidat yang diambil detailnya (track.getInfo)
MAX_MOOD_TAGS = 5

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"


def get_setting(name: str, default: str = "") -> str:
    """Baca setting: st.secrets -> variabel lingkungan (.env ikut terbaca) -> default."""
    try:
        import streamlit as st
        value = st.secrets.get(name)  # bisa error bila secrets.toml tidak ada
        if value:
            return str(value).strip()
    except Exception:
        pass
    return os.environ.get(name, default).strip()


def is_demo_forced() -> bool:
    return get_setting("TUNEMATCH_DEMO", "0").lower() in {"1", "true", "yes"}
