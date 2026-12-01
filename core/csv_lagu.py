import io

import pandas as pd

from core.cache import buat_kunci

NAMA_KOLOM_JUDUL = {"judul", "title", "lagu", "judul lagu", "nama lagu", "track", "song"}
NAMA_KOLOM_ARTIS = {"artis", "artist", "penyanyi", "nama artis", "band", "musisi", "singer"}
MAKS_BARIS = 20


class CSVTidakValid(Exception):
    pass


def _baca_tabel(data):
    for pemisah in (None, ",", ";"):
        for pengodean in ("utf-8-sig", "latin-1"):
            try:
                if pemisah is None:
                    tabel = pd.read_csv(io.BytesIO(data), sep=None, engine="python", encoding=pengodean, dtype=str)
                else:
                    tabel = pd.read_csv(io.BytesIO(data), sep=pemisah, encoding=pengodean, dtype=str)
            except UnicodeDecodeError:
                continue
            except Exception:
                break
            if len(tabel.columns) >= 2:
                return tabel
            break
    return None


def _cari_kolom(tabel, nama_valid):
    for kolom in tabel.columns:
        if str(kolom).strip().lower() in nama_valid:
            return kolom
    return None


def baca_csv(data):
    tabel = _baca_tabel(data)
    if tabel is None:
        raise CSVTidakValid("File CSV tidak dapat dibaca. Pastikan isinya memiliki kolom judul dan artis.")
    kolom_judul = _cari_kolom(tabel, NAMA_KOLOM_JUDUL)
    kolom_artis = _cari_kolom(tabel, NAMA_KOLOM_ARTIS)
    if kolom_judul is None or kolom_artis is None:
        raise CSVTidakValid("File CSV harus memiliki kolom judul dan artis.")
    pasangan = []
    lihat = set()
    for judul, artis in tabel[[kolom_judul, kolom_artis]].itertuples(index=False):
        judul = "" if pd.isna(judul) else " ".join(str(judul).split())
        artis = "" if pd.isna(artis) else " ".join(str(artis).split())
        if not judul or not artis:
            continue
        kunci = buat_kunci(artis, judul)
        if kunci in lihat:
            continue
        lihat.add(kunci)
        pasangan.append((judul, artis))
    if not pasangan:
        raise CSVTidakValid("Tidak ada baris yang berisi judul dan artis.")
    terpotong = len(pasangan) > MAKS_BARIS
    return pasangan[:MAKS_BARIS], terpotong
