"""Tes penjelasan AI di pipeline rekomendasi (Fitur 5)  -  GIAN."""
from core.models import make_key
from core.recommender import Recommender
from services.base import AIProvider, ServiceError
from tests.helpers import FakeCache, Prov, StubAI, catalog

FAV = [{"title": "Fav", "artist": "A", "key": make_key("Fav", "A")}]


def run(ai, description="", favorites=FAV, top_n=5):
    return Recommender(Prov(catalog(), ai=ai), cache=FakeCache()).recommend(description, favorites, top_n)


def test_every_result_gets_reason_and_source_from_one_batch_call():
    ai = StubAI()
    results, meta = run(ai)
    assert len(ai.explain_calls) == 1                                  # satu panggilan untuk semua lagu
    assert all(r["reason"] == f"alasan {r['title']}" and r["reason_source"] == "stub" for r in results)
    assert meta["n_explained"] == len(results) == 3


def test_payload_carries_evidence_similar_to_and_shared_tags():
    ai = StubAI()
    run(ai)
    context, songs = ai.explain_calls[0]
    s1 = next(s for s in songs if s["title"] == "S1")
    assert s1["similar_to"] == ["Fav"] and "chill" in s1["shared_tags"] and 0 <= s1["score"] <= 1
    assert context["favorites"] == ["Fav"] and context["description"] == ""
    pop = next(s for s in songs if s["title"] == "Pop")
    assert pop["shared_tags"] == []                                    # tag 'pop' tak ada di favorit -> tidak dikarang


def test_context_includes_mood_tags_and_description():
    ai = StubAI(tags=["study"])
    run(ai, description="belajar", favorites=[])
    context, songs = ai.explain_calls[0]
    assert context["mood_tags"] == ["study"] and context["description"] == "belajar"
    assert songs[0]["shared_tags"] == ["study"] and songs[0]["similar_to"] == []


def test_partial_explanations_leave_other_songs_without_reason():
    k = make_key("S1", "X")
    results, meta = run(StubAI(explain_map={k: {"text": "hanya ini", "source": "gemini"}}))
    by_title = {r["title"]: r for r in results}
    assert by_title["S1"]["reason"] == "hanya ini" and by_title["S1"]["reason_source"] == "gemini"
    assert by_title["S2"]["reason"] is None and meta["n_explained"] == 1


def test_service_error_in_explain_keeps_results_and_adds_notice():
    results, meta = run(StubAI(explain_error=ServiceError("Gemini mati")))
    assert len(results) == 3 and all(r["reason"] is None for r in results)
    assert any("Gemini mati" in n for n in meta["notices"]) and meta["n_explained"] == 0


def test_unexpected_error_in_explain_does_not_break_pipeline():
    results, meta = run(StubAI(explain_error=RuntimeError("bug")))
    assert len(results) == 3 and any("Penjelasan AI" in n for n in meta["notices"])


def test_malformed_items_from_ai_are_ignored():
    keys = [make_key(t, a) for t, a in (("S1", "X"), ("S2", "Y"), ("Pop", "Z"))]
    bad = {keys[0]: "teks polos", keys[1]: {"text": "   ", "source": "x"}, keys[2]: {"source": "x"}}
    results, meta = run(StubAI(explain_map=bad))
    assert all(r["reason"] is None for r in results) and meta["n_explained"] == 0


def test_ai_without_explain_support_still_works():
    class OnlyTags(AIProvider):
        def mood_to_tags(self, description): return {"tags": []}
    results, meta = run(OnlyTags())
    assert len(results) == 3 and all(r["reason"] is None and r["reason_source"] is None for r in results)
    assert meta["n_explained"] == 0


def test_explanation_does_not_change_ranking():
    plain, _ = run(StubAI(explain_map={}))
    explained, _ = run(StubAI())
    assert [r["key"] for r in plain] == [r["key"] for r in explained]


def test_progress_still_monotonic_with_explain_step():
    seen = []
    Recommender(Prov(catalog(), ai=StubAI()), cache=FakeCache()).recommend("", FAV, 5, progress_cb=lambda f, t: seen.append((f, t)))
    fractions = [f for f, _ in seen]
    assert fractions[-1] == 1.0 and all(a <= b for a, b in zip(fractions, fractions[1:]))
    assert any("penjelasan" in t.lower() for _, t in seen)
