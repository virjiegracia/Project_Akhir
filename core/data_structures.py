"""Struktur data buatan sendiri yang dipakai TuneMatch.

| Struktur   | Implementasi              | Operasi utama                     | Kompleksitas |
|------------|---------------------------|-----------------------------------|--------------|
| SongCache  | dict (hash table)         | get / put / has / get_field       | O(1) rata-rata |
| Stack      | list Python (ujung kanan = top) | push / pop / peek             | O(1) amortized |
| PlayQueue  | collections.deque         | enqueue / dequeue / peek          | O(1)         |
"""
from __future__ import annotations

from collections import deque
from typing import Any, Iterator

from core.models import normalize_key


class SongCache:
    """Cache lagu berbasis dictionary.

    Kunci = ``"artis | judul"`` ternormalisasi (lowercase, strip, spasi tunggal)
    sehingga "Bon Iver | Holocene" dan " bon  iver|holocene " dianggap sama.
    Nilai = dict lagu (title, artist, tags, listeners, similar, ...).

    Kompleksitas: get / put / has / get_field / set_field -> O(1) rata-rata.
    Menyimpan penghitung hit & miss untuk statistik di sidebar.
    """

    def __init__(self) -> None:
        self._data: dict[str, dict] = {}
        self.hits = 0
        self.misses = 0

    @staticmethod
    def _norm(key: str) -> str:
        return normalize_key(key)

    def get(self, key: str) -> dict | None:
        """Ambil dict lagu; hit bila ada, miss bila tidak. O(1)."""
        norm = self._norm(key)
        if norm in self._data:
            self.hits += 1
            return self._data[norm]
        self.misses += 1
        return None

    def put(self, key: str, song: dict) -> None:
        """Simpan/ganti dict lagu. O(1)."""
        self._data[self._norm(key)] = dict(song)

    def has(self, key: str) -> bool:
        """Cek keberadaan kunci tanpa mengubah statistik - dipakai cek duplikat. O(1)."""
        return self._norm(key) in self._data

    def get_field(self, key: str, field_name: str) -> Any:
        """Ambil satu field dari entri. Hit hanya bila field sudah pernah diisi. O(1)."""
        entry = self._data.get(self._norm(key))
        if entry is not None and entry.get(field_name) is not None:
            self.hits += 1
            return entry[field_name]
        self.misses += 1
        return None

    def set_field(self, key: str, field_name: str, value: Any, **base: Any) -> None:
        """Isi satu field; entri dibuat bila belum ada. O(1)."""
        norm = self._norm(key)
        entry = self._data.setdefault(norm, dict(base))
        entry[field_name] = value

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {
            "size": len(self._data),
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": (self.hits / total) if total else 0.0,
        }

    def clear(self) -> None:
        self._data.clear()
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: str) -> bool:
        return self.has(key)


class Stack:
    """Stack (LIFO) buatan sendiri di atas list Python.

    Dipakai untuk: Undo hapus lagu di playlist & riwayat pencarian (5 terakhir).
    Jika ``maxsize`` diisi, elemen paling bawah (paling lama) dibuang saat penuh.

    Kompleksitas: push O(1) amortized (O(n) hanya saat membuang elemen bawah),
    pop O(1), peek O(1), is_empty O(1), size O(1).
    """

    def __init__(self, maxsize: int | None = None) -> None:
        if maxsize is not None and maxsize <= 0:
            raise ValueError("maxsize harus > 0")
        self._items: list[Any] = []
        self.maxsize = maxsize

    def push(self, item: Any) -> None:
        self._items.append(item)
        if self.maxsize is not None and len(self._items) > self.maxsize:
            del self._items[0]

    def pop(self) -> Any:
        if self.is_empty():
            raise IndexError("pop dari stack kosong")
        return self._items.pop()

    def peek(self) -> Any:
        if self.is_empty():
            raise IndexError("peek dari stack kosong")
        return self._items[-1]

    def is_empty(self) -> bool:
        return len(self._items) == 0

    def size(self) -> int:
        return len(self._items)

    def to_list(self) -> list[Any]:
        """Isi stack dari TOP ke bawah (terbaru dulu)."""
        return self._items[::-1]

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return self.size()


class PlayQueue:
    """Antrean putar (FIFO) berbasis ``collections.deque``.

    Kompleksitas: enqueue O(1), dequeue O(1), peek O(1), is_empty O(1),
    size O(1), to_list O(n).
    """

    def __init__(self) -> None:
        self._items: deque = deque()

    def enqueue(self, item: Any) -> None:
        self._items.append(item)

    def dequeue(self) -> Any:
        if self.is_empty():
            raise IndexError("dequeue dari antrean kosong")
        return self._items.popleft()

    def peek(self) -> Any:
        if self.is_empty():
            raise IndexError("peek dari antrean kosong")
        return self._items[0]

    def is_empty(self) -> bool:
        return len(self._items) == 0

    def size(self) -> int:
        return len(self._items)

    def to_list(self) -> list[Any]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return self.size()

    def __iter__(self) -> Iterator[Any]:
        return iter(list(self._items))
