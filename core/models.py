"""Model data inti: dataclass ``Song`` dan fungsi kunci ``make_key``."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any


def normalize_text(value: Any) -> str:
    """Huruf kecil (casefold), buang spasi di ujung, spasi ganda menjadi tunggal."""
    return " ".join(str(value or "").casefold().split())


def make_key(artist: Any, title: Any) -> str:
    """Kunci unik lagu: ``"artis | judul"`` ternormalisasi.

    >>> make_key("  Bon   Iver ", "HOLOCENE")
    'bon iver | holocene'
    """
    return f"{normalize_text(artist)} | {normalize_text(title)}"


_BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_SUFFIX = re.compile(r"\s+-\s+.*$")
_FEAT = re.compile(r"\s+(feat\.?|ft\.?|featuring)\s+.*$", re.IGNORECASE)


def loose_key(artist: Any, title: Any) -> str:
    """Kunci longgar untuk deteksi duplikat versi lain dari lagu yang sama.

    Membuang "(feat. ...)", "[Remastered]", " - Live", dan "feat. X" di judul/artis
    sehingga "Titanium (feat. Sia)" dan "Titanium" dianggap lagu yang sama.
    """
    def strip(text: Any) -> str:
        value = _BRACKETS.sub("", str(text or ""))
        value = _SUFFIX.sub("", value)
        value = _FEAT.sub("", value)
        return normalize_text(value) or normalize_text(text)

    return f"{strip(artist)} | {strip(title)}"


def normalize_key(key: Any) -> str:
    """Normalisasi kunci yang mungkin ditulis ``"Artis|Judul"`` (mis. dari Gemini)."""
    text = str(key or "")
    if "|" not in text:
        return normalize_text(text)
    artist, title = text.split("|", 1)
    return make_key(artist, title)


def clean_display(value: Any, max_len: int = 200) -> str:
    """Teks tampilan: trim + spasi tunggal, tanpa mengubah huruf besar/kecil."""
    return " ".join(str(value or "").split())[:max_len]


def normalize_tags(tags: Any) -> list[str]:
    """Daftar tag huruf kecil, unik, urutan dipertahankan."""
    if not tags:
        return []
    if isinstance(tags, str):
        tags = [t for t in tags.replace(";", ",").split(",")]
    seen: set[str] = set()
    result: list[str] = []
    for tag in tags:
        norm = normalize_text(tag)
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result


@dataclass
class Song:
    """Representasi satu lagu beserta komponen skornya."""

    title: str
    artist: str
    tags: list[str] = field(default_factory=list)
    listeners: int = 0
    url: str = ""
    cover: str | None = None
    preview: str | None = None
    duration: int = 0
    deezer_link: str = ""
    s_similar: float = 0.0
    s_tag: float = 0.0
    s_pop: float = 0.0
    score: float = 0.0
    reason: str = ""
    sources: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.title = clean_display(self.title)
        self.artist = clean_display(self.artist)
        self.tags = normalize_tags(self.tags)
        try:
            self.listeners = max(0, int(float(self.listeners or 0)))
        except (TypeError, ValueError):
            self.listeners = 0

    @property
    def key(self) -> str:
        return make_key(self.artist, self.title)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["key"] = self.key
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Song":
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        payload = {k: v for k, v in (data or {}).items() if k in allowed}
        payload.setdefault("title", "")
        payload.setdefault("artist", "")
        return cls(**payload)
