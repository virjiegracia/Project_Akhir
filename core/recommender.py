"""Pipeline rekomendasi dasar (Fitur 4)  -  GIAN (branch feature/algoritma).

Hanya bergantung pada interface di services/base.py, jadi sama persis dipakai oleh API asli, Mode Demo, dan tes.

Alur:
 1. Validasi input (suasana dan/atau lagu favorit, Top-N)
 2. Tiap favorit: getSimilar + getTopTags            (cache-first, dictionary)
 3. AI: suasana -> tag Last.fm
 4. Tiap tag: lagu teratas                           (cache-first)
 5. Gabung kandidat dengan SET, buang favorit & duplikat
 6. Pra-peringkat (merge_sort) -> ±PRE_RANK_LIMIT teratas
 7. Ambil detail lagu (track.getInfo, cache-first): listeners + tag
 8. Saring sesuai tag suasana (bila ada)
 9. Skor 0,5/0,3/0,2 -> merge_sort menurun -> Top-N
10. Penjelasan AI untuk semua lagu Top-N dalam SATU panggilan (opsional, boleh gagal)  -> song["reason"]
11. Sampul & pratinjau dari Deezer (opsional, boleh gagal)
"""
from __future__ import annotations

import logging
import time
from typing import Callable

from core.algorithms import merge_sort, score_candidates
from core.config import (MAX_DESCRIPTION_LEN, MAX_FAVORITES, MAX_MOOD_TAGS, PRE_RANK_LIMIT, TOP_N_MAX,
                         TOP_N_MIN)
from core.models import ValidationError, make_key, normalize_text
from services.base import ServiceError

log = logging.getLogger(__name__)
_MISSING = object()
ProgressCb = Callable[[float, str], None]


class RecommendationError(Exception):
    """Pipeline selesai tetapi tidak ada rekomendasi yang bisa ditampilkan. Pesan aman untuk pengguna."""


class Recommender:
    def __init__(self, providers, cache=None):
        self.music = providers.music
        self.ai = providers.ai
        self.media = getattr(providers, "media", None)
        if cache is None:
            from core.caching import SongCache  # impor tertunda: hanya bila pemanggil tidak memberi cache
            cache = SongCache()
        self.cache = cache
        self._api_calls = 0
        self._errors = 0
        self._last_error = ""

    # ------------------------------------------------------------- bantu --- #
    def _cached(self, key: str, field: str, fetch: Callable[[], object], default=None):
        """Cache-first: ambil dari dictionary cache; bila belum ada panggil API lalu simpan.
        Galat layanan tidak menghentikan pipeline: dicatat, lalu `default` dikembalikan (tidak di-cache)."""
        cached = self.cache.get_field(key, field, _MISSING)
        if cached is not _MISSING:
            return cached
        self._api_calls += 1
        try:
            value = fetch()
        except ServiceError as exc:
            self._errors += 1
            self._last_error = str(exc)
            log.warning("Panggilan %s/%s gagal: %s", key, field, exc)
            return default
        self.cache.put(key, {field: value})
        return value

    @staticmethod
    def _validate(description: str, favorites: list[dict], top_n: int) -> str:
        description = " ".join(str(description or "").split())
        if len(description) > MAX_DESCRIPTION_LEN:
            raise ValidationError(f"Deskripsi suasana maksimal {MAX_DESCRIPTION_LEN} karakter.")
        if len(favorites) > MAX_FAVORITES:
            raise ValidationError(f"Maksimal {MAX_FAVORITES} lagu favorit.")
        if not description and not favorites:
            raise ValidationError("Isi suasana atau tambahkan minimal satu lagu favorit.")
        if not isinstance(top_n, int) or not TOP_N_MIN <= top_n <= TOP_N_MAX:
            raise ValidationError(f"Jumlah rekomendasi harus antara {TOP_N_MIN} dan {TOP_N_MAX}.")
        return description

    def _explain(self, results: list[dict], description: str, mood_tags: list[str], favorites: list[dict],
                 reference_tags: set[str], similar_from: dict[str, list[str]], notices: list[str]) -> int:
        """Isi song["reason"] / song["reason_source"]. Kegagalan AI tidak boleh menggagalkan rekomendasi:
        lagu tetap tampil tanpa penjelasan. Mengembalikan jumlah lagu yang berhasil dijelaskan."""
        for song in results:
            song["reason"] = song["reason_source"] = None
        explain = getattr(self.ai, "explain", None)
        if explain is None:
            return 0
        payload = []
        for song in results:
            shared: list[str] = []
            for tag in song["tags"]:                       # urutan tag lagu dipertahankan, tanpa duplikat
                if tag in reference_tags and tag not in shared:
                    shared.append(tag)
            payload.append({"key": song["key"], "title": song["title"], "artist": song["artist"],
                            "tags": song["tags"][:6], "similar_to": similar_from.get(song["key"], [])[:3],
                            "shared_tags": shared[:4], "score": round(song["score"], 3)})
        context = {"description": description, "mood_tags": mood_tags, "favorites": [f["title"] for f in favorites]}
        try:
            explained = explain(context, payload) or {}
        except ServiceError as exc:
            notices.append(f"Penjelasan AI tidak tersedia ({exc}).")
            return 0
        except Exception:
            log.exception("Penjelasan AI gagal")
            notices.append("Penjelasan AI tidak tersedia karena kesalahan tak terduga.")
            return 0
        count = 0
        for song in results:
            item = explained.get(song["key"])
            text = item.get("text") if isinstance(item, dict) else None
            if isinstance(text, str) and text.strip():
                song["reason"], song["reason_source"] = text.strip(), item.get("source") or "ai"
                count += 1
        return count

    # -------------------------------------------------------------- utama --- #
    def recommend(self, description: str, favorites: list[dict], top_n: int = 10,
                  progress_cb: ProgressCb | None = None) -> tuple[list[dict], dict]:
        started = time.perf_counter()
        progress = progress_cb or (lambda fraction, text: None)
        favorites = list(favorites or [])
        description = self._validate(description, favorites, top_n)
        self._api_calls = self._errors = 0
        self._last_error = ""
        notices: list[str] = []
        hits_before = self.cache.stats()["hits"]

        # 2. favorit: lagu mirip + tag --------------------------------------------------------
        favorite_keys: set[str] = set()
        similar_maps: list[dict[str, float]] = []   # satu dict {kunci: match} per favorit
        favorite_tags: set[str] = set()
        candidates: dict[str, dict] = {}            # dictionary: kunci -> data dasar kandidat
        similar_score_sum: dict[str, float] = {}
        similar_from: dict[str, list[str]] = {}     # kunci kandidat -> judul favorit yang memuatnya (bukti penjelasan)
        tag_hits: dict[str, int] = {}
        for i, fav in enumerate(favorites):
            progress(0.30 * i / len(favorites), f"Mengambil lagu mirip: {fav['title']}")
            key = fav.get("key") or make_key(fav["title"], fav["artist"])
            favorite_keys.add(key)
            similar = self._cached(key, "similar", lambda f=fav: self.music.get_similar(f["title"], f["artist"]), [])
            tags = self._cached(key, "tags", lambda f=fav: self.music.get_top_tags(f["title"], f["artist"]), [])
            favorite_tags |= {normalize_text(t) for t in tags}
            smap: dict[str, float] = {}
            for s in similar:
                k = make_key(s["title"], s["artist"])
                smap[k] = float(s.get("match", 0.0))
                candidates.setdefault(k, {"title": s["title"], "artist": s["artist"]})
                similar_score_sum[k] = similar_score_sum.get(k, 0.0) + smap[k]
                similar_from.setdefault(k, []).append(fav["title"])
            similar_maps.append(smap)

        # 3. suasana -> tag --------------------------------------------------------------------
        mood_tags: list[str] = []
        if description:
            progress(0.32, "Memahami suasana...")
            try:
                mood_tags = [normalize_text(t) for t in self.ai.mood_to_tags(description).get("tags", [])]
            except ServiceError as exc:
                notices.append(f"Suasana tidak dapat dianalisis ({exc}).")
            mood_tags = [t for t in mood_tags if t][:MAX_MOOD_TAGS]
            if not mood_tags and favorites:
                notices.append("Suasana tidak dikenali, jadi rekomendasi hanya memakai lagu favorit.")
        if not mood_tags and not favorites:
            raise RecommendationError("Suasana belum dikenali. Coba kata lain (mis. belajar, santai, sedih, rohani) "
                                      "atau tambahkan lagu favorit.")

        # 4. lagu teratas per tag ---------------------------------------------------------------
        for i, tag in enumerate(mood_tags):
            progress(0.35 + 0.15 * i / len(mood_tags), f"Mencari lagu bertag '{tag}'")
            for t in self._cached(f"tag:{tag}", "tag_tracks", lambda tg=tag: self.music.get_tag_top_tracks(tg), []):
                k = make_key(t["title"], t["artist"])
                candidates.setdefault(k, {"title": t["title"], "artist": t["artist"]})
                tag_hits[k] = tag_hits.get(k, 0) + 1

        # 5. SET: gabung kandidat, buang favorit (duplikat otomatis hilang) ----------------------
        candidate_keys = set(candidates) - favorite_keys
        if not candidate_keys:
            hint = f" ({self._last_error})" if self._last_error else ""
            raise RecommendationError("Belum ada lagu kandidat yang ditemukan" + hint + ". Coba suasana atau lagu favorit lain.")

        # 6. pra-peringkat: yang paling sering mirip / cocok tag didahulukan ----------------------
        pre = [{"key": k, **candidates[k], "_pre": similar_score_sum.get(k, 0.0) + 0.5 * tag_hits.get(k, 0)}
               for k in candidates if k in candidate_keys]
        shortlist = merge_sort(pre, key=lambda c: c["_pre"], reverse=True)[:PRE_RANK_LIMIT]

        # 7. detail lagu: listeners + tag --------------------------------------------------------
        detailed: list[dict] = []
        for i, cand in enumerate(shortlist):
            progress(0.50 + 0.35 * i / len(shortlist), f"Mengambil detail lagu ({i + 1}/{len(shortlist)})")
            info = self._cached(cand["key"], "info", lambda c=cand: self.music.get_track_info(c["title"], c["artist"]), {})
            detailed.append({"key": cand["key"], "title": cand["title"], "artist": cand["artist"],
                             "listeners": int((info or {}).get("listeners", 0)),
                             "tags": [normalize_text(t) for t in (info or {}).get("tags", [])]})

        # 8. saring sesuai suasana ----------------------------------------------------------------
        if mood_tags:
            mood_set = set(mood_tags)
            matched = [c for c in detailed if mood_set & set(c["tags"])]
            if matched:
                if len(matched) < top_n:
                    notices.append(f"Hanya {len(matched)} lagu yang cocok dengan suasana (kurang dari {top_n}).")
                detailed = matched
            else:
                notices.append("Tidak ada lagu yang tagnya cocok dengan suasana; yang ditampilkan adalah lagu "
                               "yang paling mirip dengan favoritmu.")

        # 9. skor + merge sort + Top-N --------------------------------------------------------------
        progress(0.88, "Menghitung skor...")
        reference_tags = favorite_tags | set(mood_tags)
        scored = score_candidates(detailed, similar_maps, reference_tags)
        results = merge_sort(scored, key=lambda c: c["score"], reverse=True)[:top_n]

        # 10. penjelasan AI (satu panggilan untuk semua lagu) ---------------------------------------
        progress(0.90, "Menulis penjelasan...")
        explained = self._explain(results, description, mood_tags, favorites, reference_tags, similar_from, notices)

        # 11. sampul & pratinjau (opsional) ----------------------------------------------------------
        for i, song in enumerate(results):
            progress(0.93 + 0.06 * i / len(results), f"Mengambil sampul ({i + 1}/{len(results)})")
            media = None
            if self.media is not None:
                media = self._cached(song["key"], "media", lambda s=song: self.media.get_media(s["title"], s["artist"]))
            song["cover_url"] = (media or {}).get("cover_url") or None
            song["preview_url"] = (media or {}).get("preview_url") or None

        progress(1.0, "Selesai")
        meta = {"elapsed": round(time.perf_counter() - started, 2), "description": description,
                "mood_tags": mood_tags, "n_favorites": len(favorites), "n_candidates": len(candidate_keys),
                "n_explained": explained, "api_calls": self._api_calls, "cache_hits": self.cache.stats()["hits"] - hits_before, "notices": notices}
        return results, meta
