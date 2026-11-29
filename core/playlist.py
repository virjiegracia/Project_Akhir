"""Pengelola daftar favorit dan playlist (List + Set + Stack + PlayQueue).

- List  : menyimpan urutan lagu (list of dict).
- Set   : mencegah duplikat secara O(1) berdasarkan ``make_key``.
- Stack : Undo penghapusan lagu playlist (kembali ke posisi semula).
- Queue : antrean putar (PlayQueue berbasis deque).
"""
from __future__ import annotations

from core.algorithms import binary_search_all, binary_search_prefix, merge_sort
from core.config import MAX_FAVORITES
from core.data_structures import PlayQueue, Stack
from core.models import make_key


def _key_of(song: dict) -> str:
    return song.get("key") or make_key(song.get("artist"), song.get("title"))


class FavoriteList:
    """Daftar lagu favorit (maks 20) dengan pencegahan duplikat via set."""

    def __init__(self, max_size: int = MAX_FAVORITES) -> None:
        self.items: list[dict] = []
        self._keys: set[str] = set()
        self.max_size = max_size

    def add(self, song: dict) -> tuple[bool, str]:
        key = _key_of(song)
        if key in self._keys:
            return False, f"{song.get('title')} sudah ada di favorit."
        if len(self.items) >= self.max_size:
            return False, f"Maksimal {self.max_size} lagu favorit."
        entry = {**song, "key": key}
        self.items.append(entry)
        self._keys.add(key)
        return True, f"{song.get('title')} ditambahkan ke favorit."

    def remove(self, index: int) -> dict | None:
        if not 0 <= index < len(self.items):
            return None
        song = self.items.pop(index)
        self._keys.discard(song["key"])
        return song

    def keys(self) -> set[str]:
        return set(self._keys)

    def clear(self) -> None:
        self.items.clear()
        self._keys.clear()

    def __len__(self) -> int:
        return len(self.items)


class Playlist:
    """Playlist dengan Undo (Stack) dan pencarian binary search."""

    def __init__(self) -> None:
        self.items: list[dict] = []
        self._keys: set[str] = set()
        self.undo_stack = Stack()

    def contains(self, song: dict) -> bool:
        return _key_of(song) in self._keys

    def add(self, song: dict) -> tuple[bool, str]:
        key = _key_of(song)
        if key in self._keys:
            return False, f"{song.get('title')} sudah ada di playlist."
        self.items.append({**song, "key": key})
        self._keys.add(key)
        return True, f"{song.get('title')} ditambahkan ke playlist."

    def remove(self, index: int) -> dict | None:
        """Hapus lagu di ``index`` dan simpan (lagu, posisi) ke stack Undo. O(n) untuk pop list."""
        if not 0 <= index < len(self.items):
            return None
        song = self.items.pop(index)
        self._keys.discard(song["key"])
        self.undo_stack.push({"song": song, "index": index})
        return song

    def undo(self) -> dict | None:
        """Kembalikan lagu terakhir yang dihapus ke posisi semula (LIFO)."""
        while not self.undo_stack.is_empty():
            record = self.undo_stack.pop()
            song = record["song"]
            if song["key"] in self._keys:  # sudah ditambahkan lagi secara manual
                continue
            index = min(record["index"], len(self.items))
            self.items.insert(index, song)
            self._keys.add(song["key"])
            return song
        return None

    def can_undo(self) -> bool:
        return not self.undo_stack.is_empty()

    def search(self, query: str, prefix: bool = True) -> list[dict]:
        """Urutkan judul dengan merge_sort, lalu binary search (prefix atau exact)."""
        sorted_items = merge_sort(self.items, key="title")
        if prefix:
            return binary_search_prefix(sorted_items, query, key="title")
        return binary_search_all(sorted_items, query, key="title")

    def clear(self) -> None:
        self.items.clear()
        self._keys.clear()
        self.undo_stack.clear()

    def __len__(self) -> int:
        return len(self.items)


class Player:
    """Antrean putar + lagu yang sedang diputar."""

    def __init__(self) -> None:
        self.queue = PlayQueue()
        self.now_playing: dict | None = None

    def enqueue(self, song: dict) -> None:
        self.queue.enqueue(dict(song))

    def enqueue_many(self, songs: list[dict]) -> int:
        for song in songs:
            self.enqueue(song)
        return len(songs)

    def play_next(self) -> dict | None:
        if self.queue.is_empty():
            self.now_playing = None
            return None
        self.now_playing = self.queue.dequeue()
        return self.now_playing

    def clear(self) -> None:
        self.queue.clear()
        self.now_playing = None
