"""Uji klien API asli TANPA jaringan: respons HTTP disimulasikan (mock)."""
import sys
import types

import pytest

import services.lastfm as lastfm
from services.base import ProviderAuthError
from services.deezer import DeezerClient
from services.gemini import classify_gemini_error, parse_json_defensive


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(lastfm.time, "sleep", lambda s: None)
    monkeypatch.setattr("services.deezer.time.sleep", lambda s: None)


def _client(monkeypatch, responses):
    session = FakeSession(responses)
    monkeypatch.setattr(lastfm, "_get_session", lambda: session)
    return lastfm.LastFMClient("kunci-uji", use_cache=False), session


def test_lastfm_similar_single_dict_normalized(monkeypatch):
    payload = {"similartracks": {"track": {"name": "Skinny Love", "artist": {"name": "Bon Iver"},
                                           "match": "0.87", "url": "u"}}}
    client, session = _client(monkeypatch, [FakeResponse(payload)])
    result = client.get_similar("Bon Iver", "Holocene")
    assert result == [{"title": "Skinny Love", "artist": "Bon Iver", "url": "u", "match": 0.87}]
    params = session.calls[0]
    assert params["method"] == "track.getSimilar" and params["format"] == "json" and params["autocorrect"] == "1"
    assert client.api_calls == 1


def test_lastfm_track_info_tags_cleaned(monkeypatch):
    payload = {"track": {"name": "Holocene", "artist": {"name": "Bon Iver"}, "listeners": "1650000",
                         "playcount": "9", "duration": "337000", "url": "u",
                         "toptags": {"tag": [{"name": "Indie Folk"}, {"name": "seen live"}, {"name": "Bon Iver"},
                                             {"name": "chill"}]}}}
    client, _ = _client(monkeypatch, [FakeResponse(payload)])
    info = client.get_track_info("bon iver", "holocene")
    assert info["listeners"] == 1650000 and info["duration"] == 337
    assert info["tags"] == ["indie folk", "chill"]


def test_lastfm_error_6_returns_empty(monkeypatch):
    client, _ = _client(monkeypatch, [FakeResponse({"error": 6, "message": "Track not found"})])
    assert client.get_similar("X", "Y") == []


def test_lastfm_retry_on_29_and_5xx_then_success(monkeypatch):
    ok = FakeResponse({"toptags": {"tag": [{"name": "Chill", "count": 100}, {"name": "zero", "count": 0}]}})
    client, session = _client(monkeypatch, [FakeResponse({"error": 29, "message": "Rate"}),
                                            FakeResponse({}, status=503), ok])
    assert client.get_top_tags("A", "B") == ["chill"]
    assert len(session.calls) == 3 and client.api_calls == 3


def test_lastfm_network_failure_raises_after_retries(monkeypatch):
    import requests

    client, session = _client(monkeypatch, [requests.ConnectionError("x")] * 4)
    with pytest.raises(lastfm.LastFMError):
        client.search_track("holocene")
    assert len(session.calls) == 4  # 1 percobaan + 3 retry


def test_lastfm_invalid_key_raises_auth(monkeypatch):
    client, _ = _client(monkeypatch, [FakeResponse({"error": 10, "message": "Invalid API key"}, status=403)])
    with pytest.raises(ProviderAuthError):
        client.search_track("holocene")
    assert "kunci-uji" not in repr(client)


def test_lastfm_search_and_tag_top_tracks(monkeypatch):
    search = {"results": {"trackmatches": {"track": [{"name": "Holocene", "artist": "Bon Iver", "listeners": "5",
                                                       "url": "u"}]}}}
    tag = {"tracks": {"track": [{"name": "A", "artist": {"name": "B"}, "url": "u", "@attr": {"rank": "1"}}]}}
    client, _ = _client(monkeypatch, [FakeResponse(search), FakeResponse(tag)])
    assert client.search_track("holocene")[0]["artist"] == "Bon Iver"
    assert client.get_tag_top_tracks("chill") == [{"title": "A", "artist": "B", "url": "u", "rank": 1}]


def test_lastfm_cached_request_skips_second_call(monkeypatch):
    payload = {"toptags": {"tag": [{"name": "chill", "count": 5}]}}
    session = FakeSession([FakeResponse(payload)])
    monkeypatch.setattr(lastfm, "_get_session", lambda: session)
    lastfm.cached_request.clear()
    client = lastfm.LastFMClient("kunci-cache")
    assert client.get_top_tags("A", "B") == ["chill"]
    assert client.get_top_tags("A", "B") == ["chill"]
    assert len(session.calls) == 1 and client.api_calls == 1


def test_deezer_find_track_and_failure(monkeypatch):
    import requests
    import services.deezer as deezer

    payload = {"data": [{"title": "Holocene", "artist": {"name": "Bon Iver"}, "preview": "p.mp3",
                         "duration": 337, "link": "l", "album": {"cover_medium": "c.jpg"}}]}
    session = FakeSession([FakeResponse(payload), requests.ConnectionError("x"), requests.ConnectionError("x")])
    monkeypatch.setattr(deezer, "_session_get", lambda: session)
    client = DeezerClient(use_cache=False, max_network_failures=1)
    assert client.find_track("Bon Iver", "Holocene") == {"cover": "c.jpg", "preview": "p.mp3", "duration": 337,
                                                         "link": "l"}
    assert client.find_track("A", "B") is None
    assert not client.is_available and client.find_track("Bon Iver", "Holocene") is None


def test_parse_json_defensive():
    assert parse_json_defensive('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_defensive('Berikut hasilnya: {"a": [1, 2]} semoga membantu') == {"a": [1, 2]}
    with pytest.raises(ValueError):
        parse_json_defensive("bukan json")
    with pytest.raises(ValueError):
        parse_json_defensive(None)


def test_classify_gemini_error():
    assert classify_gemini_error(Exception("400 INVALID_ARGUMENT API key not valid"))[0] == "key salah"
    assert classify_gemini_error(Exception("429 RESOURCE_EXHAUSTED"))[0] == "kuota habis"
    assert classify_gemini_error(Exception("404 NOT_FOUND models/x is not found"))[0] == "model tidak tersedia"
    assert classify_gemini_error(ConnectionError("connection refused"))[0] == "jaringan"
    assert classify_gemini_error(Exception(
        "403 PERMISSION_DENIED The Gemini API free tier is not available for this project."))[0] == "free tier tidak tersedia"


@pytest.fixture
def fake_genai(monkeypatch):
    """Modul google.genai palsu agar GeminiClient bisa diuji tanpa paket & jaringan."""
    state = {"responses": [], "prompts": []}

    class Models:
        def generate_content(self, model, contents, config):
            state["prompts"].append(contents)
            item = state["responses"].pop(0)
            if isinstance(item, Exception):
                raise item
            return types.SimpleNamespace(text=item)

    class Client:
        def __init__(self, api_key):
            self.models = Models()

    gtypes = types.SimpleNamespace(GenerateContentConfig=lambda **kw: kw, ThinkingConfig=lambda **kw: kw)
    genai = types.ModuleType("google.genai")
    genai.Client = Client
    genai.types = gtypes
    google = types.ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", gtypes)
    return state


def test_gemini_client_tasks(fake_genai):
    from services.gemini import GeminiClient

    fake_genai["responses"] = [
        '{"genres":["Lo-Fi"],"moods":["calm"],"tempo":"SLOW","lastfm_tags":["Study","chill","lo-fi","night"]}',
        '{"explanations":[{"key":"Tycho|Awake","reason":"Tenang dan instrumental."}]}',
        '{"summary":"Kamu menyukai musik tenang untuk belajar. Selera kamu condong ke elektronik."}',
    ]
    client = GeminiClient("kunci", "gemini-2.5-flash")
    mood = client.mood_to_tags("belajar malam", [])
    assert mood["lastfm_tags"] == ["study", "chill", "lo-fi", "night"] and mood["tempo"] == "slow"
    songs = [{"key": "tycho | awake", "title": "Awake", "artist": "Tycho", "tags": ["chill"]}]
    assert client.explain_recommendations("x", mood, [], songs) == {"tycho | awake": "Tenang dan instrumental."}
    assert client.summarize_taste([], songs, mood).startswith("Kamu")
    assert client.api_calls == 3 and "kunci" not in repr(client)


def test_gemini_failure_falls_back(fake_genai):
    from services.factory import FallbackAI
    from services.gemini import GeminiClient
    from services.rule_based_ai import RuleBasedAI

    fake_genai["responses"] = [Exception("429 RESOURCE_EXHAUSTED"), "bukan json",
                               '{"explanations":[{"key":"a | b","reason":"ok"}]}']
    notices = []
    ai = FallbackAI(GeminiClient("kunci", "gemini-2.5-flash"), RuleBasedAI(), notices)
    mood = ai.mood_to_tags("gym", [])
    assert mood["source"] == "aturan" and "kuota" in notices[0]
    songs = [{"key": "a | b", "title": "b", "artist": "a", "tags": []}]
    assert ai.explain_recommendations("gym", mood, [], songs)["a | b"]  # "bukan json" -> fallback
    songs.append({"key": "c | d", "title": "d", "artist": "c", "tags": []})
    result = ai.explain_recommendations("gym", mood, [], songs)  # sebagian -> dilengkapi aturan
    assert result["a | b"] == "ok" and result["c | d"]


def test_gemini_retries_once_when_server_busy(fake_genai, monkeypatch):
    from services.base import ProviderError
    from services.gemini import GeminiClient

    monkeypatch.setattr("services.gemini.time.sleep", lambda s: None)
    busy = Exception("503 UNAVAILABLE. This model is currently experiencing high demand.")
    fake_genai["responses"] = [busy, '{"lastfm_tags":["gospel","worship","christian"]}', busy, busy,
                               Exception("400 INVALID_ARGUMENT. Request contains an invalid argument.")]
    client = GeminiClient("kunci", "gemini-3.5-flash")
    assert client.mood_to_tags("rohani", [])["lastfm_tags"] == ["gospel", "worship", "christian"]
    with pytest.raises(ProviderError, match="server sibuk"):
        client.mood_to_tags("rohani", [])
    with pytest.raises(ProviderError, match="400 INVALID_ARGUMENT"):
        client.mood_to_tags("rohani", [])


def test_lastfm_artist_top_tracks(monkeypatch):
    payload = {"toptracks": {"track": [{"name": "Hati-Hati di Jalan", "artist": {"name": "Tulus"},
                                        "url": "u", "listeners": "900"}]}}
    client, session = _client(monkeypatch, [FakeResponse(payload)])
    assert client.get_artist_top_tracks("tulus") == [
        {"title": "Hati-Hati di Jalan", "artist": "Tulus", "url": "u", "listeners": 900}]
    assert session.calls[0]["method"] == "artist.getTopTracks"


def test_gemini_mood_parses_seed_artists(fake_genai):
    from services.gemini import GeminiClient

    fake_genai["responses"] = ['{"lastfm_tags":["sad","indonesian"],"artists":["Andmesh","  Silet  Open Up ",""]}',
                               '{"lastfm_tags":["sad"],"artists":"bukan list"}']
    client = GeminiClient("kunci", "gemini-3.5-flash")
    assert client.mood_to_tags("lagu timur galau", [])["artists"] == ["Andmesh", "Silet Open Up"]
    assert client.mood_to_tags("galau", [])["artists"] == []
