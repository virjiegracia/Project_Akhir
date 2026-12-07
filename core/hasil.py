"""Filter, urut, dan cari pada hasil rekomendasi, serta ringkasan profil selera untuk dashboard dan laporan."""
from .struktur_data import binary_search_awalan, merge_sort

SEMUA_GENRE = "Semua genre"
URUTAN = ["Urutan rekomendasi", "Skor kemiripan", "Popularitas", "Judul (A-Z)"]


def _genre(lagu):
    return {g.lower() for g in lagu.get("genre") or []}


def daftar_genre(daftar):
    return merge_sort({g for lagu in daftar for g in _genre(lagu)}, lambda g: g)


def saring_genre(daftar, genre):
    if not genre or genre == SEMUA_GENRE:
        return list(daftar)
    return [lagu for lagu in daftar if genre in _genre(lagu)]


def urutkan(daftar, cara):
    if cara == "Skor kemiripan":
        return merge_sort(daftar, lambda l: (l.get("skor", 0), l.get("popularitas", 0)), menurun=True)
    if cara == "Popularitas":
        return merge_sort(daftar, lambda l: l.get("popularitas", 0), menurun=True)
    if cara == "Judul (A-Z)":
        return merge_sort(daftar, lambda l: l["judul"].lower())
    return list(daftar)


def cari_judul(daftar, kata):
    """Binary search pada judul. Urutan `daftar` dipertahankan."""
    kata = " ".join(str(kata or "").lower().split())
    if not kata:
        return list(daftar)
    # setiap kata di judul jadi titik awal, supaya "matahari" juga menemukan "Mengejar Matahari"
    indeks = []
    for lagu in daftar:
        kata_judul = lagu["judul"].lower().split()
        for i in range(len(kata_judul)):
            indeks.append((" ".join(kata_judul[i:]), lagu["kunci"]))
    indeks = merge_sort(indeks, lambda x: x[0])
    ketemu = {kunci for _, kunci in binary_search_awalan(indeks, kata, lambda x: x[0])}
    return [lagu for lagu in daftar if lagu["kunci"] in ketemu]


def hitung_genre(daftar):
    """[(genre, jumlah lagu)], terbanyak dulu. Satu lagu bisa punya beberapa genre."""
    jumlah = {}
    for lagu in daftar:
        for g in _genre(lagu) or {"tanpa genre"}:
            jumlah[g] = jumlah.get(g, 0) + 1
    return merge_sort(list(jumlah.items()), lambda x: (-x[1], x[0]))


def ringkasan(hasil):
    """Baris (keterangan, isi) tentang preferensi pengguna dan profil selera dari hasil rekomendasi."""
    daftar = hasil.get("lagu") or []
    tag = hasil.get("tag") or {}
    suasana = (hasil.get("ringkasan_ai") or {}).get("suasana") or ", ".join(tag.get("mood") or []) or "-"
    favorit = "; ".join(f"{l['judul']} - {l['artis']}" for l in hasil.get("favorit_bergenre") or []) or "-"
    genre = ", ".join(f"{g} ({n} lagu)" for g, n in hitung_genre(daftar)[:3]) or "-"
    rata = round(sum(l.get("kemiripan", 0) for l in daftar) / len(daftar)) if daftar else 0
    tahun = [l["tahun"] for l in daftar if l.get("tahun")]
    dari_ai = sum(1 for l in daftar if l.get("urutan_ai"))
    return [
        ("Deskripsi suasana", hasil.get("teks") or "-"),
        ("Suasana yang terbaca", suasana),
        ("Lagu favorit", favorit),
        ("Jumlah rekomendasi", f"{len(daftar)} lagu"),
        ("Genre dominan", genre),
        ("Rata-rata kemiripan", f"{rata}%"),
        ("Rentang tahun rilis", f"{min(tahun)} - {max(tahun)}" if tahun else "-"),
        ("Pilihan Gemini", f"{dari_ai} dari {len(daftar)} lagu"),
    ]
