import threading
import time


def buat_kunci(artis, judul):
    return f"{str(artis).strip().lower()} | {str(judul).strip().lower()}"


class CacheAPI:
    def __init__(self, umur=1800):
        self.umur = umur
        self._data = {}
        self._kunci = threading.Lock()

    def ambil(self, kunci):
        with self._kunci:
            item = self._data.get(kunci)
            if item is None:
                return None
            waktu, nilai = item
            if time.time() - waktu > self.umur:
                del self._data[kunci]
                return None
            return nilai

    def simpan(self, kunci, nilai):
        with self._kunci:
            self._data[kunci] = (time.time(), nilai)

    def kosongkan(self):
        with self._kunci:
            self._data.clear()

    def __len__(self):
        return len(self._data)


class CacheLagu:
    def __init__(self):
        self._data = {}

    def ada(self, kunci):
        return kunci in self._data

    def simpan(self, lagu):
        self._data[lagu["kunci"]] = lagu

    def ambil(self, kunci):
        return self._data.get(kunci)

    def semua(self):
        return list(self._data.values())

    def __len__(self):
        return len(self._data)
