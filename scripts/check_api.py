"""Cek koneksi tiap API setelah key diisi di .env.

Jalankan dari root proyek:   python scripts/check_api.py

Uji ringan:
  • Last.fm  : track.search "Bon Iver Holocene"
  • Deezer   : search artist:"Bon Iver" track:"Holocene"
  • Gemini   : mood_to_tags("lagu belajar malam")
Nilai API key TIDAK PERNAH dicetak.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:  # konsol Windows: pastikan emoji tercetak
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

from core.config import ENV_PATH, Settings  # noqa: E402


def _row(name: str, ok: bool, detail: str, advice: str = "") -> dict:
    return {"name": name, "ok": ok, "detail": detail, "advice": advice}


def check_lastfm(settings: Settings) -> dict:
    if not settings.lastfm_api_key:
        return _row("Last.fm", False, "LASTFM_API_KEY kosong.",
                    "Buat key di https://www.last.fm/api/account/create lalu isi di .env.")
    from services.base import ProviderAuthError
    from services.lastfm import LastFMClient, LastFMError, LastFMQuotaError

    client = LastFMClient(settings.lastfm_api_key, use_cache=False)
    start = time.perf_counter()
    try:
        results = client.search_track("Bon Iver Holocene", limit=3)
    except ProviderAuthError as exc:
        return _row("Last.fm", False, f"Key ditolak: {exc}", "Salin ulang 'API key' (bukan 'Shared secret').")
    except LastFMQuotaError as exc:
        return _row("Last.fm", False, f"Rate limit: {exc}", "Tunggu 1–2 menit lalu coba lagi.")
    except LastFMError as exc:
        return _row("Last.fm", False, f"Gagal: {exc}", "Periksa koneksi internet/proxy.")
    elapsed = time.perf_counter() - start
    if not results:
        return _row("Last.fm", False, "Terhubung, tetapi hasil pencarian kosong.", "Coba lagi; Last.fm mungkin sibuk.")
    top = results[0]
    return _row("Last.fm", True, f"{top['title']} - {top['artist']} ({elapsed:.1f} s)")


def check_deezer() -> dict:
    from services.deezer import DeezerClient

    client = DeezerClient(use_cache=False, max_network_failures=1)
    start = time.perf_counter()
    media = client.find_track("Bon Iver", "Holocene")
    elapsed = time.perf_counter() - start
    if media is None:
        reason = client.disabled_reason or "Tidak ada hasil / respons tidak valid."
        return _row("Deezer", False, reason, "Periksa koneksi internet; Deezer tidak butuh key.")
    parts = ["sampul ✓" if media.get("cover") else "sampul ✗", "pratinjau ✓" if media.get("preview") else "pratinjau ✗"]
    return _row("Deezer", True, f"{', '.join(parts)} ({elapsed:.1f} s)")


def _suggest_models(api_key: str) -> str:
    try:
        from google import genai

        names = []
        for model in genai.Client(api_key=api_key).models.list():
            name = getattr(model, "name", "").replace("models/", "")
            if "flash" in name and "tts" not in name and "image" not in name:
                names.append(name)
        return ", ".join(names[:6])
    except Exception:
        return ""


def check_gemini(settings: Settings) -> dict:
    if not settings.gemini_api_key:
        return _row("Gemini", False, "GEMINI_API_KEY kosong.",
                    "Buat key di https://aistudio.google.com/apikey lalu isi di .env.")
    try:
        from services.gemini import GeminiClient, classify_gemini_error
    except Exception as exc:
        return _row("Gemini", False, f"Modul gagal dimuat: {exc}", "pip install -r requirements.txt")
    start = time.perf_counter()
    try:
        client = GeminiClient(settings.gemini_api_key, settings.gemini_model)
        mood = client.mood_to_tags("lagu belajar malam", [])
    except Exception as exc:
        cause = exc.__cause__ or exc
        category, advice = classify_gemini_error(cause)
        if category == "model tidak tersedia":
            suggestions = _suggest_models(settings.gemini_api_key)
            if suggestions:
                advice += f" Model Flash yang tersedia untuk key ini: {suggestions}"
        detail = f"{category}: {str(cause)[:160]}"
        return _row(f"Gemini ({settings.gemini_model})", False, detail, advice)
    elapsed = time.perf_counter() - start
    return _row(f"Gemini ({settings.gemini_model})", True,
                f"tag: {', '.join(mood['lastfm_tags'])} · tempo {mood['tempo']} ({elapsed:.1f} s)")


def main() -> int:
    print("=" * 72)
    print("TuneMatch - Cek koneksi API")
    print("=" * 72)
    print(f"File .env  : {'ditemukan' if ENV_PATH.exists() else 'TIDAK ditemukan'} ({ENV_PATH.name})")
    settings = Settings.load()
    info = settings.describe()
    print(f"Last.fm key: {info['lastfm_key']} | Gemini key: {info['gemini_key']} | "
          f"model: {info['gemini_model']} | TUNEMATCH_DEMO: {int(info['force_demo'])}")
    if settings.force_demo:
        print("⚠️  TUNEMATCH_DEMO=1 → aplikasi memaksa Mode Demo. Ubah ke 0 untuk memakai API asli.")
    print("-" * 72)

    rows = [check_lastfm(settings), check_deezer(), check_gemini(settings)]
    width = max(len(r["name"]) for r in rows) + 2
    for row in rows:
        mark = "✅" if row["ok"] else "❌"
        print(f"{mark} {row['name']:<{width}} {row['detail']}")
        if not row["ok"] and row["advice"]:
            print(f"   {'':<{width}} ↳ Saran: {row['advice']}")
    print("-" * 72)
    all_ok = all(r["ok"] for r in rows)
    print("Semua layanan siap - sidebar akan menampilkan 🟢 API Asli." if all_ok
          else "Sebagian layanan belum siap - aplikasi tetap jalan dengan Mode Demo untuk layanan itu.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
