"""Provider & cache palsu untuk tes algoritma/recommender  -  GIAN (tanpa ketergantungan ke branch lain)."""
from services.base import AIProvider, MediaProvider, MusicDataProvider, ServiceError


class FakeCache:
    """Meniru antarmuka SongCache: has/get/put/get_field/stats."""
    def __init__(self):
        self.d, self.hits, self.misses = {}, 0, 0

    def has(self, key): return key in self.d
    def get(self, key): return self.d.get(key)
    def put(self, key, data): self.d.setdefault(key, {}).update(data)

    def get_field(self, key, field, default=None):
        if key in self.d and field in self.d[key]:
            self.hits += 1
            return self.d[key][field]
        self.misses += 1
        return default

    def stats(self): return {"size": len(self.d), "hits": self.hits, "misses": self.misses, "hit_rate": 0.0}


class StubMusic(MusicDataProvider):
    """Katalog kecil. similar: {(judul, artis): [(judul, artis, match)]}. songs: {(judul, artis): (listeners, tags)}."""
    def __init__(self, similar=None, songs=None, tag_tracks=None, fail=False):
        self.similar, self.songs, self.tag_tracks, self.fail = similar or {}, songs or {}, tag_tracks or {}, fail
        self.calls = 0

    def _tick(self):
        self.calls += 1
        if self.fail:
            raise ServiceError("Last.fm offline")

    def search_tracks(self, query, limit=10): return []
    def get_artist_top_tracks(self, artist, limit=10): return []

    def get_similar(self, title, artist, limit=30):
        self._tick()
        return [{"title": t, "artist": a, "match": m} for t, a, m in self.similar.get((title, artist), [])]

    def get_top_tags(self, title, artist, limit=8):
        self._tick()
        return list(self.songs.get((title, artist), (0, []))[1])

    def get_track_info(self, title, artist):
        self._tick()
        if (title, artist) not in self.songs:
            return {}
        listeners, tags = self.songs[(title, artist)]
        return {"title": title, "artist": artist, "listeners": listeners, "tags": list(tags)}

    def get_tag_top_tracks(self, tag, limit=20):
        self._tick()
        return [{"title": t, "artist": a} for t, a in self.tag_tracks.get(tag, [])]


class StubAI(AIProvider):
    """mood_to_tags + explain palsu. explain_map: {key: teks}; None = jelaskan semua lagu dengan 'alasan <judul>'."""
    def __init__(self, tags=None, error=None, explain_map=None, explain_error=None):
        self.tags, self.error, self.explain_map, self.explain_error = tags or [], error, explain_map, explain_error
        self.explain_calls = []

    def mood_to_tags(self, description):
        if self.error:
            raise self.error
        return {"tags": list(self.tags)}

    def explain(self, context, songs):
        self.explain_calls.append((context, songs))
        if self.explain_error:
            raise self.explain_error
        if self.explain_map is None:
            return {s["key"]: {"text": f"alasan {s['title']}", "source": "stub"} for s in songs}
        return {k: v for k, v in self.explain_map.items()}


class StubMedia(MediaProvider):
    def get_media(self, title, artist):
        return {"cover_url": f"http://c/{title}.jpg", "preview_url": f"http://p/{title}.mp3", "duration": 30}


class Prov:
    def __init__(self, music, ai=None, media=None):
        self.music, self.ai, self.media = music, ai or StubAI(), media


def catalog():
    """Favorit: (Fav, A). Mirip: S1 (0.9), S2 (0.5), Pop (0.4, sangat populer, tag tak cocok)."""
    songs = {("Fav", "A"): (100, ["chill", "indie"]),
             ("S1", "X"): (1_000, ["chill", "indie"]),
             ("S2", "Y"): (50_000, ["chill"]),
             ("Pop", "Z"): (9_000_000, ["pop"]),
             ("Study", "Q"): (500, ["study", "calm"])}
    similar = {("Fav", "A"): [("S1", "X", 0.9), ("S2", "Y", 0.5), ("Pop", "Z", 0.4), ("Fav", "A", 1.0)]}
    return StubMusic(similar=similar, songs=songs, tag_tracks={"study": [("Study", "Q"), ("S2", "Y")]})
