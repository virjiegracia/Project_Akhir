import threading
import time
from collections import deque

import requests

from core.cache import CacheAPI, buat_kunci

ALAMAT_DASAR = "https://api.deezer.com"
UMUR_CACHE = 1800
PESAN_GAGAL = "Tidak dapat terhubung ke Deezer. Periksa koneksi internet lalu coba lagi."


class DeezerError(Exception):
    pass


class PembatasPermintaan:
    def __init__(self, batas=40, jendela=5.0):
        self.batas = batas
        self.jendela = jendela
        self.waktu = deque()
        self.kunci = threading.Lock()

    def tunggu(self):
        while True:
            with self.kunci:
                sekarang = time.monotonic()
                while self.waktu and sekarang - self.waktu[0] > self.jendela:
                    self.waktu.popleft()
                if len(self.waktu) < self.batas:
                    self.waktu.append(sekarang)
                    return
                jeda = self.jendela - (sekarang - self.waktu[0]) + 0.05
            time.sleep(max(jeda, 0.05))


_pembatas = PembatasPermintaan()
_cache = CacheAPI(UMUR_CACHE)
_lokal = threading.local()


def _sesi():
    sesi = getattr(_lokal, "sesi", None)
    if sesi is None:
        sesi = requests.Session()
        sesi.headers.update({"User-Agent": "TuneMatch/1.0", "Accept": "application/json"})
        _lokal.sesi = sesi
    return sesi


def _ambil(jalur, parameter=None):
    parameter = dict(parameter or {})
    kunci = jalur + "?" + "&".join(f"{k}={parameter[k]}" for k in sorted(parameter))
    simpanan = _cache.ambil(kunci)
    if simpanan is not None:
        return simpanan
    for percobaan in range(3):
        _pembatas.tunggu()
        try:
            respon = _sesi().get(ALAMAT_DASAR + jalur, params=parameter, timeout=12)
        except requests.RequestException:
            time.sleep(0.8 * (percobaan + 1))
            continue
        if respon.status_code == 429 or respon.status_code >= 500:
            time.sleep(1.2 * (percobaan + 1))
            continue
        if respon.status_code != 200:
            return {}
        try:
            data = respon.json()
        except ValueError:
            time.sleep(0.5)
            continue
        if not isinstance(data, dict):
            return {}
        if "error" in data:
            galat = data.get("error")
            if isinstance(galat, dict) and galat.get("code") == 4:
                time.sleep(1.5 * (percobaan + 1))
                continue
            return {}
        _cache.simpan(kunci, data)
        return data
    raise DeezerError(PESAN_GAGAL)


def _ke_lagu(item):
    if not isinstance(item, dict):
        return None
    try:
        id_lagu = int(item.get("id") or 0)
    except (TypeError, ValueError):
        return None
    if id_lagu <= 0 or item.get("readable") is False:
        return None
    artis = item.get("artist") or {}
    album = item.get("album") or {}
    judul = str(item.get("title") or "").strip()
    nama_artis = str(artis.get("name") or "").strip()
    if not judul or not nama_artis:
        return None
    try:
        durasi = int(item.get("duration") or 0)
    except (TypeError, ValueError):
        durasi = 0
    try:
        popularitas = int(item.get("rank") or 0)
    except (TypeError, ValueError):
        popularitas = 0
    return {
        "id": id_lagu,
        "judul": judul,
        "artis": nama_artis,
        "artis_id": artis.get("id"),
        "album": str(album.get("title") or ""),
        "album_id": album.get("id"),
        "cover": album.get("cover_medium") or album.get("cover") or artis.get("picture_medium") or "",
        "preview": item.get("preview") or "",
        "durasi": durasi,
        "popularitas": popularitas,
        "tautan": item.get("link") or f"https://www.deezer.com/track/{id_lagu}",
        "genre": [],
        "label": "",
        "isrc": str(item.get("isrc") or "").upper(),
        "kunci": buat_kunci(nama_artis, judul),
    }


def _daftar_lagu(isi):
    hasil = []
    lihat = set()
    for item in isi or []:
        lagu = _ke_lagu(item)
        if lagu and lagu["kunci"] not in lihat:
            lihat.add(lagu["kunci"])
            hasil.append(lagu)
    return hasil


def cari_trek(kata, batas=10):
    kata = str(kata or "").strip()
    if not kata:
        return []
    data = _ambil("/search", {"q": kata, "limit": batas})
    return _daftar_lagu(data.get("data"))


def radio_artis(artis_id, batas=25):
    data = _ambil(f"/artist/{artis_id}/radio", {"limit": batas})
    return _daftar_lagu(data.get("data"))


def artis_terkait(artis_id, batas=5):
    data = _ambil(f"/artist/{artis_id}/related", {"limit": batas})
    hasil = []
    for item in data.get("data") or []:
        if isinstance(item, dict) and item.get("id") and item.get("name"):
            hasil.append((item["id"], str(item["name"])))
    return hasil


def lagu_teratas(artis_id, batas=5):
    data = _ambil(f"/artist/{artis_id}/top", {"limit": batas})
    return _daftar_lagu(data.get("data"))


def cari_playlist(kata, batas=5):
    data = _ambil("/search/playlist", {"q": kata, "limit": batas})
    hasil = []
    for item in data.get("data") or []:
        if isinstance(item, dict) and item.get("id"):
            try:
                jumlah = int(item.get("nb_tracks") or 0)
            except (TypeError, ValueError):
                jumlah = 0
            hasil.append({"id": item["id"], "judul": str(item.get("title") or ""), "jumlah": jumlah})
    return hasil


def lagu_playlist(playlist_id, batas=40):
    data = _ambil(f"/playlist/{playlist_id}/tracks", {"limit": batas})
    return _daftar_lagu(data.get("data"))


def _tahun(tanggal):
    try:
        tahun = int(str(tanggal or "")[:4])
    except ValueError:
        return 0
    return tahun if 1900 < tahun < 2100 else 0


def info_album(album_id):
    if not album_id:
        return {"genre": [], "label": "", "tahun": 0}
    data = _ambil(f"/album/{album_id}")
    wadah = data.get("genres")
    genre = wadah.get("data") or [] if isinstance(wadah, dict) else []
    return {
        "genre": [str(g["name"]) for g in genre if isinstance(g, dict) and g.get("name")],
        "label": str(data.get("label") or ""),
        "tahun": _tahun(data.get("release_date")),
    }


def isrc_lagu(id_lagu):
    data = _ambil(f"/track/{id_lagu}")
    return str(data.get("isrc") or "").upper()
