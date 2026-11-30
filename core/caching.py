"""Cache dictionary (hash map)  -  NATALIA (branch feature/api-gemini-cache).

SongCache menyimpan hasil panggilan API supaya lagu/tag yang sama tidak diminta berulang. Kunci:
- lagu : make_key(judul, artis)  -> "artis | judul"
- tag  : "tag:<nama tag>"        (dipakai Recommender untuk lagu teratas per tag)
Tiap kunci menyimpan dict field (mis. {"similar": [...], "tags": [...], "info": {...}}) dan field baru digabung
ke data lama. Pencarian, simpan, dan cek kunci semuanya O(1) rata-rata karena memakai dict bawaan Python.
"""
from __future__ import annotations


class SongCache:
    def __init__(self) -> None:
        self._store: dict[str, dict] = {}
        self.hits = 0
        self.misses = 0

    def has(self, key: str) -> bool:
        return key in self._store

    def get(self, key: str) -> dict | None:
        """Ambil seluruh data sebuah kunci (menghitung hit/miss)."""
        data = self._store.get(key)
        if data is None:
            self.misses += 1
            return None
        self.hits += 1
        return data

    def put(self, key: str, data: dict) -> None:
        """Simpan data; field yang sudah ada ditimpa, field lain dipertahankan."""
        self._store.setdefault(key, {}).update(data)

    def get_field(self, key: str, field: str, default=None):
        """Ambil satu field. Hit dihitung hanya bila field-nya ada."""
        data = self._store.get(key)
        if data is not None and field in data:
            self.hits += 1
            return data[field]
        self.misses += 1
        return default

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {"size": len(self._store), "hits": self.hits, "misses": self.misses,
                "hit_rate": round(self.hits / total, 3) if total else 0.0}

    def clear(self) -> None:
        self._store.clear()
        self.hits = self.misses = 0

    def __len__(self) -> int:
        return len(self._store)

    def __contains__(self, key: str) -> bool:
        return key in self._store
