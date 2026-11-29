"""Validasi input pengguna: deskripsi mood, lagu manual, Top-N, dan file CSV favorit."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from core.config import MAX_FAVORITES, TOP_N_MAX, TOP_N_MIN
from core.models import clean_display, make_key

MAX_DESCRIPTION_LEN = 500
MAX_FIELD_LEN = 200
MAX_CSV_BYTES = 200_000

TITLE_COLUMNS = ("judul", "title", "lagu", "track", "song")
ARTIST_COLUMNS = ("artis", "artist", "penyanyi", "band")


class ValidationError(ValueError):
    """Input pengguna tidak valid; pesan aman ditampilkan ke UI."""


def validate_description(text: str | None, max_len: int = MAX_DESCRIPTION_LEN) -> str:
    """Trim deskripsi mood; boleh kosong; maksimal ``max_len`` karakter."""
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) > max_len:
        raise ValidationError(f"Deskripsi suasana maksimal {max_len} karakter (sekarang {len(cleaned)}).")
    return cleaned


def validate_song(title: str | None, artist: str | None) -> tuple[str, str]:
    """Validasi lagu yang diketik manual. Mengembalikan (judul, artis) yang sudah di-trim."""
    clean_title = clean_display(title, MAX_FIELD_LEN + 1)
    clean_artist = clean_display(artist, MAX_FIELD_LEN + 1)
    if not clean_title:
        raise ValidationError("Judul lagu tidak boleh kosong.")
    if not clean_artist:
        raise ValidationError("Nama artis tidak boleh kosong.")
    if len(clean_title) > MAX_FIELD_LEN or len(clean_artist) > MAX_FIELD_LEN:
        raise ValidationError(f"Judul/artis maksimal {MAX_FIELD_LEN} karakter.")
    return clean_title, clean_artist


def validate_top_n(value) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Jumlah rekomendasi harus berupa angka.") from exc
    if not TOP_N_MIN <= number <= TOP_N_MAX:
        raise ValidationError(f"Jumlah rekomendasi harus antara {TOP_N_MIN} dan {TOP_N_MAX}.")
    return number


def validate_request(description: str | None, favorites: list[dict] | None, top_n) -> tuple[str, list[dict], int]:
    """Validasi gabungan sebelum pipeline rekomendasi berjalan."""
    desc = validate_description(description)
    favs: list[dict] = []
    seen: set[str] = set()
    for fav in favorites or []:
        title, artist = validate_song(fav.get("title"), fav.get("artist"))
        key = make_key(artist, title)
        if key in seen:
            continue
        seen.add(key)
        favs.append({**fav, "title": title, "artist": artist, "key": key})
    if len(favs) > MAX_FAVORITES:
        raise ValidationError(f"Maksimal {MAX_FAVORITES} lagu favorit.")
    if not desc and not favs:
        raise ValidationError("Isi deskripsi suasana atau tambahkan minimal 1 lagu favorit.")
    if desc and len(desc) < 3 and not favs:
        raise ValidationError("Deskripsi suasana terlalu pendek (minimal 3 karakter).")
    return desc, favs, validate_top_n(top_n)


@dataclass
class CsvParseResult:
    valid: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)   # {"row": n, "reason": str, "raw": str}
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _decode(content: bytes | str) -> str:
    if isinstance(content, str):
        return content
    for encoding in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = content.decode(encoding)
            if encoding == "utf-16" and "\x00" in text:
                continue
            return text
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _detect_delimiter(header_line: str) -> str:
    counts = {d: header_line.count(d) for d in (",", ";", "\t")}
    best = ","
    for delim, count in counts.items():
        if count > counts[best]:
            best = delim
    return best


def _find_column(fieldnames: list[str], aliases: tuple[str, ...]) -> str | None:
    for name in fieldnames:
        if name is not None and name.strip().casefold() in aliases:
            return name
    return None


def parse_favorites_csv(content: bytes | str, existing_keys: set[str] | None = None,
                        max_total: int = MAX_FAVORITES) -> CsvParseResult:
    """Baca CSV favorit (kolom ``judul,artis`` atau ``title,artist``).

    Aturan: trim spasi, dedup (dengan sesama baris & favorit yang sudah ada),
    total favorit maksimal ``max_total``; baris yang ditolak dilaporkan beserta alasannya.
    Nomor baris mengikuti tampilan spreadsheet (header = baris 1).
    """
    result = CsvParseResult()
    existing = set(existing_keys or set())
    if content is None or (isinstance(content, (bytes, str)) and len(content) == 0):
        result.error = "File CSV kosong."
        return result
    if isinstance(content, bytes) and len(content) > MAX_CSV_BYTES:
        result.error = f"Ukuran file terlalu besar (maks {MAX_CSV_BYTES // 1000} KB)."
        return result

    text = _decode(content).lstrip("﻿")
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        result.error = "File CSV kosong atau baris header tidak ada."
        return result

    reader = csv.DictReader(io.StringIO(text), delimiter=_detect_delimiter(lines[0]))
    fieldnames = reader.fieldnames or []
    title_col = _find_column(fieldnames, TITLE_COLUMNS)
    artist_col = _find_column(fieldnames, ARTIST_COLUMNS)
    if not title_col or not artist_col:
        result.error = ("Header CSV harus memuat kolom 'judul' dan 'artis' "
                        "(atau 'title' dan 'artist').")
        return result

    try:
        for row_number, row in enumerate(reader, start=2):
            raw = ", ".join(str(v) for v in row.values() if v)
            title = clean_display(row.get(title_col))
            artist = clean_display(row.get(artist_col))
            if not title and not artist:
                continue  # baris kosong diabaikan tanpa laporan
            try:
                title, artist = validate_song(title, artist)
            except ValidationError as exc:
                result.rejected.append({"row": row_number, "reason": str(exc), "raw": raw})
                continue
            key = make_key(artist, title)
            if key in existing:
                result.rejected.append({"row": row_number, "reason": "Duplikat (sudah ada di daftar favorit).", "raw": raw})
                continue
            if len(existing) >= max_total:
                result.rejected.append({"row": row_number, "reason": f"Melebihi batas {max_total} favorit.", "raw": raw})
                continue
            existing.add(key)
            result.valid.append({"title": title, "artist": artist, "key": key, "source": "csv"})
    except csv.Error as exc:
        result.error = f"Format CSV tidak valid: {exc}"
    return result
