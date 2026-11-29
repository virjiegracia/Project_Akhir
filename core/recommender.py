"""Pipeline rekomendasi TuneMatch - hanya bergantung pada interface di ``services.base``.

Alur ``recommend(description, favorites, top_n, providers, progress_cb)``:

1. validasi input
2. getSimilar & getTopTags tiap favorit (cache-first, SongCache)
3. AI mood_to_tags (deskripsi -> lastfm_tags)
4. tag.getTopTracks tiap tag (cache-first)
5. gabung kandidat dengan SET, buang favorit & duplikat (``candidates - favorite_keys``)
6. pra-peringkat -> enrich metadata ±60 kandidat teratas (track.getInfo)
7. skor (0.5×S_similar + 0.3×S_tag + 0.2×S_pop) -> merge_sort menurun -> Top-N
8. AI explain (SATU panggilan batch) + Deezer cover/preview untuk Top-N
9. return (results, meta)
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Callable

from core.algorithms import count_frequencies, jaccard, merge_sort, score_candidates, similarity_score
from core.config import (
    ENRICH_LIMIT, FAVORITE_TAGS_PER_SONG, SIMILAR_LIMIT, TAG_TRACKS_LIMIT, WEIGHT_SIMILAR, WEIGHT_TAG,
)
from core.data_structures import SongCache
from core.models import Song, loose_key, make_key, normalize_tags
from core.validators import validate_request
from services.base import ProviderAuthError, ProviderError

log = logging.getLogger("tunematch")
ProgressCallback = Callable[[float, str], None]


class RecommendationError(Exception):
    """Pipeline tidak dapat menghasilkan rekomendasi; pesan aman untuk pengguna."""


def _is_seed(cand: dict) -> bool:
    """Kandidat berasal dari artis acuan AI (sumber "artis: X"; ikut tergabung saat dedup)."""
    return any(str(s).startswith("artis: ") for s in cand["sources"])


class Recommender:
    def __init__(self, providers: Any, cache: SongCache | None = None,
                 enrich_limit: int = ENRICH_LIMIT) -> None:
        self.providers = providers
        self.cache = cache if cache is not None else SongCache()
        self.enrich_limit = enrich_limit
        self._notices: list[str] = []

    # ------------------------------------------------------------------ #
    # Utilitas
    # ------------------------------------------------------------------ #
    def _notice(self, message: str) -> None:
        if message not in self._notices:
            self._notices.append(message)

    def _safe(self, fn: Callable[[], Any], default: Any, what: str) -> Any:
        """Jalankan panggilan provider; error non-fatal -> default + catatan."""
        try:
            return fn()
        except ProviderAuthError as exc:
            raise RecommendationError(
                f"API key {self.providers.music.name} ditolak. Periksa file .env lalu muat ulang aplikasi.") from exc
        except ProviderError as exc:
            log.warning("%s gagal: %s", what, exc)
            self._notice(f"Sebagian data gagal diambil ({what}): {exc}")
            return default
        except Exception:  # noqa: BLE001 - jangan sampai stack trace ke pengguna
            log.exception("Error tak terduga saat %s", what)
            self._notice(f"Sebagian data dilewati ({what}).")
            return default

    def _cached(self, key: str, field_name: str, fetch: Callable[[], Any], default: Any,
                what: str, **base: Any) -> Any:
        """Cache-first: ambil dari SongCache; bila belum ada, panggil API lalu simpan."""
        value = self.cache.get_field(key, field_name)
        if value is not None:
            return value
        value = self._safe(fetch, None, what)
        if value is None:
            return default
        self.cache.set_field(key, field_name, value, **base)
        return value

    @staticmethod
    def _report(progress_cb: ProgressCallback | None, fraction: float, text: str) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(max(0.0, min(1.0, fraction)), text)
        except Exception:  # progress UI tidak boleh menggagalkan pipeline
            pass

    # ------------------------------------------------------------------ #
    # Pipeline
    # ------------------------------------------------------------------ #
    def recommend(self, description: str, favorites: list[dict], top_n: int = 10,
                  progress_cb: ProgressCallback | None = None) -> tuple[list[dict], dict]:
        started = time.perf_counter()
        self._notices = []
        calls_before = self.providers.total_api_calls()
        hits_before, misses_before = self.cache.hits, self.cache.misses
        music, media, ai = self.providers.music, self.providers.media, self.providers.ai

        # 1. Validasi ------------------------------------------------------
        self._report(progress_cb, 0.02, "Cek input...")
        desc, favs, top_n = validate_request(description, favorites, top_n)

        # 2. Data favorit --------------------------------------------------
        favorite_keys: set[str] = set()          # SET kunci favorit (persis + longgar)
        favorite_similar: dict[str, dict[str, float]] = {}
        candidates: dict[str, dict] = {}          # DICT kunci -> info kandidat
        fav_tags_all: list[str] = []
        enriched_favorites: list[dict] = []
        for index, fav in enumerate(favs):
            title, artist, key = fav["title"], fav["artist"], fav["key"]
            self._report(progress_cb, 0.05 + 0.30 * index / max(1, len(favs)),
                         f"Ambil lagu mirip: {title}")
            favorite_keys.add(key)
            favorite_keys.add(loose_key(artist, title))
            base = {"title": title, "artist": artist}
            similar = self._cached(key, "similar", lambda: music.get_similar(artist, title, SIMILAR_LIMIT),
                                   [], "lagu mirip", **base)
            tags = self._cached(key, "tags", lambda: music.get_top_tags(artist, title, 10), [], "tag lagu", **base)
            tags = normalize_tags(tags)[:FAVORITE_TAGS_PER_SONG]
            if not similar and not tags:
                self._notice(f"{title} ({artist}) tidak ditemukan di {music.name}, dilewati.")
            fav_tags_all.extend(tags)
            enriched_favorites.append({**fav, "tags": tags})
            sim_map: dict[str, float] = {}
            for item in similar:
                cand_key = make_key(item.get("artist"), item.get("title"))
                sim_map[cand_key] = max(sim_map.get(cand_key, 0.0), float(item.get("match", 0) or 0))
                entry = candidates.setdefault(cand_key, {
                    "key": cand_key, "title": item.get("title", ""), "artist": item.get("artist", ""),
                    "url": item.get("url", ""), "sources": set(), "tag_hits": set()})
                entry["sources"].add(f"mirip: {title}")
            favorite_similar[key] = sim_map

        # 3. Mood -> tag ---------------------------------------------------
        self._report(progress_cb, 0.38, "Membaca suasana...")
        if desc:
            mood_tags = ai.mood_to_tags(desc, enriched_favorites)
        else:
            top_fav = [t for t, _ in count_frequencies(fav_tags_all)[:3]]
            mood_tags = {"genres": [], "moods": [], "tempo": "medium", "lastfm_tags": top_fav, "source": "favorit"}
        lastfm_tags = normalize_tags(mood_tags.get("lastfm_tags", []))[:6]
        mood_tags["lastfm_tags"] = lastfm_tags
        target_tags = set(normalize_tags(fav_tags_all)) | set(lastfm_tags)

        # 4. Lagu teratas per tag -----------------------------------------
        for index, tag in enumerate(lastfm_tags):
            self._report(progress_cb, 0.42 + 0.13 * index / max(1, len(lastfm_tags)),
                         f"Ambil lagu bertag {tag}")
            tag_key = make_key("#tag", tag)
            tracks = self._cached(tag_key, "tracks", lambda: music.get_tag_top_tracks(tag, TAG_TRACKS_LIMIT),
                                  [], f"tag {tag}", title=tag, artist="#tag")
            for item in tracks:
                cand_key = make_key(item.get("artist"), item.get("title"))
                entry = candidates.setdefault(cand_key, {
                    "key": cand_key, "title": item.get("title", ""), "artist": item.get("artist", ""),
                    "url": item.get("url", ""), "sources": set(), "tag_hits": set()})
                entry["tag_hits"].add(tag)
                entry["sources"].add(f"tag: {tag}")

        # 4b. Lagu teratas artis acuan dari AI (jenis lagu yang tag Last.fm-nya kosong, mis. lagu timur)
        for name in mood_tags.get("artists", [])[:5]:
            self._report(progress_cb, 0.55, f"Ambil lagu {name}")
            tracks = self._cached(make_key("#artist", name), "tracks",
                                  lambda: music.get_artist_top_tracks(name, 10),
                                  [], f"artis {name}", title=name, artist="#artist")
            for item in tracks:
                cand_key = make_key(item.get("artist"), item.get("title"))
                entry = candidates.setdefault(cand_key, {
                    "key": cand_key, "title": item.get("title", ""), "artist": item.get("artist", ""),
                    "url": item.get("url", ""), "sources": set(), "tag_hits": set()})
                entry["sources"].add(f"artis: {name}")

        # 5. Operasi set: buang favorit & duplikat ------------------------
        candidate_keys = set(candidates) - favorite_keys
        unique: dict[str, dict] = {}
        for cand_key, cand in candidates.items():  # urutan dict deterministik
            if cand_key not in candidate_keys:
                continue
            loose = loose_key(cand["artist"], cand["title"])
            if loose in favorite_keys or not cand["title"]:
                continue
            if loose in unique:  # versi lain dari lagu yang sama -> gabungkan sumbernya
                unique[loose]["sources"] |= cand["sources"]
                unique[loose]["tag_hits"] |= cand["tag_hits"]
                continue
            unique[loose] = cand
        if not unique:
            raise RecommendationError(
                "Tidak ada lagu yang bisa direkomendasikan. Coba tambah lagu favorit lain atau ubah deskripsi suasana.")

        # 6. Pra-peringkat & enrich ---------------------------------------
        prelim = []
        for cand in unique.values():
            matches = [m[cand["key"]] for m in favorite_similar.values() if cand["key"] in m]
            cand["prelim"] = (WEIGHT_SIMILAR * similarity_score(matches, len(favs))
                              + WEIGHT_TAG * jaccard(cand["tag_hits"], target_tags))
            prelim.append(cand)
        shortlist = merge_sort(prelim, key="prelim", reverse=True)
        if desc:  # suasana diisi -> artis acuan, lalu tag suasana, didahulukan agar ikut di-enrich (sort stabil)
            shortlist = merge_sort(shortlist, key=lambda c: 0 if _is_seed(c) else 1 if c["tag_hits"] else 2)
        shortlist = shortlist[: self.enrich_limit]

        enriched: list[dict] = []
        seen_loose: set[str] = set()
        for index, cand in enumerate(shortlist):
            if index % 5 == 0:
                self._report(progress_cb, 0.55 + 0.30 * index / max(1, len(shortlist)),
                             f"Ambil detail lagu ({index + 1}/{len(shortlist)})")
            info = self._cached(cand["key"], "info",
                                lambda: music.get_track_info(cand["artist"], cand["title"]) or {},
                                {}, "metadata lagu", title=cand["title"], artist=cand["artist"])
            canonical = loose_key(info.get("artist") or cand["artist"], info.get("title") or cand["title"])
            if canonical in favorite_keys or canonical in seen_loose:
                continue
            seen_loose.add(canonical)
            tags = normalize_tags(info.get("tags") or [])
            if not tags:
                tags = normalize_tags(list(cand["tag_hits"]))
            if not tags:
                tags = normalize_tags(self._cached(cand["key"], "tags",
                                                   lambda: music.get_top_tags(cand["artist"], cand["title"], 10),
                                                   [], "tag lagu"))
            enriched.append({
                "key": cand["key"], "title": cand["title"], "artist": cand["artist"],
                "url": info.get("url") or cand.get("url", ""), "tags": tags[:10],
                "listeners": int(info.get("listeners", 0) or 0), "duration": int(info.get("duration", 0) or 0),
                "sources": merge_sort(list(cand["sources"])),
            })

        # 7. Skor & urutkan ------------------------------------------------
        self._report(progress_cb, 0.86, "Menghitung skor...")
        pool = enriched
        seeds = [c for c in enriched if _is_seed(c)]
        if seeds:  # jenis lagu disebut eksplisit -> hanya lagu dari artis acuan (bobot skor tetap)
            pool = seeds
        elif desc:  # suasana diisi -> hanya lagu yang tag-nya cocok suasana (bobot skor tetap)
            mood_set = set(lastfm_tags)
            pool = [c for c in enriched if mood_set & set(c["tags"])]
            if not pool:
                pool = enriched
                hint = " Mode Demo hanya berisi 80 lagu; isi LASTFM_API_KEY di .env untuk data lengkap." \
                    if music.is_demo else ""
                self._notice(f"Tidak ada lagu bertag {', '.join(lastfm_tags)} di {music.name}, "
                             f"hasil di bawah berdasarkan lagu favorit.{hint}")
        score_candidates(pool, favorite_similar, target_tags, len(favs))
        ranked = merge_sort(pool, key="score", reverse=True)
        top = ranked[:top_n]

        # 8. Penjelasan AI (batch) + media Deezer -------------------------
        self._report(progress_cb, 0.89, "Menyusun penjelasan...")
        reasons = self._safe(lambda: ai.explain_recommendations(desc, mood_tags, enriched_favorites, top),
                             {}, "penjelasan AI")
        results: list[dict] = []
        for index, item in enumerate(top):
            self._report(progress_cb, 0.92 + 0.07 * index / max(1, len(top)), "Ambil sampul dan pratinjau...")
            media_info = self.cache.get_field(item["key"], "media")
            if media_info is None:
                media_info = self._safe(lambda: media.find_track(item["artist"], item["title"]), None, "media Deezer")
                if media_info:
                    self.cache.set_field(item["key"], "media", media_info, title=item["title"], artist=item["artist"])
            media_info = media_info or {}
            song = Song(
                title=item["title"], artist=item["artist"], tags=item["tags"], listeners=item["listeners"],
                url=item["url"], cover=media_info.get("cover"), preview=media_info.get("preview"),
                duration=int(media_info.get("duration") or item.get("duration") or 0),
                deezer_link=media_info.get("link", ""), s_similar=item["s_similar"], s_tag=item["s_tag"],
                s_pop=item["s_pop"], score=item["score"], reason=reasons.get(item["key"], ""),
                sources=item["sources"],
            ).to_dict()
            song["key"] = item["key"]
            song["similar_hits"] = item.get("similar_hits", 0)
            song["rank"] = index + 1
            results.append(song)

        self._report(progress_cb, 1.0, "Selesai")
        for notice in self.providers.drain_notices():
            self._notice(notice)
        meta = {
            "mood_tags": mood_tags,
            "target_tags": merge_sort(list(target_tags)),
            "elapsed": round(time.perf_counter() - started, 2),
            "n_candidates": len(unique),
            "n_raw_candidates": len(candidates),
            "n_enriched": len(enriched),
            "api_calls": self.providers.total_api_calls() - calls_before,
            "cache_hits": self.cache.hits - hits_before,
            "cache_misses": self.cache.misses - misses_before,
            "mode": self.providers.status(),
            "mode_label": self.providers.mode_label,
            "notices": list(self._notices),
            "favorites": enriched_favorites,
            "description": desc,
            "top_n": top_n,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        }
        return results, meta


def recommend(description: str, favorites: list[dict], top_n: int, providers: Any,
              progress_cb: ProgressCallback | None = None, cache: SongCache | None = None) -> tuple[list[dict], dict]:
    """Fungsi pembungkus sesuai spesifikasi: ``recommend(description, favorites, top_n, providers, progress_cb)``."""
    return Recommender(providers, cache=cache).recommend(description, favorites, top_n, progress_cb)


def build_taste_summary(providers: Any, favorites: list[dict], results: list[dict], mood_tags: dict) -> str:
    """Ringkasan profil selera lewat AI (Gemini, cadangan aturan)."""
    try:
        return providers.ai.summarize_taste(favorites, results, mood_tags)
    except Exception:
        log.exception("Ringkasan selera gagal")
        from services.rule_based_ai import RuleBasedAI

        return RuleBasedAI().summarize_taste(favorites, results, mood_tags)
