"""Bangun ulang ``data/demo_tracks.json`` untuk Mode Demo.

Lagu-lagunya nyata; angka ``listeners`` adalah PERKIRAAN skala Last.fm (bukan data live).
Daftar ``similar`` dihitung dari kemiripan tag (Jaccard berbobot) antarlagu di dataset,
sehingga Mode Demo meniru perilaku ``track.getSimilar`` (nilai ``match`` 0–1).

Jalankan:  python scripts/build_demo_data.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.algorithms import jaccard, merge_sort  # noqa: E402
from core.models import make_key  # noqa: E402

# (judul, artis, tag, perkiraan listeners)
TRACKS = [
    ("Holocene", "Bon Iver", ["indie folk", "folk", "chill", "acoustic", "night", "sad", "indie"], 1_650_000),
    ("Weightless", "Marconi Union", ["ambient", "relax", "chill", "instrumental", "focus", "study", "sleep"], 420_000),
    ("Sunset Lover", "Petit Biscuit", ["electronic", "chill", "chillwave", "night", "instrumental", "study"], 900_000),
    ("Awake", "Tycho", ["electronic", "chillwave", "instrumental", "focus", "study", "ambient"], 610_000),
    ("Aruarian Dance", "Nujabes", ["hip-hop", "jazz hop", "lo-fi", "instrumental", "study", "chill"], 700_000),
    ("An Ending (Ascent)", "Brian Eno", ["ambient", "instrumental", "relax", "night", "focus"], 520_000),
    ("Saman", "Ólafur Arnalds", ["classical", "piano", "ambient", "instrumental", "sad", "focus", "night"], 300_000),
    ("Nuvole Bianche", "Ludovico Einaudi", ["classical", "piano", "instrumental", "relax", "study", "focus"], 780_000),
    ("Kerala", "Bonobo", ["electronic", "downtempo", "chill", "night"], 450_000),
    ("Maria También", "Khruangbin", ["psychedelic", "funk", "chill", "instrumental"], 520_000),
    ("Apocalypse", "Cigarettes After Sex", ["dream pop", "night", "romantic", "chill", "slow"], 1_900_000),
    ("Anchor", "Novo Amor", ["indie folk", "acoustic", "sad", "relax", "folk"], 380_000),
    ("Motion Sickness", "Phoebe Bridgers", ["indie", "indie rock", "sad"], 1_100_000),
    ("Intro", "The xx", ["indie", "instrumental", "night", "electronic", "chill"], 1_400_000),
    ("Teardrop", "Massive Attack", ["trip-hop", "electronic", "night", "chill"], 1_700_000),
    ("Glimpse of Us", "Joji", ["sad", "ballad", "pop", "piano"], 1_300_000),
    ("Can We Kiss Forever?", "Kina", ["lo-fi", "chill", "romantic", "sad", "night"], 650_000),
    ("Death Bed", "Powfu", ["lo-fi", "sad", "hip-hop", "chill"], 900_000),
    ("Best Part", "Daniel Caesar", ["rnb", "romantic", "love", "chill", "soul"], 1_250_000),
    ("Pink + White", "Frank Ocean", ["rnb", "chill", "soul", "summer"], 1_600_000),
    ("Don't Know Why", "Norah Jones", ["jazz", "acoustic", "relax", "romantic", "chill"], 1_150_000),
    ("I Fall in Love Too Easily", "Chet Baker", ["jazz", "romantic", "love", "night", "relax"], 330_000),
    ("So What", "Miles Davis", ["jazz", "instrumental", "focus", "night"], 620_000),
    ("Clair de lune", "Claude Debussy", ["classical", "piano", "instrumental", "relax", "sleep", "night"], 690_000),
    ("Happy", "Pharrell Williams", ["pop", "happy", "upbeat", "dance", "soul"], 2_300_000),
    ("Levitating", "Dua Lipa", ["pop", "dance", "upbeat", "party", "disco"], 1_500_000),
    ("Blinding Lights", "The Weeknd", ["synthpop", "pop", "upbeat", "night", "energetic"], 2_400_000),
    ("As It Was", "Harry Styles", ["pop", "indie pop", "upbeat"], 1_700_000),
    ("Uptown Funk", "Mark Ronson", ["funk", "pop", "party", "dance", "happy", "upbeat"], 2_000_000),
    ("Firework", "Katy Perry", ["pop", "upbeat", "happy", "energetic"], 1_800_000),
    ("Shake It Off", "Taylor Swift", ["pop", "happy", "upbeat", "dance"], 1_900_000),
    ("Perfect", "Ed Sheeran", ["pop", "romantic", "love", "ballad", "acoustic"], 1_700_000),
    ("Shape of You", "Ed Sheeran", ["pop", "dance", "upbeat"], 2_200_000),
    ("Someone Like You", "Adele", ["pop", "sad", "ballad", "piano", "soul"], 2_100_000),
    ("when the party's over", "Billie Eilish", ["pop", "sad", "alternative", "night"], 1_400_000),
    ("Someone You Loved", "Lewis Capaldi", ["pop", "sad", "ballad", "piano"], 1_300_000),
    ("All of Me", "John Legend", ["pop", "romantic", "love", "ballad", "piano", "soul"], 1_600_000),
    ("Just the Way You Are", "Bruno Mars", ["pop", "romantic", "love", "happy"], 1_900_000),
    ("Viva La Vida", "Coldplay", ["rock", "alternative", "pop", "upbeat"], 2_500_000),
    ("Fix You", "Coldplay", ["alternative", "rock", "sad", "ballad"], 2_200_000),
    ("Wake Me Up", "Avicii", ["edm", "dance", "house", "upbeat", "energetic", "workout"], 1_800_000),
    ("Summer", "Calvin Harris", ["edm", "dance", "house", "summer", "upbeat", "party"], 1_100_000),
    ("Titanium", "David Guetta", ["edm", "dance", "energetic", "workout"], 1_500_000),
    ("Animals", "Martin Garrix", ["edm", "electro house", "workout", "energetic", "party"], 900_000),
    ("One More Time", "Daft Punk", ["house", "electronic", "dance", "party", "happy"], 1_900_000),
    ("Don't You Worry Child", "Swedish House Mafia", ["edm", "house", "dance", "upbeat", "energetic"], 1_100_000),
    ("Stronger", "Kanye West", ["hip-hop", "workout", "energetic", "rap"], 1_700_000),
    ("Lose Yourself", "Eminem", ["hip-hop", "rap", "workout", "energetic", "motivation"], 2_100_000),
    ("Till I Collapse", "Eminem", ["hip-hop", "rap", "workout", "energetic", "motivation"], 1_500_000),
    ("Eye of the Tiger", "Survivor", ["rock", "workout", "motivation", "energetic", "80s"], 1_300_000),
    ("Don't Stop Me Now", "Queen", ["rock", "classic rock", "happy", "upbeat", "energetic"], 2_000_000),
    ("Believer", "Imagine Dragons", ["rock", "alternative", "workout", "energetic"], 1_400_000),
    ("Numb", "Linkin Park", ["rock", "alternative", "nu metal", "energetic"], 2_300_000),
    ("Thunderstruck", "AC/DC", ["hard rock", "rock", "workout", "energetic"], 1_600_000),
    ("Mr. Brightside", "The Killers", ["indie rock", "rock", "upbeat", "energetic"], 2_600_000),
    ("Do I Wanna Know?", "Arctic Monkeys", ["indie rock", "rock", "night"], 2_400_000),
    ("HUMBLE.", "Kendrick Lamar", ["hip-hop", "rap", "workout", "energetic"], 1_600_000),
    ("God's Plan", "Drake", ["hip-hop", "rap", "chill"], 1_500_000),
    ("We Found Love", "Rihanna", ["pop", "dance", "edm", "party"], 1_600_000),
    ("Crazy in Love", "Beyoncé", ["rnb", "pop", "dance", "party", "love"], 1_700_000),
    ("Dreams", "Fleetwood Mac", ["classic rock", "rock", "chill", "70s"], 2_000_000),
    ("Chamber of Reflection", "Mac DeMarco", ["indie", "lo-fi", "chill", "night"], 1_200_000),
    ("The Less I Know the Better", "Tame Impala", ["psychedelic", "indie", "dance", "chill"], 2_300_000),
    ("Sofia", "Clairo", ["indie pop", "bedroom pop", "chill", "love"], 900_000),
    ("Loving Is Easy", "Rex Orange County", ["indie pop", "love", "happy", "romantic"], 800_000),
    ("Evaluasi", "Hindia", ["indonesian", "indie", "sad", "pop"], 60_000),
    ("Bertaut", "Nadin Amizah", ["indonesian", "folk", "acoustic", "sad", "ballad"], 55_000),
    ("Hati-Hati di Jalan", "Tulus", ["indonesian", "pop", "sad", "ballad"], 50_000),
    ("Zona Nyaman", "Fourtwnty", ["indonesian", "folk", "acoustic", "chill", "relax"], 40_000),
    ("To the Bone", "Pamungkas", ["indonesian", "pop", "romantic", "love", "acoustic"], 120_000),
    ("Summer", "Joe Hisaishi", ["soundtrack", "piano", "instrumental", "happy", "relax"], 400_000),
    ("夜に駆ける", "YOASOBI", ["j-pop", "japanese", "upbeat", "night", "pop"], 350_000),
    ("밤편지", "IU", ["k-pop", "korean", "ballad", "night", "acoustic", "romantic"], 150_000),
    ("Dynamite", "BTS", ["k-pop", "pop", "dance", "happy", "upbeat"], 900_000),
    ("Ditto", "NewJeans", ["k-pop", "pop", "chill"], 500_000),
    ("Solitude", "Jinsang", ["lo-fi", "hip-hop", "instrumental", "study", "chill"], 180_000),
    ("i'm closing my eyes", "potsu", ["lo-fi", "chill", "study", "instrumental"], 250_000),
    ("Clarity", "Zedd", ["edm", "dance", "energetic", "pop"], 1_200_000),
    ("Time", "Hans Zimmer", ["soundtrack", "instrumental", "focus", "epic", "ambient"], 1_000_000),
    ("Your Hand in Mine", "Explosions in the Sky", ["post-rock", "instrumental", "focus", "sad", "ambient"], 600_000),
]

SIMILAR_PER_TRACK = 12


def lastfm_url(artist: str, title: str) -> str:
    from urllib.parse import quote_plus

    return f"https://www.last.fm/music/{quote_plus(artist)}/_/{quote_plus(title)}"


def build() -> list[dict]:
    records = []
    for title, artist, tags, listeners in TRACKS:
        records.append({
            "title": title, "artist": artist, "tags": tags, "listeners": listeners,
            "url": lastfm_url(artist, title), "cover": None, "preview": None,
            "key": make_key(artist, title), "similar": [],
        })
    for rec in records:
        scored = []
        for other in records:
            if other is rec:
                continue
            sim = jaccard(rec["tags"], other["tags"])
            if other["artist"] == rec["artist"]:
                sim += 0.15
            if sim > 0.12:
                scored.append((sim, other["key"]))
        top = merge_sort(scored, key=lambda x: x[0], reverse=True)[:SIMILAR_PER_TRACK]
        best = top[0][0] if top else 1.0
        rec["similar"] = [{"key": key, "match": round(min(1.0, sim / best), 3)} for sim, key in top]
    return records


def main() -> None:
    records = build()
    out = ROOT / "data" / "demo_tracks.json"
    out.write_text(json.dumps({"version": 1, "note": "Listeners = perkiraan untuk Mode Demo.",
                               "tracks": records}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(records)} lagu ditulis ke {out}")


if __name__ == "__main__":
    main()
