import random

from modul.cache import buat_kunci
from modul.rekomendasi import _gabung_kandidat, _pilih_beragam, teks_sumber
from modul.struktur_data import jaccard, merge_sort


def lagu(id_lagu, judul, artis, popularitas=0):
    return {"id": id_lagu, "judul": judul, "artis": artis, "popularitas": popularitas, "kunci": buat_kunci(artis, judul)}


def uji_merge_sort():
    for _ in range(200):
        data = [random.randint(0, 100) for _ in range(random.randint(0, 50))]
        assert merge_sort(data, lambda x: x) == sorted(data)
        assert merge_sort(data, lambda x: x, menurun=True) == sorted(data, reverse=True)
    pasangan = [(1, "a"), (2, "b"), (1, "c"), (2, "d")]
    assert merge_sort(pasangan, lambda x: x[0], menurun=True) == [(2, "b"), (2, "d"), (1, "a"), (1, "c")]
    assert merge_sort([], lambda x: x) == []


def uji_jaccard():
    assert jaccard({"pop"}, {"pop", "rock"}) == 0.5
    assert jaccard({"pop"}, {"pop"}) == 1.0
    assert jaccard(set(), set()) == 0.0
    assert jaccard({"jazz"}, {"rock"}) == 0.0


def uji_gabung_kandidat():
    favorit = [lagu(1, "Dan", "Sheila On 7")]
    sumber = [
        ("radio", "Sheila On 7", [lagu(1, "Dan", "Sheila On 7"), lagu(2, "Sephia", "Sheila On 7"), lagu(3, "Pupus", "Dewa 19")]),
        ("terkait", "Sheila On 7", [lagu(3, "Pupus", "Dewa 19"), lagu(4, "Separuh Aku", "NOAH")]),
        ("playlist", "lagu galau", [lagu(3, "Pupus", "Dewa 19"), lagu(3, "Pupus", "Dewa 19")]),
    ]
    cache, kandidat, muncul, alasan = _gabung_kandidat(sumber, favorit)
    assert buat_kunci("Sheila On 7", "Dan") not in kandidat
    assert len(kandidat) == 3 and len(cache) == 3
    assert muncul[buat_kunci("Dewa 19", "Pupus")] == 3
    assert muncul[buat_kunci("NOAH", "Separuh Aku")] == 1
    contoh = dict(cache.ambil(buat_kunci("Dewa 19", "Pupus")))
    contoh["alasan"] = alasan[buat_kunci("Dewa 19", "Pupus")]
    assert teks_sumber(contoh) == 'radio artis Sheila On 7, artis yang mirip dengan Sheila On 7, playlist bertema "lagu galau"'


def uji_pilih_beragam():
    daftar = [dict(lagu(i, f"Lagu {i}", "A" if i < 5 else f"B{i}"), skor=1 - i / 100) for i in range(10)]

    def kunci(item):
        return (item["skor"], item["popularitas"], item["kunci"])

    hasil = _pilih_beragam(daftar, 5, kunci)
    assert len(hasil) == 5
    assert sum(1 for item in hasil if item["artis"] == "A") == 2
    assert [item["skor"] for item in hasil] == sorted([item["skor"] for item in hasil], reverse=True)
    semua = _pilih_beragam(daftar[:5], 5, kunci)
    assert len(semua) == 5


if __name__ == "__main__":
    uji_merge_sort()
    uji_jaccard()
    uji_gabung_kandidat()
    uji_pilih_beragam()
    print("Semua uji algoritma tahap 1 lulus.")
