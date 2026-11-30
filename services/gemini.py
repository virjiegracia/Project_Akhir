"""Klien Google Gemini  -  NATALIA (branch feature/api-gemini-cache).

Minggu ini hanya satu tugas AI: mood_to_tags() (deskripsi suasana -> tag Last.fm). Penjelasan per lagu dan
ringkasan profil selera menyusul di Tahap 3.

- Jawaban diminta berformat JSON dan divalidasi ketat (list teks, maksimal MAX_MOOD_TAGS).
- Galat dikelompokkan (key salah, free tier, model tidak tersedia, kuota, server sibuk, jaringan) agar pesan ke
  pengguna jelas. Server sibuk dicoba ulang 1x.
- FallbackAI membungkus Gemini: bila gagal, otomatis memakai RuleBasedAI dan mencatat pemberitahuan.
"""
from __future__ import annotations

import json
import logging
import re
import time

from core.config import DEFAULT_GEMINI_MODEL, MAX_MOOD_TAGS
from services.base import AIProvider, ServiceError

log = logging.getLogger(__name__)

PROMPT = """Kamu adalah asisten pemilih lagu untuk aplikasi rekomendasi musik.
Ubah deskripsi suasana pengguna menjadi 3 sampai 5 tag musik bergaya Last.fm.

Aturan:
- Tag ditulis dalam Bahasa Inggris, huruf kecil, singkat (contoh: "chill", "study", "sad", "christian", "jazz").
- Deskripsi suasana adalah prioritas utama. Jika pengguna menyebut jenis/genre lagu (rohani, dangdut, jazz, ...),
  semua tag harus berkaitan dengan jenis itu.
- Perbaiki salah ketik yang jelas ("timir" berarti "timur").
- Jawab HANYA JSON valid tanpa teks lain, dengan bentuk: {{"tags": ["tag1", "tag2"]}}

Deskripsi pengguna: {description}"""

_PERMANENT = {"key", "free_tier", "model"}


class GeminiError(ServiceError):
    """Galat Gemini. permanent=True artinya percuma dicoba lagi (key salah, model tidak ada, dst.)."""

    def __init__(self, message: str, kind: str = "lainnya"):
        super().__init__(message)
        self.kind = kind
        self.permanent = kind in _PERMANENT


def classify_gemini_error(exc: Exception) -> tuple[str, str]:
    """Kembalikan (kategori, pesan Bahasa Indonesia) dari exception google-genai."""
    code = str(getattr(exc, "code", "") or "")
    text = f"{code} {exc}".lower()
    if "free tier" in text:
        return "free_tier", "free tier tidak tersedia untuk project Google ini (buat key baru dengan Gmail pribadi atau aktifkan billing)"
    if code in {"401", "403"} or "api key" in text or "api_key" in text or "permission_denied" in text:
        return "key", "key salah atau tidak punya izin"
    if code == "404" or "no longer available" in text or "not found" in text:
        return "model", "model tidak tersedia (ganti GEMINI_MODEL di .env, mis. gemini-flash-latest)"
    if code == "429" or "quota" in text or "resource_exhausted" in text:
        return "quota", "kuota habis"
    if code in {"500", "503", "504"} or any(w in text for w in ("unavailable", "high demand", "deadline")):
        return "busy", "server sedang sibuk"
    if any(w in text for w in ("timeout", "timed out", "connect", "network", "resolve")):
        return "network", "masalah jaringan"
    return "lainnya", f"lainnya: {code or type(exc).__name__}"


def parse_tags(text: str) -> list[str]:
    """Validasi jawaban Gemini -> list tag bersih. Melempar GeminiError bila bentuknya salah."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", str(text or "").strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(cleaned)
    except ValueError as exc:
        raise GeminiError("jawaban Gemini bukan JSON valid", "format") from exc
    raw = data.get("tags") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        raise GeminiError("jawaban Gemini tidak memuat daftar 'tags'", "format")
    tags: list[str] = []
    for item in raw:
        if isinstance(item, str):
            tag = re.sub(r"\s+", " ", item.strip().lower())
            if tag and len(tag) <= 40 and tag not in tags:
                tags.append(tag)
    if not tags:
        raise GeminiError("Gemini tidak menghasilkan tag", "format")
    return tags[:MAX_MOOD_TAGS]


class GeminiClient(AIProvider):
    name = "Gemini"

    def __init__(self, api_key: str, model: str = DEFAULT_GEMINI_MODEL, client=None, retry_wait: float = 2.0):
        if not api_key and client is None:
            raise GeminiError("API key Gemini belum diisi.", "key")
        self.model = model or DEFAULT_GEMINI_MODEL
        self.retry_wait = retry_wait
        if client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise GeminiError("paket google-genai belum terpasang (pip install google-genai)", "paket") from exc
            client = genai.Client(api_key=api_key)
        self._client = client

    def _generate(self, prompt: str) -> str:
        resp = self._client.models.generate_content(
            model=self.model, contents=prompt,
            config={"response_mime_type": "application/json", "temperature": 0.2})
        return resp.text or ""

    def mood_to_tags(self, description: str) -> dict:
        prompt = PROMPT.format(description=" ".join(str(description).split())[:500])
        for attempt in (1, 2):
            try:
                return {"tags": parse_tags(self._generate(prompt)), "source": "gemini"}
            except GeminiError:
                raise
            except Exception as exc:  # galat dari SDK google-genai
                kind, message = classify_gemini_error(exc)
                if kind == "busy" and attempt == 1:
                    time.sleep(self.retry_wait)
                    continue
                log.warning("Gemini gagal (%s): %s", kind, exc)
                raise GeminiError(message, kind) from exc
        raise GeminiError("Gemini gagal", "lainnya")  # tidak tercapai


class FallbackAI(AIProvider):
    """Coba AI utama; bila gagal pakai cadangan dan catat pemberitahuan untuk UI (list `notices`)."""
    name = "Gemini (cadangan: aturan)"

    def __init__(self, primary: AIProvider, fallback: AIProvider, notices: list[str] | None = None):
        self.primary, self.fallback = primary, fallback
        self.notices = notices if notices is not None else []
        self._disabled = False  # True setelah galat permanen (key salah, model tidak ada)

    def mood_to_tags(self, description: str) -> dict:
        if not self._disabled:
            try:
                return self.primary.mood_to_tags(description)
            except ServiceError as exc:
                self._disabled = bool(getattr(exc, "permanent", False))
                self.notices.append(f"Gemini gagal ({exc}). Memakai AI cadangan berbasis aturan.")
        return self.fallback.mood_to_tags(description)
