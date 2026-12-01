from concurrent.futures import ThreadPoolExecutor

from services import deezer as dz

MIN_PANJANG = 2
MAKS_PANJANG = 100
BATAS_HASIL = 10


def _normal(teks):
    return " ".join(str(teks or "").lower().split())


def _mirip(a, b):
    a = _normal(a)
    b = _normal(b)
    return bool(a) and bool(b) and (a in b or b in a)


def cari_lagu(kata, batas=BATAS_HASIL):
    kata = " ".join(str(kata or "").split())
    if len(kata) < MIN_PANJANG:
        return [], f"Ketik minimal {MIN_PANJANG} karakter untuk mencari."
    if len(kata) > MAKS_PANJANG:
        return [], f"Kata kunci terlalu panjang (maksimal {MAKS_PANJANG} karakter)."
    try:
        hasil_judul = dz.cari_trek(kata, batas)
        hasil_artis = []
        artis = next((lagu for lagu in hasil_judul if _normal(lagu["artis"]) == _normal(kata)), None)
        if artis and artis.get("artis_id"):
            hasil_artis = dz.lagu_teratas(artis["artis_id"], batas)
    except dz.DeezerError as galat:
        return [], str(galat)
    except Exception:
        return [], "Pencarian gagal karena kesalahan tak terduga. Coba lagi."
    lihat = set()
    hasil = []
    for lagu in hasil_artis + hasil_judul:
        if lagu["kunci"] in lihat:
            continue
        lihat.add(lagu["kunci"])
        hasil.append(lagu)
        if len(hasil) >= batas:
            break
    if hasil:
        return hasil, None
    return [], f"Lagu atau artis \"{kata}\" tidak ditemukan di Deezer."


def cari_lagu_tepat(judul, artis):
    for lagu in dz.cari_trek(f'artist:"{artis}" track:"{judul}"', 5):
        if _mirip(lagu["artis"], artis):
            return lagu
    for lagu in dz.cari_trek(f"{artis} {judul}", 8):
        if _mirip(lagu["artis"], artis) and _mirip(lagu["judul"], judul):
            return lagu
    return None


def cocokkan_banyak(pasangan):
    hasil = [None] * len(pasangan)
    gagal = 0
    with ThreadPoolExecutor(max_workers=6) as eksekutor:
        masa = [eksekutor.submit(cari_lagu_tepat, judul, artis) for judul, artis in pasangan]
        for i, tugas in enumerate(masa):
            try:
                hasil[i] = tugas.result()
            except Exception:
                gagal += 1
    if pasangan and gagal == len(pasangan):
        raise dz.DeezerError(dz.PESAN_GAGAL)
    return hasil
