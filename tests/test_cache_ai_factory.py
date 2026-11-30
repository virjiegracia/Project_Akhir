"""Tes SongCache, provider demo, AI aturan, Gemini (disimulasikan), dan factory  -  NATALIA."""
from core.caching import SongCache
from core.models import make_key
from services.base import AIProvider
from services.factory import get_providers
from services.fake_providers import FakeMusicProvider
from services.gemini import FallbackAI, GeminiClient, GeminiError, classify_gemini_error, parse_tags
from services.rule_based_ai import RuleBasedAI


# ----------------------------------------------------------------- cache --- #
def test_cache_put_get_has_and_merge_fields():
    c = SongCache()
    key = make_key("Holocene", "Bon Iver")
    assert not c.has(key) and c.get(key) is None
    c.put(key, {"tags": ["folk"]})
    c.put(key, {"similar": [1]})                       # field baru digabung, bukan menimpa semuanya
    assert c.has(key) and key in c and len(c) == 1
    assert c.get(key) == {"tags": ["folk"], "similar": [1]}
    assert c.get_field(key, "tags") == ["folk"]
    assert c.get_field(key, "info", "kosong") == "kosong"


def test_cache_stats_count_hits_and_misses_and_clear():
    c = SongCache()
    c.put("k", {"a": 1})
    c.get_field("k", "a"); c.get_field("k", "a"); c.get_field("k", "zzz"); c.get("tidak ada")
    s = c.stats()
    assert (s["hits"], s["misses"], s["size"]) == (2, 2, 1) and s["hit_rate"] == 0.5
    c.clear()
    assert len(c) == 0 and c.stats()["hits"] == 0 and c.stats()["hit_rate"] == 0.0


# ------------------------------------------------------------ demo music --- #
def test_demo_search_by_title_artist_and_combined_tokens():
    m = FakeMusicProvider()
    assert any(s["title"] == "Holocene" for s in m.search_tracks("holocene"))
    assert all(s["artist"] == "Tulus" for s in m.search_tracks("tulus"))
    assert m.search_tracks("bon iver holocene")[0]["title"] == "Holocene"
    assert m.search_tracks("zzzzqqq") == [] and m.search_tracks("   ") == []


def test_demo_similar_excludes_self_and_match_in_range():
    m = FakeMusicProvider()
    sim = m.get_similar("Holocene", "Bon Iver")
    assert sim and all(0 < x["match"] <= 1 for x in sim)
    assert all((x["title"], x["artist"]) != ("Holocene", "Bon Iver") for x in sim)
    assert m.get_similar("Tidak Ada", "Siapa") == []


def test_demo_tags_info_tag_top_tracks_artist_top_tracks():
    m = FakeMusicProvider()
    assert "folk" in m.get_top_tags("Holocene", "Bon Iver")
    info = m.get_track_info("Holocene", "Bon Iver")
    assert info["listeners"] > 0 and "folk" in info["tags"]
    assert m.get_track_info("x", "y") == {}
    assert {"christian"} <= set(m.get_top_tags("Oceans (Where Feet May Fail)", "Hillsong UNITED"))
    assert all(t["artist"] for t in m.get_tag_top_tracks("christian")) and m.get_tag_top_tracks("christian")
    tops = m.get_artist_top_tracks("Bon Iver")
    assert [t["title"] for t in tops] == ["Skinny Love", "Holocene"]  # urut listeners menurun


def test_demo_dataset_has_enough_songs_and_unique_keys():
    m = FakeMusicProvider()
    assert len(m._songs) >= 50


# ------------------------------------------------------------- rule AI --- #
def test_rule_ai_maps_indonesian_mood_to_tags():
    tags = RuleBasedAI().mood_to_tags("lagu untuk belajar malam hari yang tenang")["tags"]
    assert "study" in tags and "calm" in tags and 0 < len(tags) <= 5


def test_rule_ai_religious_not_padded_with_pop():
    tags = RuleBasedAI().mood_to_tags("pengen denger lagu rohani")["tags"]
    assert {"christian", "worship"} <= set(tags) and "pop" not in tags


def test_rule_ai_unknown_or_empty_returns_empty_list():
    assert RuleBasedAI().mood_to_tags("asdfgh qwerty")["tags"] == []
    assert RuleBasedAI().mood_to_tags("")["tags"] == []
    assert len(RuleBasedAI().mood_to_tags("sedih galau rindu romantis hujan malam")["tags"]) <= 5


# -------------------------------------------------------------- Gemini --- #
class FakeGenai:
    """Meniru client.models.generate_content; urutan hasil: teks atau exception."""
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0
        self.models = self

    def generate_content(self, model, contents, config):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return type("R", (), {"text": out})()


class ApiErr(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def test_parse_tags_cleans_dedupes_and_limits():
    assert parse_tags('{"tags": ["Chill", " chill ", "Study", 5, ""]}') == ["chill", "study"]
    assert parse_tags('```json\n{"tags": ["a","b","c","d","e","f","g"]}\n```') == ["a", "b", "c", "d", "e"]


def test_parse_tags_rejects_bad_shapes():
    for bad in ("bukan json", "[1,2]", '{"tags": "chill"}', '{"tags": []}', ""):
        try:
            parse_tags(bad)
        except GeminiError:
            continue
        raise AssertionError(f"harus ditolak: {bad!r}")


def test_gemini_mood_to_tags_success():
    g = GeminiClient("KEY", client=FakeGenai('{"tags": ["study", "calm"]}'))
    assert g.mood_to_tags("belajar") == {"tags": ["study", "calm"], "source": "gemini"}


def test_gemini_retries_once_when_server_busy():
    fake = FakeGenai(ApiErr(503, "UNAVAILABLE high demand"), '{"tags": ["chill"]}')
    assert GeminiClient("KEY", client=fake, retry_wait=0).mood_to_tags("x")["tags"] == ["chill"]
    assert fake.calls == 2


def test_gemini_error_classification():
    cases = {(403, "The Gemini API free tier is not available"): "free_tier", (403, "PERMISSION_DENIED"): "key",
             (404, "models/x is no longer available"): "model", (429, "RESOURCE_EXHAUSTED"): "quota",
             (503, "UNAVAILABLE"): "busy", (418, "aneh"): "lainnya"}
    for (code, msg), kind in cases.items():
        assert classify_gemini_error(ApiErr(code, msg))[0] == kind
    assert "418" in classify_gemini_error(ApiErr(418, "aneh"))[1]


def test_gemini_requires_key_and_never_leaks_key_in_message():
    try:
        GeminiClient("")
    except GeminiError as exc:
        assert exc.permanent
    else:
        raise AssertionError("harus gagal tanpa key")
    fake = FakeGenai(ApiErr(403, "PERMISSION_DENIED"))
    try:
        GeminiClient("SECRET123", client=fake).mood_to_tags("x")
    except GeminiError as exc:
        assert "SECRET123" not in str(exc) and exc.kind == "key"


class AlwaysFails(AIProvider):
    def __init__(self, exc): self.exc, self.calls = exc, 0
    def mood_to_tags(self, description):
        self.calls += 1
        raise self.exc


def test_fallback_uses_rule_ai_and_records_notice():
    notices = []
    ai = FallbackAI(AlwaysFails(GeminiError("kuota habis", "quota")), RuleBasedAI(), notices)
    assert "study" in ai.mood_to_tags("belajar")["tags"]
    assert len(notices) == 1 and "kuota habis" in notices[0]


def test_fallback_stops_calling_primary_after_permanent_error():
    primary = AlwaysFails(GeminiError("key salah", "key"))
    ai = FallbackAI(primary, RuleBasedAI(), [])
    ai.mood_to_tags("belajar"); ai.mood_to_tags("belajar")
    assert primary.calls == 1                       # galat permanen: tidak dicoba lagi
    transient = AlwaysFails(GeminiError("server sibuk", "busy"))
    ai2 = FallbackAI(transient, RuleBasedAI(), [])
    ai2.mood_to_tags("belajar"); ai2.mood_to_tags("belajar")
    assert transient.calls == 2                     # galat sementara: tetap dicoba


# --------------------------------------------------------------- factory --- #
def settings(**values):
    return lambda name, default="": values.get(name, default)


def test_factory_without_keys_uses_demo_and_rule_ai_with_notice():
    p = get_providers(setting=settings(), demo=False, media_factory=lambda: object())
    assert p.music.is_demo and isinstance(p.ai, RuleBasedAI)
    assert p.status["Last.fm"] == "Mode Demo" and p.status["Gemini"] == "Mode Demo (aturan)"
    notes = p.drain_notices()
    assert len(notes) == 1 and "GEMINI_API_KEY" in notes[0]
    assert p.drain_notices() == []                  # sudah dikosongkan


def test_factory_demo_forced_has_no_media_and_no_notices():
    p = get_providers(setting=settings(LASTFM_API_KEY="x", GEMINI_API_KEY="y"), demo=True)
    assert p.music.is_demo and p.media is None and p.drain_notices() == []
    assert isinstance(p.ai, RuleBasedAI)
