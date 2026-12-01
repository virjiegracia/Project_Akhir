import importlib
import sys
import time
import types
from pathlib import Path

import requests

AKAR = Path(__file__).resolve().parent.parent
if str(AKAR) not in sys.path:
    sys.path.insert(0, str(AKAR))

dz = importlib.import_module("services.deezer")
pencarian = importlib.import_module("core.search")


class RespPalsu:
    def __init__(self, data=None, status=200, json_rusak=False):
        self._data = data
        self.status_code = status
        self._rusak = json_rusak

    def json(self):
        if self._rusak:
            raise ValueError("bukan json")
        return self._data


class SesiPalsu:
    def __init__(self, penangan):
        self.penangan = penangan
        self.panggilan = []

    def get(self, url, params=None, timeout=None):
        jalur = url.replace(dz.ALAMAT_DASAR, "")
        self.panggilan.append((jalur, dict(params or {})))
        hasil = self.penangan(jalur, dict(params or {}), len(self.panggilan))
        if isinstance(hasil, Exception):
            raise hasil
        return hasil


def pasang(penangan):
    sesi = SesiPalsu(penangan)
    dz._sesi = lambda: sesi
    dz._cache.kosongkan()
    dz._pembatas = dz.PembatasPermintaan(batas=100000, jendela=5.0)
    dz.time = types.SimpleNamespace(sleep=lambda detik: None, monotonic=time.monotonic, time=time.time)
    return sesi


def trek(id_lagu, judul, artis, artis_id=1, rank=1000, preview="https://p/1.mp3", album_id=10):
    return {
        "id": id_lagu,
        "title": judul,
        "rank": rank,
        "duration": 200,
        "preview": preview,
        "link": f"https://www.deezer.com/track/{id_lagu}",
        "artist": {"id": artis_id, "name": artis},
        "album": {"id": album_id, "title": "Album", "cover_medium": "https://c/1.jpg"},
    }


def test_cari_trek_membaca_data_dan_membuang_duplikat():
    pasang(lambda jalur, p, n: RespPalsu({"data": [trek(1, "Dan", "Sheila On 7"), trek(1, "Dan", "Sheila On 7"), {"id": 0}, None]}))
    hasil = dz.cari_trek("dan")
    assert len(hasil) == 1
    lagu = hasil[0]
    assert lagu["judul"] == "Dan" and lagu["artis"] == "Sheila On 7"
    assert lagu["kunci"] == "sheila on 7 | dan"
    assert lagu["cover"] == "https://c/1.jpg" and lagu["preview"] == "https://p/1.mp3" and lagu["durasi"] == 200
    assert dz.cari_trek("   ") == []


def test_lagu_tidak_bisa_diputar_dilewati():
    data = trek(2, "Sephia", "Sheila On 7")
    data["readable"] = False
    pasang(lambda jalur, p, n: RespPalsu({"data": [data]}))
    assert dz.cari_trek("sephia") == []


def test_kuota_habis_dicoba_ulang_lalu_berhasil():
    def penangan(jalur, p, n):
        if n == 1:
            return RespPalsu({"error": {"type": "Exception", "message": "Quota limit exceeded", "code": 4}})
        return RespPalsu({"data": [trek(3, "Pupus", "Dewa 19")]})
    sesi = pasang(penangan)
    assert [l["judul"] for l in dz.cari_trek("pupus")] == ["Pupus"]
    assert len(sesi.panggilan) == 2


def test_data_tidak_ada_menghasilkan_daftar_kosong():
    pasang(lambda jalur, p, n: RespPalsu({"error": {"type": "DataException", "message": "no data", "code": 800}}))
    assert dz.radio_artis(99) == []


def test_http_500_dicoba_ulang():
    def penangan(jalur, p, n):
        return RespPalsu({}, status=503) if n == 1 else RespPalsu({"data": [trek(4, "Kangen", "Dewa 19")]})
    sesi = pasang(penangan)
    assert len(dz.cari_trek("kangen")) == 1
    assert len(sesi.panggilan) == 2


def test_koneksi_putus_menjadi_deezer_error():
    for galat in (requests.ConnectionError("putus"), requests.Timeout("lama")):
        pasang(lambda jalur, p, n, g=galat: g)
        try:
            dz.cari_trek("apa saja")
        except dz.DeezerError as hasil:
            assert "Tidak dapat terhubung" in str(hasil)
        else:
            raise AssertionError("seharusnya DeezerError")


def test_json_rusak_menjadi_deezer_error():
    pasang(lambda jalur, p, n: RespPalsu(json_rusak=True))
    try:
        dz.cari_trek("rusak")
    except dz.DeezerError:
        pass
    else:
        raise AssertionError("seharusnya DeezerError")


def test_cache_mencegah_panggilan_berulang():
    sesi = pasang(lambda jalur, p, n: RespPalsu({"data": [trek(5, "Separuh Aku", "NOAH")]}))
    dz.cari_trek("separuh aku")
    dz.cari_trek("separuh aku")
    assert len(sesi.panggilan) == 1


def test_artis_terkait_playlist_dan_album():
    def penangan(jalur, p, n):
        if jalur.endswith("/related"):
            return RespPalsu({"data": [{"id": 7, "name": "NOAH"}, {"name": "tanpa id"}]})
        if jalur == "/search/playlist":
            return RespPalsu({"data": [{"id": 8, "title": "Galau", "nb_tracks": "25"}, {"title": "rusak"}]})
        if jalur.startswith("/playlist/"):
            return RespPalsu({"data": [trek(6, "Bintang di Surga", "NOAH")]})
        if jalur.startswith("/album/"):
            return RespPalsu({"label": "Musica Studio's", "genres": {"data": [{"id": 132, "name": "Pop"}]}})
        if jalur.startswith("/track/"):
            return RespPalsu({"id": 6, "isrc": "idm123"})
        return RespPalsu({}, status=404)
    pasang(penangan)
    assert dz.artis_terkait(1) == [(7, "NOAH")]
    assert dz.cari_playlist("galau") == [{"id": 8, "judul": "Galau", "jumlah": 25}]
    assert [l["judul"] for l in dz.lagu_playlist(8)] == ["Bintang di Surga"]
    assert dz.info_album(10) == {"genre": ["Pop"], "label": "Musica Studio's"}
    assert dz.info_album(None) == {"genre": [], "label": ""}
    assert dz.isrc_lagu(6) == "IDM123"


def test_pencarian_memeriksa_panjang_kata():
    pasang(lambda jalur, p, n: RespPalsu({"data": []}))
    assert pencarian.cari_lagu("a")[1] is not None
    assert pencarian.cari_lagu("   ")[1] is not None
    assert pencarian.cari_lagu("x" * 500)[1] is not None


def test_pencarian_nama_artis_menampilkan_lagu_teratas_lebih_dulu():
    def penangan(jalur, p, n):
        if jalur == "/search":
            return RespPalsu({"data": [trek(20, "Hati-Hati di Jalan", "Tulus", artis_id=5), trek(21, "Tulus", "Orang Lain", artis_id=6)]})
        if jalur == "/artist/5/top":
            return RespPalsu({"data": [trek(22, "Monokrom", "Tulus", artis_id=5), trek(20, "Hati-Hati di Jalan", "Tulus", artis_id=5)]})
        return RespPalsu({}, status=404)
    pasang(penangan)
    hasil, pesan = pencarian.cari_lagu("tulus")
    assert pesan is None
    assert [l["judul"] for l in hasil] == ["Monokrom", "Hati-Hati di Jalan", "Tulus"]


def test_pencarian_tidak_ditemukan_dan_galat_menjadi_pesan():
    pasang(lambda jalur, p, n: RespPalsu({"data": []}))
    hasil, pesan = pencarian.cari_lagu("zzzzzz")
    assert hasil == [] and "tidak ditemukan" in pesan
    pasang(lambda jalur, p, n: requests.ConnectionError("putus"))
    hasil, pesan = pencarian.cari_lagu("tulus")
    assert hasil == [] and "Tidak dapat terhubung" in pesan


def test_cari_lagu_tepat_untuk_baris_csv():
    def penangan(jalur, p, n):
        if 'artist:"Raisa"' in p.get("q", ""):
            return RespPalsu({"data": [trek(30, "Kali Kedua", "Raisa")]})
        return RespPalsu({"data": [trek(31, "Lagu Lain", "Artis Lain")]})
    pasang(penangan)
    assert pencarian.cari_lagu_tepat("Kali Kedua", "Raisa")["judul"] == "Kali Kedua"
    assert pencarian.cari_lagu_tepat("Tidak Ada", "Band Tidak Ada") is None


def test_cocokkan_banyak_gagal_semua_menjadi_deezer_error():
    pasang(lambda jalur, p, n: requests.ConnectionError("putus"))
    try:
        pencarian.cocokkan_banyak([("Dan", "Sheila On 7"), ("Pupus", "Dewa 19")])
    except dz.DeezerError:
        pass
    else:
        raise AssertionError("seharusnya DeezerError")
    pasang(lambda jalur, p, n: RespPalsu({"data": []}))
    assert pencarian.cocokkan_banyak([("Dan", "Sheila On 7")]) == [None]
    assert pencarian.cocokkan_banyak([]) == []


if __name__ == "__main__":
    daftar = [(nama, fungsi) for nama, fungsi in sorted(globals().items()) if nama.startswith("test_") and callable(fungsi)]
    gagal = 0
    for nama, fungsi in daftar:
        try:
            fungsi()
            print(f"OK     {nama}")
        except Exception as galat:
            gagal += 1
            print(f"GAGAL  {nama}: {galat!r}")
    print(f"{len(daftar) - gagal} dari {len(daftar)} tes lulus.")
    raise SystemExit(1 if gagal else 0)
