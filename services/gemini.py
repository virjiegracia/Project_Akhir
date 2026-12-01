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

EXPLAIN_PROMPT = """Kamu adalah asisten rekomendasi musik. Tulis alasan singkat (1 sampai 2 kalimat, Bahasa Indonesia santai) mengapa tiap lagu di bawah cocok untuk pengguna.

Aturan:
- Gunakan HANYA fakta pada data di bawah (tag, lagu favorit yang mirip, tag yang sama). Jangan mengarang lirik, tahun, makna lagu, atau fakta lain.
- Sebut lagu favorit atau suasana pengguna bila relevan. Jangan menyebut angka skor.
- Maksimal 200 karakter per penjelasan.
- Jawab HANYA JSON valid tanpa teks lain: {{"explanations": {{"1": "...", "2": "..."}}}} dengan nomor sesuai daftar.

Suasana pengguna: {description}
Tag suasana: {mood_tags}
Lagu favorit pengguna: {favorites}

Daftar lagu:
{songs}"""

MAX_EXPLANATION_LEN = 300
_PERMANENT = {"key", "free_tier", "model"}


class GeminiError(ServiceError):

    def __init__(self, message: str, kind: str = "lainnya"):
        super().__init__(message)
        self.kind = kind
        self.permanent = kind in _PERMANENT


def classify_gemini_error(exc: Exception) -> tuple[str, str]:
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


def _clip(value: object, limit: int = 80) -> str:
    return " ".join(str(value).split())[:limit]


def build_explain_prompt(context: dict, songs: list[dict]) -> str:
    lines = []
    for i, song in enumerate(songs, start=1):
        parts = [f"{i}. {_clip(song['title'])} - {_clip(song['artist'])}",
                 f"tag: {', '.join(_clip(t, 30) for t in song.get('tags', [])[:6]) or '-'}"]
        if song.get("similar_to"):
            parts.append(f"mirip dengan favorit: {', '.join(_clip(t) for t in song['similar_to'][:3])}")
        if song.get("shared_tags"):
            parts.append(f"tag yang sama dengan seleramu: {', '.join(_clip(t, 30) for t in song['shared_tags'][:4])}")
        lines.append(" | ".join(parts))
    favorites = ", ".join(_clip(f) for f in context.get("favorites", [])[:10]) or "-"
    return EXPLAIN_PROMPT.format(description=_clip(context.get("description") or "-", 500),
                                 mood_tags=", ".join(context.get("mood_tags", [])) or "-",
                                 favorites=favorites, songs="\n".join(lines))


def parse_explanations(text: str, id_to_key: dict[str, str]) -> dict[str, dict]:
    cleaned = re.sub(r"^```(?:json)?|```$", "", str(text or "").strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(cleaned)
    except ValueError as exc:
        raise GeminiError("jawaban Gemini bukan JSON valid", "format") from exc
    raw = data.get("explanations") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        raise GeminiError("jawaban Gemini tidak memuat 'explanations'", "format")
    result: dict[str, dict] = {}
    for id_, key in id_to_key.items():
        item = raw.get(id_)
        if not isinstance(item, str):
            continue
        item = " ".join(item.split()).strip("\"' ")
        if not item:
            continue
        if len(item) > MAX_EXPLANATION_LEN:
            item = item[:MAX_EXPLANATION_LEN - 3].rstrip() + "..."
        result[key] = {"text": item, "source": "gemini"}
    if not result:
        raise GeminiError("Gemini tidak menghasilkan penjelasan", "format")
    return result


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

    def _ask(self, prompt: str) -> str:
        """Satu panggilan ke Gemini; server sibuk dicoba ulang 1x. Galat SDK diubah menjadi GeminiError."""
        for attempt in (1, 2):
            try:
                return self._generate(prompt)
            except Exception as exc:  # galat dari SDK google-genai
                kind, message = classify_gemini_error(exc)
                if kind == "busy" and attempt == 1:
                    time.sleep(self.retry_wait)
                    continue
                log.warning("Gemini gagal (%s): %s", kind, exc)
                raise GeminiError(message, kind) from exc
        raise GeminiError("Gemini gagal", "lainnya")  # tidak tercapai

    def mood_to_tags(self, description: str) -> dict:
        prompt = PROMPT.format(description=" ".join(str(description).split())[:500])
        return {"tags": parse_tags(self._ask(prompt)), "source": "gemini"}

    def explain(self, context: dict, songs: list[dict]) -> dict[str, dict]:
        if not songs:
            return {}
        id_to_key = {str(i): song["key"] for i, song in enumerate(songs, start=1)}
        return parse_explanations(self._ask(build_explain_prompt(context, songs)), id_to_key)


class FallbackAI(AIProvider):
    name = "Gemini (cadangan: aturan)"

    def __init__(self, primary: AIProvider, fallback: AIProvider, notices: list[str] | None = None):
        self.primary, self.fallback = primary, fallback
        self.notices = notices if notices is not None else []
        self._disabled = False  # True setelah galat permanen (key salah, model tidak ada)

    def _note(self, exc: ServiceError) -> None:
        self._disabled = bool(getattr(exc, "permanent", False))
        message = f"Gemini gagal ({exc}). Memakai AI cadangan berbasis aturan."
        if message not in self.notices:          # jangan menumpuk pemberitahuan yang sama
            self.notices.append(message)

    def mood_to_tags(self, description: str) -> dict:
        if not self._disabled:
            try:
                return self.primary.mood_to_tags(description)
            except ServiceError as exc:
                self._note(exc)
        return self.fallback.mood_to_tags(description)

    def explain(self, context: dict, songs: list[dict]) -> dict[str, dict]:
        result: dict[str, dict] = {}
        if not self._disabled:
            try:
                result = dict(self.primary.explain(context, songs))
            except ServiceError as exc:
                self._note(exc)
        missing = [s for s in songs if s["key"] not in result]
        if missing:
            result.update(self.fallback.explain(context, missing))
        return result
