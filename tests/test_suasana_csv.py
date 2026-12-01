import importlib
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
if str(AKAR) not in sys.path:
    sys.path.insert(0, str(AKAR))

cache = importlib.import_module("core.cache")
suasana = importlib.import_module("core.suasana")
bahasa = importlib.import_module("core.bahasa")
csv_lagu = importlib.import_module("core.csv_lagu")


def test_buat_kunci_rapi_dan_huruf_kecil():
    assert cache.buat_kunci("  Sheila On 7 ", "Dan ") == "sheila on 7 | dan"


def test_cache_api_simpan_ambil_dan_kedaluwarsa():
    simpanan = cache.CacheAPI(umur=60)
    assert simpanan.ambil("x") is None
    simpanan.simpan("x", {"data": 1})
    assert simpanan.ambil("x") == {"data": 1} and len(simpanan) == 1
    simpanan.umur = -1
    assert simpanan.ambil("x") is None and len(simpanan) == 0
    simpanan.simpan("y", 2)
    simpanan.kosongkan()
    assert len(simpanan) == 0


def test_cache_lagu_dictionary():
    simpanan = cache.CacheLagu()
    lagu = {"kunci": cache.buat_kunci("Tulus", "Monokrom"), "judul": "Monokrom"}
    assert not simpanan.ada(lagu["kunci"])
    simpanan.simpan(lagu)
    assert simpanan.ada(lagu["kunci"]) and simpanan.ambil(lagu["kunci"])["judul"] == "Monokrom"
    assert simpanan.semua() == [lagu] and len(simpanan) == 1


def test_tag_dari_deskripsi_suasana():
    tag = suasana.tag_dari_teks("ingin lagu santai untuk belajar malam hari...")
    assert tag["genre"] == ["Pop", "Jazz", "Folk"]
    assert tag["mood"][:2] == ["santai", "tenang"]
    assert tag["tempo"] == "lambat"
    assert tag["kata_kunci"] == ["lagu santai", "lagu belajar"]
    assert tag["dari_ai"] is False and tag["bahasa"] == ""


def test_tag_kosong_dan_teks_tanpa_kata_kunci():
    assert suasana.tag_dari_teks("   ") == suasana.tag_kosong()
    tag = suasana.tag_dari_teks("zzzz qqq")
    assert tag["genre"] == [] and tag["kata_kunci"] == ["zzzz qqq"]


def test_tag_membaca_permintaan_bahasa():
    assert suasana.tag_dari_teks("lagu indonesia sedih")["bahasa"] == "indonesia"
    assert suasana.tag_dari_teks("lagu barat buat olahraga")["bahasa"] == "asing"


def test_minta_bahasa():
    assert bahasa.minta_bahasa("lagu indo galau") == "indonesia"
    assert bahasa.minta_bahasa("musik lokal") == "indonesia"
    assert bahasa.minta_bahasa("kpop ceria") == "asing"
    assert bahasa.minta_bahasa("lagu indonesia dan barat") == ""
    assert bahasa.minta_bahasa("lagu santai") == ""


def test_bahasa_judul_lagu():
    assert bahasa.bahasa_judul("Bahagia Lagi") == "id"
    assert bahasa.bahasa_judul("Hati-Hati di Jalan (Live)") == "id"
    assert bahasa.bahasa_judul("Cintaku") == "id"
    assert bahasa.bahasa_judul("LONELIEST GIRL (Feat. Jayden Hammer)") == "asing"
    assert bahasa.bahasa_judul("Someone Like You") == "asing"
    assert bahasa.bahasa_judul("Sadrah") == ""


def test_label_dan_cocok_bahasa():
    assert bahasa.label_indonesia("Sony Music Entertainment Indonesia")
    assert bahasa.label_indonesia("Musica Studio's")
    assert not bahasa.label_indonesia("Atlantic Records")
    assert bahasa.cocok_bahasa("id", "indonesia") and not bahasa.cocok_bahasa("asing", "indonesia")
    assert bahasa.cocok_bahasa("asing", "asing") and bahasa.cocok_bahasa("", "")


def test_csv_valid_dan_dibersihkan():
    isi = "Judul;Artis\nKali Kedua;Raisa\n;\nDan;Sheila On 7\nkali kedua;raisa\n  Monokrom  ;  Tulus \n"
    pasangan, terpotong = csv_lagu.baca_csv(isi.encode("utf-8"))
    assert pasangan == [("Kali Kedua", "Raisa"), ("Dan", "Sheila On 7"), ("Monokrom", "Tulus")]
    assert terpotong is False


def test_csv_nama_kolom_bahasa_inggris():
    pasangan, _ = csv_lagu.baca_csv(b"title,artist\nHolocene,Bon Iver\n")
    assert pasangan == [("Holocene", "Bon Iver")]


def test_csv_dipotong_jika_terlalu_banyak():
    baris = "\n".join(f"Lagu {i},Artis {i}" for i in range(csv_lagu.MAKS_BARIS + 5))
    pasangan, terpotong = csv_lagu.baca_csv(f"judul,artis\n{baris}\n".encode("utf-8"))
    assert len(pasangan) == csv_lagu.MAKS_BARIS and terpotong is True


def test_csv_tidak_valid():
    for isi in (b"nama,umur\nx,1\n", b"", b"judul,artis\n,\n"):
        try:
            csv_lagu.baca_csv(isi)
        except csv_lagu.CSVTidakValid:
            continue
        raise AssertionError(f"seharusnya CSVTidakValid: {isi!r}")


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
