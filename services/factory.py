"""Pemilih provider (dependency injection)  -  NATALIA (branch feature/api-gemini-cache).

get_providers() memilih implementasi tiap layanan:

| Layanan | Ada key / berhasil                  | Tanpa key / gagal                     |
| Last.fm | LastFMClient                        | FakeMusicProvider (data demo)         |
| Gemini  | GeminiClient dibungkus FallbackAI   | RuleBasedAI + pemberitahuan           |
| Deezer  | DeezerClient (tanpa key)            | None -> UI memakai sampul placeholder |
| TUNEMATCH_DEMO=1 -> semua demo, tanpa jaringan                                  |
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from core.config import DEFAULT_GEMINI_MODEL, get_setting, is_demo_forced
from services.base import AIProvider, MediaProvider, MusicDataProvider, ServiceError
from services.fake_providers import FakeMusicProvider
from services.rule_based_ai import RuleBasedAI

log = logging.getLogger(__name__)


@dataclass
class Providers:
    music: MusicDataProvider
    ai: AIProvider
    media: MediaProvider | None = None
    status: dict[str, str] = field(default_factory=dict)   # untuk bagian "Sumber data" di sidebar
    notices: list[str] = field(default_factory=list)

    def drain_notices(self) -> list[str]:
        """Ambil lalu kosongkan pemberitahuan (ditampilkan sekali oleh UI)."""
        out, self.notices[:] = list(self.notices), []
        return out


def _default_media() -> MediaProvider:
    from services.deezer import DeezerClient  # impor tertunda: modul milik Virjie, hanya dibutuhkan di mode API
    return DeezerClient()


def get_providers(setting: Callable[[str, str], str] = get_setting, demo: bool | None = None,
                  media_factory: Callable[[], MediaProvider] = _default_media) -> Providers:
    """`setting` dan `media_factory` bisa diganti agar fungsi ini dapat dites tanpa .env maupun jaringan."""
    demo = is_demo_forced() if demo is None else demo
    notices: list[str] = []
    status: dict[str, str] = {}

    # --- Last.fm ---------------------------------------------------------------
    music: MusicDataProvider = FakeMusicProvider()
    status["Last.fm"] = "Mode Demo"
    if not demo and setting("LASTFM_API_KEY", ""):
        from services.lastfm import LastFMClient  # impor tertunda: hanya dipakai bila ada key
        music, status["Last.fm"] = LastFMClient(setting("LASTFM_API_KEY", "")), "API asli"

    # --- Gemini ----------------------------------------------------------------
    ai: AIProvider = RuleBasedAI()
    status["Gemini"] = "Mode Demo (aturan)"
    gemini_key = setting("GEMINI_API_KEY", "")
    if not demo and gemini_key:
        try:
            from services.gemini import FallbackAI, GeminiClient
            ai = FallbackAI(GeminiClient(gemini_key, setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL),
                            ai, notices)
            status["Gemini"] = "API asli"
        except ServiceError as exc:
            notices.append(f"Gemini tidak dapat dipakai ({exc}). Memakai AI berbasis aturan.")
    elif not demo:
        notices.append("GEMINI_API_KEY belum diisi, jadi suasana diterjemahkan dengan AI berbasis aturan.")

    # --- Deezer (tanpa key) ----------------------------------------------------
    media: MediaProvider | None = None
    status["Deezer"] = "Nonaktif (sampul placeholder)"
    if not demo:
        media, status["Deezer"] = media_factory(), "API asli"

    return Providers(music=music, ai=ai, media=media, status=status, notices=notices)
