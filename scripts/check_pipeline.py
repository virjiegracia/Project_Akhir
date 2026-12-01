from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.caching import SongCache  # noqa: E402
from core.models import ValidationError, make_song  # noqa: E402
from core.recommender import RecommendationError, Recommender  # noqa: E402
from services.factory import get_providers  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cek alur rekomendasi end-to-end.")
    parser.add_argument("--mood", default="", help="deskripsi suasana")
    parser.add_argument("--fav", action="append", default=[], metavar="JUDUL|ARTIS", help="lagu favorit (boleh berulang)")
    parser.add_argument("--top-n", type=int, default=5)
    args = parser.parse_args(argv)

    favorites = []
    for raw in args.fav:
        title, _, artist = raw.partition("|")
        if not title.strip() or not artist.strip():
            print(f"Format --fav salah: {raw!r} (gunakan JUDUL|ARTIS)")
            return 1
        favorites.append(make_song(title.strip(), artist.strip(), source="cli"))

    providers = get_providers()
    print("Sumber data:", ", ".join(f"{k}={v}" for k, v in providers.status.items()))
    try:
        results, meta = Recommender(providers, cache=SongCache()).recommend(
            args.mood, favorites, args.top_n, progress_cb=lambda f, t: None)
    except (ValidationError, RecommendationError) as exc:
        print(f"GAGAL  {exc}")
        return 1

    for i, song in enumerate(results, start=1):
        print(f"{i:>2}. {song['score'] * 100:5.1f}%  {song['artist']} - {song['title']}")
        print(f"      {song.get('reason') or '(tanpa penjelasan)'}  [{song.get('reason_source') or '-'}]")
    print(f"\n{len(results)} lagu, {meta['elapsed']} detik, {meta['api_calls']} panggilan API, "
          f"{meta['n_explained']} dijelaskan, tag suasana: {meta['mood_tags'] or '-'}")
    for note in meta["notices"] + providers.drain_notices():
        print("Info:", note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
