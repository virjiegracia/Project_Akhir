"""AI berbasis aturan (fallback Gemini) - kamus kata kunci Indonesia/Inggris + template."""
from __future__ import annotations

import re

from core.algorithms import count_frequencies
from core.models import make_key, normalize_tags, normalize_text
from services.base import AIProvider

# kata kunci -> tag Last.fm. Urutan tag = prioritas.
KEYWORD_TAGS: dict[str, list[str]] = {
    "belajar": ["study", "chill", "lo-fi"], "study": ["study", "chill", "lo-fi"],
    "olahraga": ["workout", "energetic", "edm"], "gym": ["workout", "energetic", "edm"],
    "workout": ["workout", "energetic", "edm"], "lari": ["workout", "energetic", "upbeat"],
    "jogging": ["workout", "energetic", "upbeat"], "running": ["workout", "energetic", "upbeat"],
    "sedih": ["sad", "acoustic", "ballad"], "galau": ["sad", "acoustic", "ballad"],
    "patah hati": ["sad", "ballad", "acoustic"], "sad": ["sad", "acoustic", "ballad"],
    "senang": ["happy", "pop", "upbeat"], "bahagia": ["happy", "pop", "upbeat"],
    "gembira": ["happy", "pop", "upbeat"], "happy": ["happy", "pop", "upbeat"],
    "malam": ["night", "chill", "ambient"], "night": ["night", "chill", "ambient"],
    "fokus": ["focus", "instrumental"], "focus": ["focus", "instrumental"],
    "kerja": ["focus", "instrumental", "chill"], "coding": ["focus", "instrumental", "electronic"],
    "santai": ["chill", "relax"], "relax": ["chill", "relax"], "chill": ["chill", "relax"],
    "tenang": ["chill", "relax", "ambient"], "calm": ["chill", "relax", "ambient"],
    "romantis": ["romantic", "love"], "cinta": ["love", "romantic"], "romantic": ["romantic", "love"],
    "pesta": ["party", "dance"], "party": ["party", "dance"], "dansa": ["dance", "party"],
    "joget": ["dance", "party"], "semangat": ["energetic", "upbeat", "motivation"],
    "motivasi": ["motivation", "energetic"], "pagi": ["upbeat", "happy"], "morning": ["upbeat", "happy"],
    "tidur": ["sleep", "ambient", "relax"], "sleep": ["sleep", "ambient", "relax"],
    "hujan": ["chill", "acoustic", "sad"], "rain": ["chill", "acoustic", "sad"],
    "perjalanan": ["upbeat", "indie", "pop"], "road trip": ["upbeat", "indie", "rock"],
    "nyetir": ["upbeat", "rock", "pop"], "akustik": ["acoustic", "folk"], "acoustic": ["acoustic", "folk"],
    "piano": ["piano", "instrumental"], "jazz": ["jazz"], "rock": ["rock"], "pop": ["pop"],
    "edm": ["edm", "dance"], "lofi": ["lo-fi", "chill"], "lo-fi": ["lo-fi", "chill"],
    "indonesia": ["indonesian"], "k-pop": ["k-pop"], "kpop": ["k-pop"], "jepang": ["j-pop", "japanese"],
    # religi
    "rohani": ["gospel", "worship", "christian"], "gospel": ["gospel", "worship", "christian"],
    "worship": ["worship", "gospel", "christian"], "pujian": ["worship", "gospel", "christian"],
    "penyembahan": ["worship", "gospel", "christian"], "kristen": ["christian", "gospel", "worship"],
    "kristiani": ["christian", "gospel", "worship"], "christian": ["christian", "gospel", "worship"],
    "gereja": ["gospel", "worship", "christian"], "church": ["gospel", "worship", "christian"],
    "natal": ["christmas"], "christmas": ["christmas"], "religi": ["spiritual", "religious"],
    "islami": ["islamic", "nasheed"], "sholawat": ["islamic", "nasheed"], "nasyid": ["nasheed", "islamic"],
    # genre lain
    "dangdut": ["dangdut"], "keroncong": ["keroncong"], "metal": ["metal"], "punk": ["punk"],
    "hip hop": ["hip-hop", "rap"], "hiphop": ["hip-hop", "rap"], "rap": ["rap", "hip-hop"],
    "rnb": ["rnb", "soul"], "klasik": ["classical", "instrumental"], "classical": ["classical", "instrumental"],
    "reggae": ["reggae"], "blues": ["blues"], "country": ["country"], "indie": ["indie"], "folk": ["folk", "acoustic"],
}
GENRE_TAGS = {"lo-fi", "edm", "acoustic", "ballad", "pop", "ambient", "instrumental", "jazz", "rock",
              "indie", "folk", "piano", "electronic", "house", "hip-hop", "rnb", "k-pop", "j-pop",
              "classical", "soul", "indonesian", "gospel", "worship", "christian", "christmas", "islamic",
              "nasheed", "dangdut", "keroncong", "metal", "punk", "rap", "reggae", "blues", "country"}
FAST_TAGS = {"workout", "energetic", "edm", "party", "dance", "upbeat", "motivation"}
SLOW_TAGS = {"sad", "sleep", "study", "chill", "relax", "ambient", "night", "ballad", "focus"}
DEFAULT_TAGS = ["chill", "indie", "pop"]


def _contains_keyword(text: str, keyword: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(keyword)}(?![\w-])", text) is not None


def tags_from_text(description: str) -> list[str]:
    text = normalize_text(description)
    found: list[str] = []
    for keyword, tags in KEYWORD_TAGS.items():
        if _contains_keyword(text, keyword):
            for tag in tags:
                if tag not in found:
                    found.append(tag)
    return found


class RuleBasedAI(AIProvider):
    name = "AI berbasis aturan"
    is_demo = True

    def __init__(self) -> None:
        self._calls = 0

    @property
    def api_calls(self) -> int:
        return 0  # tidak memanggil API apa pun

    # ------------------------------------------------------------------ #
    def mood_to_tags(self, description: str, favorites: list[dict]) -> dict:
        self._calls += 1
        tags = tags_from_text(description)
        # Tambal dari favorit/default HANYA bila deskripsi tidak dikenali; kalau tidak, "rohani" bisa tercampur "pop".
        if not tags:
            fav_tags = [t for fav in favorites or [] for t in normalize_tags(fav.get("tags", []))]
            for tag in [t for t, _ in count_frequencies(fav_tags)] + DEFAULT_TAGS:
                if len(tags) >= 3:
                    break
                if tag not in tags:
                    tags.append(tag)
        tags = tags[:6]
        fast = sum(t in FAST_TAGS for t in tags)
        slow = sum(t in SLOW_TAGS for t in tags)
        tempo = "fast" if fast > slow else "slow" if slow > fast else "medium"
        return {
            "genres": [t for t in tags if t in GENRE_TAGS],
            "moods": [t for t in tags if t not in GENRE_TAGS],
            "tempo": tempo,
            "lastfm_tags": tags,
            "source": "aturan",
        }

    # ------------------------------------------------------------------ #
    def explain_one(self, song: dict, mood_tags: dict, favorites: list[dict]) -> str:
        mood_set = set(normalize_tags(mood_tags.get("lastfm_tags", [])))
        fav_set: set[str] = set()
        for fav in favorites or []:
            fav_set |= set(normalize_tags(fav.get("tags", [])))
        song_tags = normalize_tags(song.get("tags", []))
        mood_overlap = [t for t in song_tags if t in mood_set][:3]
        fav_overlap = [t for t in song_tags if t in fav_set - mood_set][:3]
        sentences: list[str] = []
        if mood_overlap:
            sentences.append(f"Tag-nya ({', '.join(mood_overlap)}) cocok dengan suasana yang kamu cari.")
        elif fav_overlap:
            sentences.append(f"Tag-nya ({', '.join(fav_overlap)}) sama dengan lagu favoritmu.")
        elif any(str(s).startswith("artis: ") for s in song.get("sources", [])):
            sentences.append(f"Dari {song.get('artist')}, salah satu artis yang mewakili jenis lagu yang kamu cari.")
        else:
            sentences.append("Tag-nya agak berbeda dari suasana yang kamu cari.")
        hits = int(song.get("similar_hits", 0) or 0)
        similar_to = [s.split(": ", 1)[1] for s in song.get("sources", []) if str(s).startswith("mirip: ")]
        if hits and favorites:
            if hits == 1 and similar_to:
                sentences.append(f'Menurut Last.fm mirip dengan "{similar_to[0]}".')
            elif hits == 1:
                sentences.append("Menurut Last.fm mirip dengan salah satu favoritmu.")
            else:
                sentences.append(f"Menurut Last.fm mirip dengan {hits} lagu favoritmu.")
        return " ".join(sentences)

    def explain_recommendations(self, description: str, mood_tags: dict, favorites: list[dict],
                                songs: list[dict]) -> dict[str, str]:
        self._calls += 1
        return {song.get("key") or make_key(song.get("artist"), song.get("title")):
                self.explain_one(song, mood_tags, favorites) for song in songs}

    # ------------------------------------------------------------------ #
    def summarize_taste(self, favorites: list[dict], results: list[dict], mood_tags: dict) -> str:
        self._calls += 1
        all_tags: list[str] = []
        for song in list(favorites or []) + list(results or []):
            all_tags.extend(normalize_tags(song.get("tags", [])))
        freq = count_frequencies(all_tags)
        mood_list = mood_tags.get("lastfm_tags", []) if mood_tags else []
        sentences = []
        if freq:
            top = [t for t, _ in freq[:3]]
            share = round(100 * sum(c for _, c in freq[:3]) / max(1, len(all_tags)))
            sentences.append(f"Tag yang paling sering muncul: {', '.join(top)} ({share}% dari semua tag).")
        else:
            sentences.append("Data tag masih sedikit.")
        if mood_list:
            sentences.append(f"Suasana yang dicari kali ini: {', '.join(mood_list[:4])}.")
        tempo = (mood_tags or {}).get("tempo", "medium")
        sentences.append(f"Tempo yang dicari {({'slow': 'pelan', 'fast': 'cepat'}).get(tempo, 'sedang')}.")
        artists = {normalize_text(s.get("artist")) for s in (results or []) if s.get("artist")}
        if results:
            avg = sum(float(s.get("score", 0) or 0) for s in results) / len(results)
            sentences.append(f"Hasilnya {len(results)} lagu dari {len(artists)} artis, rata-rata skor {avg * 100:.0f}%.")
        return " ".join(sentences)
