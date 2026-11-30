"""AI cadangan berbasis aturan kata kunci  -  NATALIA (branch feature/api-gemini-cache).

Dipakai saat Gemini tidak tersedia (tanpa key, kuota habis, server sibuk) dan di Mode Demo.
Deskripsi suasana dicocokkan dengan kamus kata kunci -> tag gaya Last.fm. Bila tidak ada yang dikenali,
mengembalikan list kosong (Recommender lalu memakai tag dari lagu favorit).
"""
from __future__ import annotations

import re

from core.config import MAX_MOOD_TAGS
from services.base import AIProvider

# kata kunci (Indonesia/Inggris) -> tag Last.fm
KEYWORDS: dict[str, list[str]] = {
    # aktivitas
    "belajar": ["study", "instrumental", "calm"], "study": ["study", "instrumental", "calm"],
    "fokus": ["focus", "instrumental", "study"], "konsentrasi": ["focus", "instrumental"],
    "kerja": ["focus", "instrumental"], "ngoding": ["focus", "electronic"], "coding": ["focus", "electronic"],
    "olahraga": ["workout", "energetic"], "gym": ["workout", "energetic"], "lari": ["workout", "upbeat"],
    "tidur": ["sleep", "ambient", "calm"], "perjalanan": ["road trip", "upbeat"], "roadtrip": ["road trip", "upbeat"],
    "nyetir": ["road trip", "upbeat"], "pesta": ["party", "dance"], "dansa": ["dance", "upbeat"],
    # suasana
    "tenang": ["calm", "chill"], "santai": ["chill", "mellow"], "rileks": ["chill", "calm"],
    "malam": ["mellow", "chill"], "hujan": ["rainy day", "mellow"], "sedih": ["sad", "melancholy"],
    "galau": ["sad", "heartbreak"], "patah hati": ["heartbreak", "sad"], "rindu": ["love songs", "mellow"],
    "romantis": ["romantic", "love songs"], "cinta": ["love songs", "romantic"],
    "semangat": ["energetic", "upbeat", "motivational"], "senang": ["upbeat", "pop"], "ceria": ["upbeat", "pop"],
    "nostalgia": ["nostalgia"], "kenangan": ["nostalgia", "mellow"],
    # genre / jenis lagu
    "rohani": ["christian", "worship", "gospel"], "pujian": ["worship", "praise", "christian"],
    "penyembahan": ["worship", "christian"], "worship": ["worship", "christian"], "gospel": ["gospel", "christian"],
    "kristen": ["christian", "worship"], "gereja": ["christian", "worship"],
    "jazz": ["jazz"], "rock": ["rock"], "pop": ["pop"], "indie": ["indie"], "folk": ["folk", "acoustic"],
    "akustik": ["acoustic"], "klasik": ["classical", "piano"], "piano": ["piano", "instrumental"],
    "elektronik": ["electronic"], "hip hop": ["hip hop", "rap"], "rap": ["rap", "hip hop"],
    "indonesia": ["indonesian"], "lagu indo": ["indonesian"],
}


class RuleBasedAI(AIProvider):
    name = "Berbasis aturan"

    def mood_to_tags(self, description: str) -> dict:
        text = " " + re.sub(r"[^\w\s-]", " ", str(description or "").lower()) + " "
        tags: list[str] = []
        seen: set[str] = set()
        for keyword, mapped in KEYWORDS.items():
            if f" {keyword} " in text:
                for tag in mapped:
                    if tag not in seen:
                        seen.add(tag)
                        tags.append(tag)
        return {"tags": tags[:MAX_MOOD_TAGS], "source": "rule"}
