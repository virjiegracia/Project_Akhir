import pytest

from core.browse import browse, collect_tags
from core.data_structures import SongCache
from core.models import loose_key, make_key
from core.recommender import RecommendationError, Recommender, build_taste_summary, recommend
from core.search import search_songs
from core.validators import ValidationError, parse_favorites_csv
from core.config import SAMPLE_CSV_PATH, Settings
from services.base import AIProvider, ProviderError
from services.factory import FallbackAI, Providers, get_providers
from services.fake_providers import FakeMediaProvider, FakeMusicProvider
from services.rule_based_ai import RuleBasedAI, tags_from_text

STUDY_FAVS = [
    {"title": "Holocene", "artist": "Bon Iver"},
    {"title": "Weightless", "artist": "Marconi Union"},
    {"title": "Sunset Lover", "artist": "Petit Biscuit"},
]


def _assert_valid_results(results, favorites, top_n):
    fav_keys = {make_key(f["artist"], f["title"]) for f in favorites}
    fav_loose = {loose_key(f["artist"], f["title"]) for f in favorites}
    keys = [r["key"] for r in results]
    assert 0 < len(results) <= top_n
    assert len(keys) == len(set(keys)), "tidak boleh ada duplikat"
    assert not (set(keys) & fav_keys), "favorit tidak boleh muncul"
    assert not ({loose_key(r["artist"], r["title"]) for r in results} & fav_loose)
    scores = [r["score"] for r in results]
    assert all(scores[i] >= scores[i + 1] for i in range(len(scores) - 1)), "harus terurut menurun"
    for r in results:
        assert 0.0 <= r["score"] <= 1.0
        assert r["score"] == pytest.approx(0.5 * r["s_similar"] + 0.3 * r["s_tag"] + 0.2 * r["s_pop"], abs=1e-5)
        assert r["reason"], "setiap lagu harus punya penjelasan"


def test_end_to_end_study_scenario(demo_providers):
    progress = []
    results, meta = recommend("lagu untuk belajar malam hari yang tenang", STUDY_FAVS, 10, demo_providers,
                              progress_cb=lambda f, t: progress.append((f, t)))
    _assert_valid_results(results, STUDY_FAVS, 10)
    assert {"study", "night"} <= set(meta["mood_tags"]["lastfm_tags"])
    assert meta["n_candidates"] > 10 and meta["api_calls"] > 0
    assert progress[-1][0] == 1.0
    assert [r["rank"] for r in results] == list(range(1, len(results) + 1))
    top_tags = set().union(*(set(r["tags"]) for r in results[:5]))
    assert top_tags & {"chill", "study", "ambient", "instrumental", "night", "lo-fi", "focus", "relax"}


def test_end_to_end_workout_csv_top15(demo_providers):
    favs = parse_favorites_csv(SAMPLE_CSV_PATH.read_bytes()).valid
    results, meta = recommend("semangat olahraga pagi", favs, 15, demo_providers)
    _assert_valid_results(results, favs, 15)
    assert "workout" in meta["mood_tags"]["lastfm_tags"]
    assert meta["mood_tags"]["tempo"] == "fast"


def test_favorites_only_without_description(demo_providers):
    results, meta = recommend("", STUDY_FAVS[:2], 5, demo_providers)
    _assert_valid_results(results, STUDY_FAVS[:2], 5)
    assert meta["mood_tags"]["source"] == "favorit" and meta["mood_tags"]["lastfm_tags"]


def test_description_only_without_favorites(demo_providers):
    results, _ = recommend("lagu pesta dansa", [], 8, demo_providers)
    assert 0 < len(results) <= 8
    assert all(r["s_similar"] == 0 for r in results)


def test_unknown_favorite_is_skipped_with_notice(demo_providers):
    favs = STUDY_FAVS[:1] + [{"title": "Lagu Yang Tidak Ada", "artist": "Artis Fiktif"}]
    results, meta = recommend("belajar", favs, 5, demo_providers)
    assert results
    assert any("tidak ditemukan" in n for n in meta["notices"])


def test_non_latin_favorite(demo_providers):
    favs = [{"title": "夜に駆ける", "artist": "YOASOBI"}, {"title": "밤편지", "artist": "IU"}]
    results, _ = recommend("", favs, 5, demo_providers)
    _assert_valid_results(results, favs, 5)


def test_validation_errors(demo_providers):
    with pytest.raises(ValidationError):
        recommend("", [], 10, demo_providers)
    with pytest.raises(ValidationError):
        recommend("belajar", [], 99, demo_providers)


def test_no_candidates_raises(demo_providers):
    with pytest.raises(RecommendationError):
        recommend("", [{"title": "Tidak Ada", "artist": "Siapa"}], 5, demo_providers)


def test_cache_reduces_api_calls_on_repeat(demo_providers):
    cache = SongCache()
    rec = Recommender(demo_providers, cache=cache)
    _, first = rec.recommend("belajar malam", STUDY_FAVS, 10)
    _, second = rec.recommend("belajar malam", STUDY_FAVS, 10)
    assert second["api_calls"] < first["api_calls"]
    assert second["cache_hits"] > first["cache_hits"]


class BrokenAI(AIProvider):
    name = "Gemini"

    @property
    def api_calls(self):
        return 0

    def mood_to_tags(self, *a, **k):
        raise ProviderError("simulasi gagal")

    def explain_recommendations(self, *a, **k):
        raise ProviderError("simulasi gagal")

    def summarize_taste(self, *a, **k):
        raise ProviderError("simulasi gagal")


def test_ai_fallback_runs():
    notices: list[str] = []
    providers = Providers(music=FakeMusicProvider(), media=FakeMediaProvider(),
                          ai=FallbackAI(BrokenAI(), RuleBasedAI(), notices), settings=Settings(), notices=notices)
    results, meta = recommend("belajar malam", STUDY_FAVS, 10, providers)
    _assert_valid_results(results, STUDY_FAVS, 10)
    assert meta["mood_tags"]["source"] == "aturan"
    assert any("cadangan" in n for n in meta["notices"])
    assert providers.status()["gemini"] == "fallback"
    assert build_taste_summary(providers, STUDY_FAVS, results, meta["mood_tags"])


def test_rule_based_ai_keywords_and_summary():
    assert tags_from_text("lagu untuk belajar malam hari yang tenang")[:3] == ["study", "chill", "lo-fi"]
    ai = RuleBasedAI()
    mood = ai.mood_to_tags("gym", [])
    assert 3 <= len(mood["lastfm_tags"]) <= 6 and mood["tempo"] == "fast"
    mood = ai.mood_to_tags("xyz tanpa kata kunci", [])
    assert len(mood["lastfm_tags"]) == 3
    summary = ai.summarize_taste(STUDY_FAVS, [{"title": "a", "artist": "b", "tags": ["chill"], "score": 0.5}], mood)
    assert 3 <= summary.count(".") <= 6


def test_factory_without_keys_is_demo(tmp_path):
    env = tmp_path / ".env"
    env.write_text("LASTFM_API_KEY=\nGEMINI_API_KEY=\nTUNEMATCH_DEMO=1\n")
    settings = Settings.load(env_path=env, use_secrets=False)
    providers = get_providers(settings)
    assert providers.status() == {"lastfm": "demo", "gemini": "demo", "deezer": "demo"}
    assert "api_key" not in repr(settings).lower() or "***" in repr(settings)


def test_settings_repr_hides_keys():
    settings = Settings(lastfm_api_key="rahasia123", gemini_api_key="rahasia456")
    assert "rahasia" not in repr(settings) and "rahasia" not in str(settings.describe())


def test_search_and_browse(demo_providers):
    results, error = search_songs(demo_providers, "coldplay")
    assert error is None and {r["title"] for r in results} == {"Viva La Vida", "Fix You"}
    assert search_songs(demo_providers, "x")[1]
    assert search_songs(demo_providers, "zzzzzz")[1]

    recs, _ = recommend("belajar malam", STUDY_FAVS, 15, demo_providers)
    tags = collect_tags(recs)
    filtered = browse(recs, tags=[tags[0]], sort_label="Judul", descending=False)
    assert filtered and all(tags[0] in r["tags"] for r in filtered)
    titles = [r["title"].casefold() for r in filtered]
    assert titles == [t for t in sorted(titles)]
    first_letter = recs[0]["title"][0]
    found = browse(recs, query=first_letter, mode="Prefix")
    assert recs[0] in found
    assert browse(recs, query=recs[0]["title"], mode="Persis")[0]["title"] == recs[0]["title"]


def test_religious_mood_not_padded_with_pop(demo_providers):
    mood = RuleBasedAI().mood_to_tags("pengen denger lagu rohani", [{"tags": ["pop", "sad"]}])
    assert {"gospel", "worship"} <= set(mood["lastfm_tags"]) and "pop" not in mood["lastfm_tags"]
    # data demo tidak punya lagu rohani -> pengguna diberi tahu, bukan diam-diam dapat pop
    _, meta = recommend("lagu rohani", [{"title": "Hati-Hati di Jalan", "artist": "Tulus"}], 5, demo_providers)
    assert any("gospel" in n for n in meta["notices"])


def test_mood_filters_results_to_matching_tags(demo_providers):
    results, meta = recommend("lagu pesta dansa", STUDY_FAVS, 10, demo_providers)
    mood = set(meta["mood_tags"]["lastfm_tags"])
    assert results and all(mood & set(r["tags"]) for r in results)


def test_search_by_artist_name_returns_that_artists_songs(demo_providers):
    results, error = search_songs(demo_providers, "tulus")
    assert error is None and results[0]["artist"] == "Tulus"


def test_seed_artists_from_ai_drive_results():
    class SeedAI(RuleBasedAI):
        def mood_to_tags(self, description, favorites):
            return {**super().mood_to_tags(description, favorites), "artists": ["Tulus", "Hindia", "Artis Fiktif"]}

    providers = Providers(music=FakeMusicProvider(), media=FakeMediaProvider(), ai=SeedAI(),
                          settings=Settings(force_demo=True))
    results, meta = recommend("lagu indonesia yang galau", STUDY_FAVS, 10, providers)
    assert results and {r["artist"] for r in results} <= {"Tulus", "Hindia"}
    assert all(r["reason"] for r in results)
