import importlib
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
if str(AKAR) not in sys.path:
    sys.path.insert(0, str(AKAR))

dz = importlib.import_module("services.deezer")
pencarian = importlib.import_module("core.search")


def cek_pencarian():
    hasil, pesan = pencarian.cari_lagu("Sheila On 7")
    if hasil:
        return True, f"{len(hasil)} lagu ditemukan untuk 'Sheila On 7'."
    return False, pesan or "Pencarian tidak mengembalikan hasil."


def cek_sampul_dan_pratinjau():
    lagu = pencarian.cari_lagu_tepat("Hati-Hati di Jalan", "Tulus")
    if lagu is None:
        return False, "Lagu contoh tidak ditemukan."
    if lagu["cover"] and lagu["preview"]:
        return True, "Sampul dan pratinjau 30 detik tersedia."
    return False, "Lagu ditemukan, tetapi sampul atau pratinjau kosong."


def cek_radio_artis():
    lagu = pencarian.cari_lagu_tepat("Dan", "Sheila On 7")
    if lagu is None or not lagu.get("artis_id"):
        return False, "Artis contoh tidak ditemukan."
    radio = dz.radio_artis(lagu["artis_id"])
    if radio:
        return True, f"{len(radio)} lagu dari radio artis {lagu['artis']}."
    return False, "Radio artis kosong."


def cek_genre_album():
    lagu = pencarian.cari_lagu_tepat("Kali Kedua", "Raisa")
    if lagu is None:
        return False, "Album contoh tidak ditemukan."
    info = dz.info_album(lagu["album_id"])
    if info["genre"]:
        return True, f"Genre album: {', '.join(info['genre'])}."
    return False, "Genre album kosong."


def jalankan(nama, fungsi):
    try:
        berhasil, pesan = fungsi()
    except dz.DeezerError as galat:
        berhasil, pesan = False, str(galat)
    except Exception as galat:
        berhasil, pesan = False, f"Kesalahan tak terduga: {galat}"
    return nama, berhasil, pesan


def main():
    baris = [
        jalankan("Pencarian", cek_pencarian),
        jalankan("Sampul", cek_sampul_dan_pratinjau),
        jalankan("Radio", cek_radio_artis),
        jalankan("Genre", cek_genre_album),
    ]
    for nama, berhasil, pesan in baris:
        print(f"{'OK   ' if berhasil else 'GAGAL'}  {nama:<10} {pesan}")
    return 0 if all(berhasil for _, berhasil, _ in baris) else 1


if __name__ == "__main__":
    raise SystemExit(main())
