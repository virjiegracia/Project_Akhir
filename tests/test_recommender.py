"""Tes pipeline rekomendasi end-to-end  -  GIAN."""
from core.models import ValidationError, make_key
from core.recommender import RecommendationError, Recommender
from tests.helpers import FakeCache, Prov, StubAI, StubMedia, StubMusic, catalog
from services.base import ServiceError

FAV = [{"title": "Fav", "artist": "A", "key": make_key("Fav", "A")}]


def run(top_n=5, description="", favorites=FAV, ai=None, media=None, music=None, cache=None):
    rec = Recommender(Prov(music or catalog(), ai=ai, media=media), cache=cache or FakeCache())
    return rec.recommend(description, favorites, top_n)


def test_favorites_only_excludes_favorite_no_duplicates_sorted_desc():
    results, meta = run()
    titles = [r["title"] for r in results]
    assert "Fav" not in titles and len(titles) == len(set(titles)) == 3
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True) and all(0 <= s <= 1 for s in scores)
    assert titles[0] == "S1"                                          # paling mirip (0.9) & tag identik
    assert meta["n_favorites"] == 1 and meta["elapsed"] >= 0


def test_top_n_limits_results_and_fewer_candidates_returns_fewer():
    assert len(run(top_n=5)[0]) == 3                                 # kandidat hanya 3 -> 3 hasil
    many = {("Fav", "A"): [(f"T{i}", "X", 0.9 - i * 0.05) for i in range(12)]}
    songs = {("Fav", "A"): (1, ["chill"]), **{(f"T{i}", "X"): (100 * (12 - i), ["chill"]) for i in range(12)}}
    results, _ = run(top_n=5, music=StubMusic(similar=many, songs=songs))
    assert len(results) == 5 and [r["title"] for r in results][0] == "T0"


def test_result_has_score_breakdown_and_cover_fields():
    r = run(media=StubMedia())[0][0]
    for field in ("s_similar", "s_tag", "s_pop", "score", "tags", "listeners", "cover_url", "preview_url"):
        assert field in r
    assert r["cover_url"].startswith("http://c/")
    no_media = run()[0][0]
    assert no_media["cover_url"] is None and no_media["preview_url"] is None


def test_mood_only_uses_ai_tags_and_filters_to_matching():
    results, meta = run(description="belajar malam", favorites=[], ai=StubAI(["study", "calm"]))
    assert [r["title"] for r in results] == ["Study"]                # S2 bertag 'chill' -> tersaring
    assert all({"study", "calm"} & set(r["tags"]) for r in results)  # hanya lagu yang tagnya cocok
    assert meta["mood_tags"] == ["study", "calm"] and any("Hanya 1 lagu" in n for n in meta["notices"])


def test_mood_without_match_keeps_candidates_and_adds_notice():
    results, meta = run(description="x", ai=StubAI(["tidakada"]))
    assert results and any("tidak ada lagu" in n.lower() for n in meta["notices"])


def test_unknown_mood_without_favorites_raises_recommendation_error():
    try:
        run(description="asdf", favorites=[], ai=StubAI([]))
    except RecommendationError:
        return
    raise AssertionError("harus RecommendationError")


def test_unknown_mood_with_favorites_still_works_with_notice():
    results, meta = run(description="asdf", ai=StubAI([]))
    assert results and any("tidak dikenali" in n for n in meta["notices"])


def test_ai_failure_is_not_fatal_when_favorites_exist():
    results, meta = run(description="x", ai=StubAI(error=ServiceError("Gemini mati")))
    assert results and any("Gemini mati" in n for n in meta["notices"])


def test_validation_errors():
    cases = [dict(description="", favorites=[]), dict(description="x" * 501),
             dict(top_n=2), dict(top_n=99), dict(favorites=FAV * 21)]
    for kwargs in cases:
        try:
            run(**kwargs)
        except ValidationError:
            continue
        raise AssertionError(f"harus ValidationError: {list(kwargs)}")


def test_service_failure_everywhere_raises_recommendation_error_with_reason():
    try:
        run(music=StubMusic(fail=True))
    except RecommendationError as exc:
        assert "Last.fm offline" in str(exc)
        return
    raise AssertionError("harus RecommendationError")


def test_cache_reduces_api_calls_on_second_run():
    cache, music = FakeCache(), catalog()
    run(music=music, cache=cache)
    first = music.calls
    _, meta = run(music=music, cache=cache)
    assert music.calls == first and meta["api_calls"] == 0 and meta["cache_hits"] > 0
    _, meta3 = run(music=music, cache=cache)
    assert meta3["cache_hits"] == meta["cache_hits"]                 # dihitung per permintaan, bukan kumulatif


def test_progress_callback_is_monotonic_and_finishes_at_1():
    seen = []
    Recommender(Prov(catalog()), cache=FakeCache()).recommend("", FAV, 5, progress_cb=lambda f, t: seen.append(f))
    assert seen and seen[-1] == 1.0 and all(0 <= f <= 1 for f in seen)
    assert all(a <= b for a, b in zip(seen, seen[1:]))


def test_popularity_does_not_beat_similarity_alone():
    """Lagu sangat populer tetapi tag tak cocok (Pop) tidak boleh mengalahkan lagu yang jauh lebih mirip (S1)."""
    titles = [r["title"] for r in run()[0]]
    assert titles.index("S1") < titles.index("Pop")
