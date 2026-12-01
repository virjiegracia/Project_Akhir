"""Tes penjelasan AI (Fitur 5): kontrak, AI aturan, Gemini (disimulasikan), FallbackAI  -  NATALIA."""
from services.base import AIProvider, ServiceError
from services.gemini import FallbackAI, GeminiClient, GeminiError, build_explain_prompt, parse_explanations
from services.rule_based_ai import RuleBasedAI

CTX = {"description": "belajar malam", "mood_tags": ["study", "calm"], "favorites": ["Holocene"]}


def song(key, title="T", similar_to=(), shared_tags=(), tags=("x",)):
    return {"key": key, "title": title, "artist": "A", "tags": list(tags), "similar_to": list(similar_to),
            "shared_tags": list(shared_tags), "score": 0.5}


class FakeGenai:
    def __init__(self, *outcomes):
        self.outcomes, self.prompts = list(outcomes), []
        self.models = self

    def generate_content(self, model, contents, config):
        self.prompts.append(contents)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return type("R", (), {"text": out})()


class Busy(Exception):
    code = 503


# ------------------------------------------------------------- kontrak --- #
def test_default_explain_returns_empty_dict_so_old_providers_keep_working():
    class OnlyTags(AIProvider):
        def mood_to_tags(self, description): return {"tags": []}
    assert OnlyTags().explain(CTX, [song("k")]) == {}


# --------------------------------------------------------------- AI aturan --- #
def test_rule_explain_similar_and_mood_tags():
    out = RuleBasedAI().explain(CTX, [song("k", similar_to=["Holocene"], shared_tags=["study", "folk"])])
    assert out["k"]["source"] == "rule"
    text = out["k"]["text"]
    assert "mirip dengan Holocene" in text and "study" in text and "suasana" in text


def test_rule_explain_favorite_tags_only_and_no_evidence():
    out = RuleBasedAI().explain(CTX, [song("a", shared_tags=["folk"]), song("b")])
    assert "Berbagi tag folk" in out["a"]["text"] and "favoritmu" in out["a"]["text"]
    assert "Last.fm" in out["b"]["text"]                         # tanpa bukti: kalimat netral, tidak mengarang


def test_rule_explain_joins_names_and_limits_to_two_sentences():
    names = ["A", "B", "C", "D"]
    text = RuleBasedAI().explain(CTX, [song("k", similar_to=names, shared_tags=["study"])])["k"]["text"]
    assert "A, B, dan 2 favorit lainnya" in text and text.count(".") == 2
    assert "A dan B" in RuleBasedAI().explain(CTX, [song("k", similar_to=["A", "B"])])["k"]["text"]


def test_rule_explain_covers_every_song_and_empty_list():
    out = RuleBasedAI().explain(CTX, [song("1"), song("2")])
    assert set(out) == {"1", "2"} and RuleBasedAI().explain(CTX, []) == {}


# ------------------------------------------------------------ parse Gemini --- #
def test_parse_explanations_maps_ids_to_keys_and_cleans_text():
    text = '```json\n{"explanations": {"1": "  Mirip   dengan Holocene. ", "2": "\\"Cocok untuk belajar.\\""}}\n```'
    out = parse_explanations(text, {"1": "k1", "2": "k2"})
    assert out == {"k1": {"text": "Mirip dengan Holocene.", "source": "gemini"},
                   "k2": {"text": "Cocok untuk belajar.", "source": "gemini"}}


def test_parse_explanations_skips_missing_and_invalid_items():
    out = parse_explanations('{"explanations": {"1": "ok", "2": 5, "3": "  "}}', {"1": "a", "2": "b", "3": "c", "4": "d"})
    assert list(out) == ["a"]


def test_parse_explanations_truncates_long_text():
    out = parse_explanations('{"explanations": {"1": "%s"}}' % ("x" * 900), {"1": "a"})
    assert len(out["a"]["text"]) <= 300 and out["a"]["text"].endswith("...")


def test_parse_explanations_rejects_bad_shapes():
    for bad in ("bukan json", "[]", '{"explanations": []}', '{"explanations": {}}', '{"explanations": {"9": "x"}}', ""):
        try:
            parse_explanations(bad, {"1": "a"})
        except GeminiError:
            continue
        raise AssertionError(f"harus ditolak: {bad!r}")


# ------------------------------------------------------------------ prompt --- #
def test_prompt_contains_evidence_and_clips_long_fields():
    prompt = build_explain_prompt(CTX, [song("k", title="J" * 500, similar_to=["Holocene"], shared_tags=["study"])])
    assert "mirip dengan favorit: Holocene" in prompt and "study" in prompt and "belajar malam" in prompt
    assert "J" * 81 not in prompt                                  # judul dipotong 80 karakter


def test_prompt_survives_braces_in_titles():
    assert "{judul}" in build_explain_prompt(CTX, [song("k", title="{judul}")])


# ------------------------------------------------------------------ Gemini --- #
def test_gemini_explain_single_batch_call_for_all_songs():
    fake = FakeGenai('{"explanations": {"1": "Satu.", "2": "Dua."}}')
    out = GeminiClient("KEY", client=fake).explain(CTX, [song("a"), song("b")])
    assert {k: v["text"] for k, v in out.items()} == {"a": "Satu.", "b": "Dua."} and len(fake.prompts) == 1


def test_gemini_explain_empty_songs_makes_no_call():
    fake = FakeGenai()
    assert GeminiClient("KEY", client=fake).explain(CTX, []) == {} and fake.prompts == []


def test_gemini_explain_retries_when_busy_and_raises_classified_errors():
    fake = FakeGenai(Busy("UNAVAILABLE"), '{"explanations": {"1": "ok"}}')
    assert GeminiClient("KEY", client=fake, retry_wait=0).explain(CTX, [song("a")])["a"]["text"] == "ok"
    try:
        GeminiClient("KEY", client=FakeGenai(Busy("UNAVAILABLE"), Busy("UNAVAILABLE")), retry_wait=0).explain(CTX, [song("a")])
    except GeminiError as exc:
        assert exc.kind == "busy"
    else:
        raise AssertionError("harus GeminiError")


# ------------------------------------------------------------------ Fallback --- #
class Primary(AIProvider):
    def __init__(self, result=None, error=None): self.result, self.error, self.calls = result or {}, error, 0
    def mood_to_tags(self, description): return {"tags": []}

    def explain(self, context, songs):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result


def test_fallback_explain_uses_gemini_when_available():
    ai = FallbackAI(Primary({"a": {"text": "G", "source": "gemini"}}), RuleBasedAI(), [])
    assert ai.explain(CTX, [song("a")])["a"] == {"text": "G", "source": "gemini"}


def test_fallback_explain_fills_missing_songs_with_rule_ai():
    ai = FallbackAI(Primary({"a": {"text": "G", "source": "gemini"}}), RuleBasedAI(), [])
    out = ai.explain(CTX, [song("a"), song("b")])
    assert out["a"]["source"] == "gemini" and out["b"]["source"] == "rule"


def test_fallback_explain_on_error_uses_rule_ai_notice_not_duplicated():
    notices = []
    ai = FallbackAI(Primary(error=GeminiError("server sibuk", "busy")), RuleBasedAI(), notices)
    for _ in range(2):
        out = ai.explain(CTX, [song("a")])
        assert out["a"]["source"] == "rule"
    assert len(notices) == 1 and "server sibuk" in notices[0]


def test_fallback_explain_permanent_error_stops_calling_primary():
    primary = Primary(error=GeminiError("key salah", "key"))
    ai = FallbackAI(primary, RuleBasedAI(), [])
    ai.explain(CTX, [song("a")]); ai.explain(CTX, [song("a")])
    assert primary.calls == 1
