from core.caching import SongCache
from core.recommender import Recommender
from services.base import AIProvider
from services.factory import Providers
from services.lastfm import LastFMClient
from services.rule_based_ai import RuleBasedAI


class FakeResp:
    status_code = 200

    def __init__(self, data): self._data = data
    def json(self): return self._data


def track(name, artist, **extra): return {"name": name, "artist": {"name": artist}, **extra}


class RoutingSession:
    """Meniru Last.fm: membalas sesuai parameter 'method'; menghitung panggilan per method."""
    SIMILAR = {"similartracks": {"track": [track("Skinny Love", "Bon Iver", match="0.9"),
                                           track("Re: Stacks", "Bon Iver", match="0.7"),
                                           track("Hati-Hati di Jalan", "Tulus", match="0.3")]}}
    INFO = {"Skinny Love": (900_000, ["folk", "sad"]), "Re: Stacks": (300_000, ["folk", "chill"]),
            "Hati-Hati di Jalan": (500_000, ["pop", "sad"]), "Holocene": (800_000, ["folk", "chill"])}

    def __init__(self): self.counts = {}

    def get(self, url, params=None, timeout=None):
        method = params["method"]
        self.counts[method] = self.counts.get(method, 0) + 1
        if method == "track.getSimilar":
            return FakeResp(self.SIMILAR)
        if method == "track.getTopTags":
            return FakeResp({"toptags": {"tag": [{"name": "Folk"}, {"name": "Chill"}]}})
        if method == "tag.getTopTracks":
            return FakeResp({"tracks": {"track": [track("Skinny Love", "Bon Iver")]}})
        if method == "track.getInfo":
            listeners, tags = self.INFO[params["track"]]
            return FakeResp({"track": track(params["track"], "?", listeners=str(listeners),
                                            toptags={"tag": [{"name": t} for t in tags]})})
        return FakeResp({"error": 6, "message": "tidak ada"})


def make_recommender(ai=None):
    session = RoutingSession()
    music = LastFMClient("KEY", session=session, min_interval=0, retry_wait=0)
    return Recommender(Providers(music=music, ai=ai or RuleBasedAI()), cache=SongCache()), session


FAV = [{"title": "Holocene", "artist": "Bon Iver"}]


def test_real_lastfm_client_through_pipeline_with_rule_explanations():
    rec, _ = make_recommender()
    results, meta = rec.recommend("", FAV, 5)
    titles = [r["title"] for r in results]
    assert "Holocene" not in titles and len(titles) == len(set(titles)) == 3
    assert results[0]["title"] == "Skinny Love"                     # paling mirip + tag cocok
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert all(r["reason"] and r["reason_source"] == "rule" for r in results)
    assert "mirip dengan Holocene" in results[0]["reason"]
    assert meta["n_explained"] == 3 and meta["api_calls"] > 0


def test_mood_tags_route_through_tag_gettoptracks_and_second_run_uses_cache():
    rec, session = make_recommender()
    _, first = rec.recommend("santai", FAV, 5)
    assert session.counts.get("tag.getTopTracks", 0) >= 1 and first["mood_tags"]
    calls = dict(session.counts)
    _, second = rec.recommend("santai", FAV, 5)
    assert session.counts == calls and second["api_calls"] == 0     # semua dari cache dictionary


def test_explanation_failure_does_not_break_real_client_pipeline():
    class BrokenExplain(RuleBasedAI):
        def explain(self, context, songs):
            raise RuntimeError("AI error")
    rec, _ = make_recommender(BrokenExplain())
    results, meta = rec.recommend("", FAV, 5)
    assert len(results) == 3 and all(r["reason"] is None for r in results)
    assert any("Penjelasan AI" in n for n in meta["notices"])


def test_pipeline_with_ai_that_has_no_explain_support():
    class OnlyTags(AIProvider):
        def mood_to_tags(self, description): return {"tags": []}
    rec, _ = make_recommender(OnlyTags())
    results, _ = rec.recommend("", FAV, 5)
    assert len(results) == 3 and all(r["reason"] is None for r in results)
