"""Pemilihan penyedia (asli vs demo) per layanan - titik Dependency Injection aplikasi.

Aturan:
- Last.fm : ada LASTFM_API_KEY -> LastFMClient, selain itu FakeMusicProvider.
- Gemini  : ada GEMINI_API_KEY & paket terpasang -> GeminiClient (dibungkus FallbackAI);
            tanpa key/error -> RuleBasedAI.
- Deezer  : DeezerClient (tanpa key); gagal -> None -> placeholder di UI.
- TUNEMATCH_DEMO=1 memaksa semuanya ke mode demo (tanpa jaringan sama sekali).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from core.config import Settings
from core.models import make_key
from services.base import AIProvider, MediaProvider, MusicDataProvider, ProviderAuthError
from services.fake_providers import FakeMediaProvider, FakeMusicProvider
from services.rule_based_ai import RuleBasedAI

log = logging.getLogger("tunematch")


class FallbackAI(AIProvider):
    """Membungkus AI utama (Gemini); error apa pun -> otomatis memakai AI cadangan (aturan)."""

    def __init__(self, primary: AIProvider, fallback: AIProvider, notices: list[str]) -> None:
        self.primary = primary
        self.fallback = fallback
        self.notices = notices
        self.degraded_reason: str | None = None
        self.name = primary.name
        self.is_demo = primary.is_demo

    @property
    def api_calls(self) -> int:
        return self.primary.api_calls

    @property
    def is_degraded(self) -> bool:
        return self.degraded_reason is not None

    def _fail(self, task: str, exc: Exception) -> None:
        reason = str(exc) or exc.__class__.__name__
        log.warning("AI utama gagal pada %s: %s", task, reason)
        self.degraded_reason = reason
        self.notices.append(f"Gemini gagal saat {task} ({reason}), dipakai mode cadangan.")

    def mood_to_tags(self, description: str, favorites: list[dict]) -> dict:
        try:
            result = self.primary.mood_to_tags(description, favorites)
            if len(result.get("lastfm_tags", [])) < 3:  # lengkapi bila kurang dari 3 tag
                extra = self.fallback.mood_to_tags(description, favorites)["lastfm_tags"]
                for tag in extra:
                    if len(result["lastfm_tags"]) >= 3:
                        break
                    if tag not in result["lastfm_tags"]:
                        result["lastfm_tags"].append(tag)
            return result
        except Exception as exc:
            self._fail("analisis suasana", exc)
            return self.fallback.mood_to_tags(description, favorites)

    def explain_recommendations(self, description, mood_tags, favorites, songs) -> dict[str, str]:
        try:
            result = dict(self.primary.explain_recommendations(description, mood_tags, favorites, songs))
        except Exception as exc:
            self._fail("penjelasan rekomendasi", exc)
            return self.fallback.explain_recommendations(description, mood_tags, favorites, songs)
        missing = [s for s in songs if s["key"] not in result]
        if missing:  # lengkapi lagu yang tidak dijelaskan Gemini
            result.update(self.fallback.explain_recommendations(description, mood_tags, favorites, missing))
        return result

    def summarize_taste(self, favorites, results, mood_tags) -> str:
        try:
            return self.primary.summarize_taste(favorites, results, mood_tags)
        except Exception as exc:
            self._fail("ringkasan selera", exc)
            return self.fallback.summarize_taste(favorites, results, mood_tags)


@dataclass
class Providers:
    music: MusicDataProvider
    media: MediaProvider
    ai: AIProvider
    settings: Settings
    notices: list[str] = field(default_factory=list)

    def status(self) -> dict[str, str]:
        """Status per layanan: 'api' (asli), 'demo', atau 'fallback' (asli tapi gagal)."""
        ai_status = "demo" if self.ai.is_demo else "api"
        if isinstance(self.ai, FallbackAI) and self.ai.is_degraded:
            ai_status = "fallback"
        media_status = "demo" if self.media.is_demo else ("api" if self.media.is_available else "fallback")
        return {"lastfm": "demo" if self.music.is_demo else "api", "gemini": ai_status, "deezer": media_status}

    @property
    def mode_label(self) -> str:
        values = set(self.status().values())
        if values == {"api"}:
            return "API Asli"
        if values == {"demo"}:
            return "Demo"
        return "Campuran (sebagian demo)"

    def drain_notices(self) -> list[str]:
        items = list(dict.fromkeys(self.notices))  # unik, urutan tetap
        self.notices.clear()
        return items

    def total_api_calls(self) -> int:
        return self.music.api_calls + self.media.api_calls + self.ai.api_calls


def build_demo_providers(settings: Settings | None = None) -> Providers:
    return Providers(music=FakeMusicProvider(), media=FakeMediaProvider(), ai=RuleBasedAI(),
                     settings=settings or Settings(force_demo=True))


def get_providers(settings: Settings | None = None) -> Providers:
    """Bangun penyedia sesuai ketersediaan key (lihat docstring modul)."""
    settings = settings or Settings.load()
    if settings.force_demo:
        providers = build_demo_providers(settings)
        providers.notices.append("Mode Demo dipaksa lewat TUNEMATCH_DEMO=1.")
        return providers

    notices: list[str] = []
    if settings.has_lastfm:
        from services.lastfm import LastFMClient

        music: MusicDataProvider = LastFMClient(settings.lastfm_api_key)
    else:
        music = FakeMusicProvider()

    try:
        from services.deezer import DeezerClient

        media: MediaProvider = DeezerClient()
    except Exception as exc:  # requests tidak tersedia, dll.
        log.warning("Deezer tidak tersedia: %s", exc)
        media = FakeMediaProvider()

    fallback_ai = RuleBasedAI()
    ai: AIProvider = fallback_ai
    if settings.has_gemini:
        try:
            from services.gemini import GeminiClient

            ai = FallbackAI(GeminiClient(settings.gemini_api_key, settings.gemini_model), fallback_ai, notices)
        except Exception as exc:
            reason = "key tidak valid" if isinstance(exc, ProviderAuthError) else str(exc)
            notices.append(f"Gemini belum bisa dipakai ({reason}), dipakai mode cadangan.")
    return Providers(music=music, media=media, ai=ai, settings=settings, notices=notices)


__all__ = ["FallbackAI", "Providers", "build_demo_providers", "get_providers", "make_key"]
