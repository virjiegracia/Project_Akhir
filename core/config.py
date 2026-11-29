"""Konfigurasi TuneMatch.

Urutan sumber nilai untuk setiap pengaturan (nilai pertama yang tidak kosong dipakai):
    1. ``st.secrets``          (Streamlit Cloud / .streamlit/secrets.toml)
    2. file ``.env``           (di root proyek)
    3. ``os.environ``          (variabel lingkungan sistem)

Nilai API key TIDAK PERNAH dicetak: ``Settings.__repr__`` menyembunyikannya.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
ASSETS_DIR = PROJECT_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
ENV_PATH = PROJECT_ROOT / ".env"
DEMO_TRACKS_PATH = DATA_DIR / "demo_tracks.json"
SAMPLE_CSV_PATH = DATA_DIR / "sample_favorites.csv"

APP_NAME = "TuneMatch"
APP_TAGLINE = "Ceritakan suasanamu, kami carikan lagunya"
TEAM_NAME = "Kelompok GGGG"
COURSE_NAME = "Praktikum Algoritma & Struktur Data - FTI Universitas Kristen Duta Wacana"
TEAM_MEMBERS = (
    ("Virjie G. Tumimomor", "Data & API"),
    ("Natalia G. Putri", "Data & API"),
    ("Gian Evan Misire", "Algoritma"),
    ("Ocean G. Wuru", "UI & Laporan"),
)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"

# Bobot skor - TIDAK BOLEH diubah (spesifikasi proyek).
WEIGHT_SIMILAR = 0.5
WEIGHT_TAG = 0.3
WEIGHT_POP = 0.2

ENRICH_LIMIT = 60          # hanya ±60 kandidat teratas yang di-enrich metadata-nya
SIMILAR_LIMIT = 50         # jumlah lagu mirip per favorit dari track.getSimilar
TAG_TRACKS_LIMIT = 50      # jumlah lagu per tag dari tag.getTopTracks
FAVORITE_TAGS_PER_SONG = 5 # tag teratas per lagu favorit yang dipakai
TOP_N_MIN, TOP_N_MAX, TOP_N_DEFAULT = 5, 30, 10
MAX_FAVORITES = 20
HISTORY_SIZE = 5
CACHE_TTL_SECONDS = 3600

_SECRETS_CANDIDATES = (
    PROJECT_ROOT / ".streamlit" / "secrets.toml",
    Path.home() / ".streamlit" / "secrets.toml",
)


def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value).strip().strip('"').strip("'").strip()
    return text


def _from_secrets(name: str) -> str:
    """Ambil nilai dari st.secrets bila file secrets ada (hindari peringatan Streamlit)."""
    if not any(path.exists() for path in _SECRETS_CANDIDATES):
        return ""
    try:
        import streamlit as st  # impor lokal: core tetap bisa dipakai tanpa Streamlit

        if name in st.secrets:
            return _clean(st.secrets[name])
    except Exception:
        return ""
    return ""


def _from_dotenv(name: str, env_path: Path) -> str:
    if not env_path or not Path(env_path).exists():
        return ""
    try:
        from dotenv import dotenv_values
    except ImportError:
        return _parse_env_file_minimal(Path(env_path)).get(name, "")
    return _clean(dotenv_values(env_path).get(name))


def _parse_env_file_minimal(path: Path) -> dict:
    """Parser .env sederhana bila python-dotenv belum terpasang."""
    result: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = _clean(value.split(" #", 1)[0])
    return result


def get_setting(name: str, default: str = "", env_path: Path = ENV_PATH,
                use_secrets: bool = True) -> str:
    """Kembalikan nilai pengaturan dengan urutan st.secrets -> .env -> os.environ."""
    sources = []
    if use_secrets:
        sources.append(lambda: _from_secrets(name))
    sources.append(lambda: _from_dotenv(name, env_path))
    sources.append(lambda: _clean(os.environ.get(name)))
    for source in sources:
        value = source()
        if value:
            return value
    return default


def _truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "ya", "on"}


@dataclass(frozen=True)
class Settings:
    """Pengaturan aplikasi. Key disembunyikan dari repr agar tidak bocor ke log."""

    lastfm_api_key: str = field(default="", repr=False)
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = DEFAULT_GEMINI_MODEL
    force_demo: bool = False

    @property
    def has_lastfm(self) -> bool:
        return bool(self.lastfm_api_key) and not self.force_demo

    @property
    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key) and not self.force_demo

    @property
    def is_full_demo(self) -> bool:
        return not self.has_lastfm and not self.has_gemini

    def describe(self) -> dict:
        """Ringkasan aman untuk ditampilkan (tanpa nilai key)."""
        return {
            "lastfm_key": "terisi" if self.lastfm_api_key else "kosong",
            "gemini_key": "terisi" if self.gemini_api_key else "kosong",
            "gemini_model": self.gemini_model,
            "force_demo": self.force_demo,
        }

    @classmethod
    def load(cls, env_path: Path = ENV_PATH, use_secrets: bool = True) -> "Settings":
        get = lambda n, d="": get_setting(n, d, env_path=env_path, use_secrets=use_secrets)  # noqa: E731
        return cls(
            lastfm_api_key=get("LASTFM_API_KEY"),
            gemini_api_key=get("GEMINI_API_KEY"),
            gemini_model=get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL,
            force_demo=_truthy(get("TUNEMATCH_DEMO", "0")),
        )
