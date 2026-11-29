"""Klien Google Gemini (SDK ``google-genai``) - keluaran JSON berbahasa Indonesia.

Tiga tugas: (1) mood -> tag terstruktur, (2) penjelasan Top-N dalam SATU panggilan batch,
(3) ringkasan profil selera. Semua keluaran diparse secara defensif; kesalahan apa pun
dilempar sebagai ``ProviderError`` agar ``FallbackAI`` beralih ke ``RuleBasedAI``.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from core.models import normalize_key, normalize_tags
from services.base import AIProvider, ProviderAuthError, ProviderError, ProviderQuotaError

TEMPERATURE = 0.4
VALID_TEMPO = {"slow", "medium", "fast"}
STYLE_RULES = ("Gaya bahasa: santai dan lugas, seperti teman yang menyarankan lagu. "
               "Jangan pakai emoji, tanda seru, tanda pisah panjang, atau kata berlebihan "
               "(sempurna, memukau, magis, perjalanan, harmoni). Jangan mengarang fakta.")


class GeminiModelError(ProviderError):
    """Nama model tidak tersedia untuk key ini."""


def parse_json_defensive(text: str | None) -> Any:
    """Parse JSON dari teks model: buang ```json fences, ambil objek/array terluar bila perlu."""
    if text is None:
        raise ValueError("Respons kosong dari Gemini.")
    cleaned = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = cleaned.find(opener), cleaned.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("Respons Gemini bukan JSON yang valid.")


def classify_gemini_error(exc: BaseException) -> tuple[str, str]:
    """Kategorikan error Gemini -> (kategori, saran) tanpa membocorkan key."""
    text = f"{exc.__class__.__name__} {exc}".lower()
    if "free tier is not available" in text:  # 403 juga, tapi key-nya sebenarnya benar
        return "free tier tidak tersedia", ("Project Google ini tidak dapat jatah gratis Gemini. Buat key baru di "
                                            "https://aistudio.google.com/apikey dengan Gmail pribadi, atau aktifkan billing.")
    if isinstance(exc, ProviderAuthError) or any(s in text for s in (
            "api key not valid", "api_key_invalid", "permission_denied", "unauthenticated", " 401", " 403")):
        return "key salah", "Periksa GEMINI_API_KEY di .env (buat ulang di https://aistudio.google.com/apikey)."
    if isinstance(exc, ProviderQuotaError) or any(s in text for s in ("resource_exhausted", "quota", " 429", "rate limit")):
        return "kuota habis", "Tunggu beberapa menit atau gunakan key/proyek lain; cek kuota di AI Studio."
    if isinstance(exc, GeminiModelError) or ("not found" in text and "model" in text) or " 404" in text:
        return "model tidak tersedia", "Ganti GEMINI_MODEL di .env, mis. gemini-3.5-flash atau gemini-3.5-flash-lite."
    if any(s in text for s in (" 500", " 503", " 504", "unavailable", "high demand", "deadline_exceeded")):
        return "server sibuk", "Server Gemini sedang sibuk; coba lagi sebentar atau ganti GEMINI_MODEL."
    if any(s in text for s in ("connect", "timeout", "timed out", "name resolution", "network", "ssl")):
        return "jaringan", "Periksa koneksi internet/proxy lalu coba lagi."
    if "google-genai" in text or "no module named" in text:
        return "paket belum terpasang", "Jalankan: pip install -r requirements.txt"
    return "lainnya", "Lihat pesan error di atas; coba jalankan ulang check_api.py."


def _favorites_text(favorites: list[dict], limit: int = 20) -> str:
    lines = []
    for fav in (favorites or [])[:limit]:
        tags = ", ".join(normalize_tags(fav.get("tags", []))[:5])
        lines.append(f"- {fav.get('title')} - {fav.get('artist')}" + (f" (tag: {tags})" if tags else ""))
    return "\n".join(lines) or "- (tidak ada)"


class GeminiClient(AIProvider):
    name = "Gemini"
    is_demo = False

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ProviderAuthError("GEMINI_API_KEY belum diisi.")
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ProviderError("Paket google-genai belum terpasang (pip install google-genai).") from exc
        self._types = types
        self._client = genai.Client(api_key=api_key)
        self.model = model
        self._calls = 0

    def __repr__(self) -> str:
        return f"GeminiClient(model={self.model!r}, api_key=***)"

    @property
    def api_calls(self) -> int:
        return self._calls

    def _config(self):
        kwargs: dict[str, Any] = {"response_mime_type": "application/json", "temperature": TEMPERATURE}
        # Matikan "thinking" pada 2.5 Flash agar respons cepat (model lain memakai default).
        if self.model.startswith("gemini-2.5-flash") and hasattr(self._types, "ThinkingConfig"):
            kwargs["thinking_config"] = self._types.ThinkingConfig(thinking_budget=0)
        return self._types.GenerateContentConfig(**kwargs)

    def _generate_json(self, prompt: str) -> Any:
        for attempt in range(2):
            self._calls += 1
            try:
                response = self._client.models.generate_content(model=self.model, contents=prompt,
                                                                config=self._config())
                break
            except Exception as exc:  # SDK punya banyak tipe error; klasifikasikan lalu lempar ulang
                category, _ = classify_gemini_error(exc)
                if category == "server sibuk" and attempt == 0:
                    time.sleep(2)  # lonjakan beban di Google biasanya sementara -> coba sekali lagi
                    continue
                self._raise(category, exc)
        text = getattr(response, "text", None)
        try:
            return parse_json_defensive(text)
        except ValueError as exc:
            raise ProviderError(str(exc)) from exc

    def _raise(self, category: str, exc: Exception) -> None:
        message = f"Gemini gagal ({category})"
        if category == "lainnya":  # tampilkan kode error (mis. "400 INVALID_ARGUMENT") agar bisa dilacak
            message = f"Gemini gagal (lainnya: {str(exc).split('.', 1)[0][:80]})"
        if category == "key salah":
            raise ProviderAuthError(message) from exc
        if category == "kuota habis":
            raise ProviderQuotaError(message) from exc
        if category == "model tidak tersedia":
            raise GeminiModelError(f"{message}: model '{self.model}'") from exc
        raise ProviderError(message) from exc

    # ------------------------------------------------------------------ #
    def mood_to_tags(self, description: str, favorites: list[dict]) -> dict:
        prompt = f"""Ubah deskripsi suasana pendengar berikut menjadi tag musik.
Deskripsi suasana: "{description}"
Lagu favorit pendengar:
{_favorites_text(favorites)}

Balas HANYA JSON dengan skema persis:
{{"genres": ["..."], "moods": ["..."], "tempo": "slow|medium|fast", "lastfm_tags": ["..."], "artists": ["..."]}}
Aturan:
- Deskripsi bisa salah ketik (mis. "timir" = "timur"); tafsirkan maksudnya.
- "artists": bila deskripsi menyebut jenis lagu daerah, bahasa, atau komunitas tertentu (mis. lagu timur, dangdut, lagu Batak, rohani Indonesia), isi 3-5 nama artis NYATA yang paling mewakili jenis itu dan cocok dengan suasananya, ditulis persis seperti di Spotify/Last.fm. Selain itu isi [].
- "lastfm_tags": 3 sampai 6 tag populer di Last.fm, huruf kecil, bahasa Inggris (contoh: "chill", "study", "lo-fi", "ambient", "workout", "sad", "acoustic", "happy", "night", "focus", "instrumental", "romantic", "party", "dance", "edm", "gospel", "worship", "christian", "jazz", "dangdut").
- Deskripsi suasana adalah prioritas utama. Bila deskripsi menyebut jenis lagu (mis. rohani -> "gospel", "worship", "christian"), SEMUA lastfm_tags harus jenis itu atau yang sangat dekat; JANGAN tambahkan genre dari lagu favorit (mis. "pop").
- Lagu favorit hanya dipakai bila deskripsi tidak menyebut jenis lagu.
- "genres" dan "moods" dalam huruf kecil.
- "tempo" salah satu dari slow, medium, fast."""
        data = self._generate_json(prompt)
        if not isinstance(data, dict):
            raise ProviderError("Format mood_to_tags tidak sesuai.")
        tags = normalize_tags(data.get("lastfm_tags") or [])[:6]
        if len(tags) < 1:
            raise ProviderError("Gemini tidak mengembalikan lastfm_tags.")
        tempo = str(data.get("tempo", "medium")).strip().lower()
        artists = data.get("artists") if isinstance(data.get("artists"), list) else []
        return {
            "artists": [" ".join(str(a).split()) for a in artists if str(a).strip()][:5],
            "genres": normalize_tags(data.get("genres") or [])[:6],
            "moods": normalize_tags(data.get("moods") or [])[:6],
            "tempo": tempo if tempo in VALID_TEMPO else "medium",
            "lastfm_tags": tags,
            "source": "gemini",
        }

    def explain_recommendations(self, description: str, mood_tags: dict, favorites: list[dict],
                                songs: list[dict]) -> dict[str, str]:
        if not songs:
            return {}
        lines = []
        for song in songs:
            lines.append(json.dumps({
                "key": song["key"], "judul": song.get("title"), "artis": song.get("artist"),
                "tag": normalize_tags(song.get("tags", []))[:6],
                "kemiripan_favorit": round(float(song.get("s_similar", 0)), 2),
                "kecocokan_tag": round(float(song.get("s_tag", 0)), 2),
                "popularitas": round(float(song.get("s_pop", 0)), 2),
            }, ensure_ascii=False))
        prompt = f"""Jelaskan dalam Bahasa Indonesia kenapa setiap lagu di bawah cocok untuk pendengar ini.
Suasana yang dicari: "{description or '(tidak diisi, berdasarkan lagu favorit)'}"
Tag suasana: {", ".join(mood_tags.get("lastfm_tags", []))}
Lagu favorit:
{_favorites_text(favorites)}

Daftar lagu rekomendasi (satu JSON per baris):
{chr(10).join(lines)}

Balas HANYA JSON: {{"explanations": [{{"key": "<salin key persis>", "reason": "1-2 kalimat"}}]}}
Aturan: satu penjelasan untuk SETIAP lagu, salin "key" persis, 1-2 kalimat pendek, sebut hubungannya dengan suasana atau lagu favorit.
{STYLE_RULES}"""
        data = self._generate_json(prompt)
        items = data.get("explanations") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ProviderError("Format explain_recommendations tidak sesuai.")
        valid_keys = {normalize_key(s["key"]): s["key"] for s in songs}
        result: dict[str, str] = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            original = valid_keys.get(normalize_key(item.get("key", "")))
            reason = " ".join(str(item.get("reason", "")).split())
            if original and reason:
                result[original] = reason[:400]
        if not result:
            raise ProviderError("Gemini tidak mengembalikan penjelasan yang cocok.")
        return result

    def summarize_taste(self, favorites: list[dict], results: list[dict], mood_tags: dict) -> str:
        top = "\n".join(f"- {s.get('title')} - {s.get('artist')} (tag: {', '.join(normalize_tags(s.get('tags', []))[:4])})"
                        for s in (results or [])[:10])
        prompt = f"""Tulis ringkasan selera musik pendengar ini dalam Bahasa Indonesia, 3-5 kalimat, spesifik ke lagu dan tag yang ada.
Lagu favorit:
{_favorites_text(favorites)}
Tag suasana sesi ini: {", ".join((mood_tags or {}).get("lastfm_tags", []))}
Rekomendasi teratas:
{top or "- (belum ada)"}

{STYLE_RULES}
Balas HANYA JSON: {{"summary": "paragraf 3-5 kalimat"}}"""
        data = self._generate_json(prompt)
        summary = data.get("summary") if isinstance(data, dict) else data if isinstance(data, str) else None
        summary = " ".join(str(summary or "").split())
        if len(summary) < 20:
            raise ProviderError("Ringkasan Gemini terlalu pendek.")
        return summary
