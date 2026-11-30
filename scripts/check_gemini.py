"""Cek koneksi Gemini  -  NATALIA.   Jalankan:  python scripts/check_gemini.py

Memanggil mood_to_tags("lagu belajar malam") satu kali. Nilai API key TIDAK pernah dicetak.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import DEFAULT_GEMINI_MODEL, get_setting  # noqa: E402
from services.base import ServiceError  # noqa: E402
from services.gemini import GeminiClient  # noqa: E402


def main() -> int:
    key = get_setting("GEMINI_API_KEY")
    model = get_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL
    if not key:
        print("GAGAL  Gemini   GEMINI_API_KEY kosong di .env (aplikasi memakai AI berbasis aturan).")
        return 1
    try:
        tags = GeminiClient(key, model).mood_to_tags("lagu belajar malam")["tags"]
    except ServiceError as exc:
        print(f"GAGAL  Gemini   model {model}: {exc}")
        return 1
    print(f"OK     Gemini   model {model} -> tag: {', '.join(tags)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
