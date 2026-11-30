"""Daftar favorit & riwayat pencarian  -  OCEAN (branch feature/ui-laporan).

Logika murni (tanpa Streamlit) supaya bisa dites. FavoriteList memakai LIST (urutan tampil) + SET (cek duplikat O(1)).
"""
from __future__ import annotations

from typing import Iterable

from core.config import HISTORY_SIZE, MAX_FAVORITES
from core.models import make_key, normalize_text


class FavoriteList:
    def __init__(self, max_items: int = MAX_FAVORITES):
        self.max_items = max_items
        self._items: list[dict] = []     # urutan tampil
        self._keys: set[str] = set()     # cek duplikat O(1)

    @property
    def items(self) -> list[dict]:
        return self._items

    def keys(self) -> set[str]:
        return set(self._keys)

    def add(self, song: dict) -> tuple[bool, str]:
        """Tambah lagu. -> (berhasil, pesan). Ditolak bila kosong, duplikat, atau daftar penuh."""
        title, artist = str(song.get("title", "")).strip(), str(song.get("artist", "")).strip()
        if not title or not artist:
            return False, "Judul dan artis wajib diisi."
        key = make_key(title, artist)
        if key in self._keys:
            return False, f"'{title}' sudah ada di daftar favorit."
        if len(self._items) >= self.max_items:
            return False, f"Daftar favorit penuh (maksimal {self.max_items} lagu)."
        self._items.append({"key": key, "title": title, "artist": artist, "source": song.get("source", "manual")})
        self._keys.add(key)
        return True, f"'{title}' ditambahkan."

    def remove(self, index: int) -> dict | None:
        if not 0 <= index < len(self._items):
            return None
        song = self._items.pop(index)
        self._keys.discard(song["key"])
        return song

    def clear(self) -> None:
        self._items.clear()
        self._keys.clear()

    def __len__(self) -> int:
        return len(self._items)


class SearchHistory:
    """Riwayat pencarian terbaru (paling baru dulu, tanpa duplikat, maks. HISTORY_SIZE)."""

    def __init__(self, size: int = HISTORY_SIZE):
        self.size = size
        self._items: list[str] = []

    def push(self, query: str) -> None:
        query = " ".join(str(query or "").split())
        if not query:
            return
        wanted = normalize_text(query)
        self._items = [q for q in self._items if normalize_text(q) != wanted]
        self._items.insert(0, query)
        del self._items[self.size:]

    def to_list(self) -> list[str]:
        return list(self._items)

    def is_empty(self) -> bool:
        return not self._items

    def extend(self, queries: Iterable[str]) -> None:
        for q in reversed(list(queries)):
            self.push(q)
