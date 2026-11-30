"""Validasi input pengguna (Fitur 1 & 2)  -  OCEAN (branch feature/ui-laporan).

- validate_song : judul & artis input manual
- parse_favorites_csv : baca CSV favorit (kolom judul,artis / title,artist), pemisah , ; atau tab otomatis,
  baris bermasalah TIDAK menggagalkan seluruh file: dilaporkan dengan nomor baris + alasan.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Iterable

from core.config import MAX_CSV_BYTES, MAX_FAVORITES, MAX_TEXT_LEN
from core.models import ValidationError, make_key  # noqa: F401  (ValidationError diekspor ulang untuk UI)

TITLE_HEADERS = {"judul", "title", "lagu", "song", "track", "nama lagu"}
ARTIST_HEADERS = {"artis", "artist", "penyanyi", "musisi"}
MAX_ROWS_READ = 200
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass
class CsvResult:
    valid: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)   # {"row": int, "reason": str, "raw": str}
    error: str | None = None                              # galat tingkat-file (header salah, file kosong, ...)


def _clean(value: object) -> str:
    return " ".join(_CONTROL.sub(" ", str(value or "")).split())


def validate_song(title: str, artist: str) -> tuple[str, str]:
    """Rapikan & periksa judul/artis. Melempar ValidationError berpesan Bahasa Indonesia."""
    title, artist = _clean(title), _clean(artist)
    if not title:
        raise ValidationError("Judul lagu tidak boleh kosong.")
    if not artist:
        raise ValidationError("Nama artis tidak boleh kosong.")
    if len(title) > MAX_TEXT_LEN or len(artist) > MAX_TEXT_LEN:
        raise ValidationError(f"Judul dan artis maksimal {MAX_TEXT_LEN} karakter.")
    return title, artist


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):   # cp1252 = CSV dari Excel Windows
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _detect_delimiter(text: str) -> str:
    first = next((line for line in text.splitlines() if line.strip()), "")
    counts = {d: first.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] else ","


def parse_favorites_csv(raw: bytes, existing_keys: Iterable[str] | None = None, max_total: int = MAX_FAVORITES) -> CsvResult:
    result = CsvResult()
    if not raw or not raw.strip():
        result.error = "File kosong."
        return result
    if len(raw) > MAX_CSV_BYTES:
        result.error = f"File terlalu besar (maksimal {MAX_CSV_BYTES // 1_000_000} MB)."
        return result

    text = _decode(raw)
    reader = csv.reader(io.StringIO(text), delimiter=_detect_delimiter(text))
    header, title_idx, artist_idx = None, -1, -1
    seen = set(existing_keys or [])
    existing_count = len(seen)
    data_rows = 0

    try:
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            if header is None:                                   # baris pertama tidak kosong = header
                header = [_clean(c).casefold() for c in row]
                title_idx = next((i for i, h in enumerate(header) if h in TITLE_HEADERS), -1)
                artist_idx = next((i for i, h in enumerate(header) if h in ARTIST_HEADERS), -1)
                if title_idx < 0 or artist_idx < 0:
                    result.error = "Header tidak dikenali. Gunakan kolom 'judul,artis' atau 'title,artist'."
                    return result
                continue

            data_rows += 1
            line = reader.line_num
            if data_rows > MAX_ROWS_READ:
                result.rejected.append({"row": line, "reason": f"Baris selebihnya diabaikan (maksimal {MAX_ROWS_READ} baris dibaca)", "raw": ""})
                break
            shown = ", ".join(row)[:80]
            if len(row) <= max(title_idx, artist_idx):
                result.rejected.append({"row": line, "reason": "Kolom kurang", "raw": shown})
                continue
            try:
                title, artist = validate_song(row[title_idx], row[artist_idx])
            except ValidationError as exc:
                result.rejected.append({"row": line, "reason": str(exc), "raw": shown})
                continue
            key = make_key(title, artist)
            if key in seen:
                result.rejected.append({"row": line, "reason": "Duplikat", "raw": shown})
            elif existing_count + len(result.valid) >= max_total:
                result.rejected.append({"row": line, "reason": f"Melebihi batas {max_total} lagu favorit", "raw": shown})
            else:
                seen.add(key)
                result.valid.append({"key": key, "title": title, "artist": artist, "source": "csv"})
    except csv.Error as exc:
        result.error = f"File CSV tidak dapat dibaca: {exc}"
        return result

    if header is None:
        result.error = "File kosong."
    elif data_rows == 0:
        result.error = "File hanya berisi header, tidak ada baris lagu."
    return result
