import math
from concurrent.futures import ThreadPoolExecutor

from services import deezer as dz
from services import gemini as gm

from . import bahasa as bh
from . import era as er
from .cache import CacheLagu, buat_kunci
from .search import cocokkan_banyak
from .struktur_data import jaccard, merge_sort

BOBOT_MUNCUL = 0.5
BOBOT_TAG = 0.3
BOBOT_POPULARITAS = 0.2
BOBOT_ERA_MUNCUL = 0.4
BOBOT_ERA_TAG = 0.2
BOBOT_ERA_POPULARITAS = 0.1
BOBOT_ERA = 0.3
MAKS_ARTIS_SUMBER = 6
MAKS_ARTIS_TERKAIT = 2
MAKS_PER_ARTIS = 2
KELIPATAN_AI = 2.0  # Gemini diminta lebih banyak karena sebagian lagunya bisa tidak ditemukan di Deezer


def _jalankan(tugas, pekerja=6):
    hasil = [None] * len(tugas)
    gagal = 0
    if not tugas:
        return hasil, gagal
    with ThreadPoolExecutor(max_workers=pekerja) as eksekutor:
        masa = [eksekutor.submit(fungsi, *argumen) for fungsi, argumen in tugas]
        for i, item in enumerate(masa):
            try:
                hasil[i] = item.result()
            except Exception:
                gagal += 1
    return hasil, gagal


def _artis_sumber(favorit):
    hasil = []
    lihat = set()
    for lagu in favorit:
        artis_id = lagu.get("artis_id")
        if artis_id and artis_id not in lihat:
            lihat.add(artis_id)
            hasil.append((artis_id, lagu["artis"]))
    return hasil[:MAKS_ARTIS_SUMBER]


def _pilih_playlist(daftar, jumlah=1):
    cukup = [item for item in daftar or [] if item["jumlah"] >= 10]
    sisa = [item for item in daftar or [] if item["jumlah"] < 10]
    return (cukup + sisa)[:jumlah]


def _kata_kunci_sumber(tag):
    kata = list(tag.get("kata_kunci", []))[:2]
    permintaan = tag.get("bahasa", "")
    mood = (tag.get("mood") or [""])[0]
    kata_era = er.kata_kunci_era(tag, mood)
    for tambahan in tag.get("kueri_tambahan", []):
        if tambahan not in kata:
            kata.append(tambahan)
    if permintaan:
        asal = "indonesia" if permintaan == "indonesia" else "barat"
        # kata "indonesia" dari ketikan pengguna tidak boleh membuat query khusus bahasa terlewat
        dasar = f"lagu {asal} {mood}".strip()
        if dasar not in kata:
            kata.append(dasar)
        if kata_era:
            gabungan = f"{kata_era} {asal}".strip()
            if gabungan not in kata:
                kata.append(gabungan)
            if tag.get("era") == er.ERA_BARU and not tag.get("tahun_min"):
                kata.append(f"hits {asal} {er.tahun_sekarang()}")
        return kata[:7]
    if kata_era and kata_era not in kata:
        kata.append(kata_era)
    return kata[:5]


def _bobot(tag):
    if tag.get("era"):
        return BOBOT_ERA_MUNCUL, BOBOT_ERA_TAG, BOBOT_ERA_POPULARITAS, BOBOT_ERA
    return BOBOT_MUNCUL, BOBOT_TAG, BOBOT_POPULARITAS, 0.0


def _kumpulkan_sumber(favorit, tag):
    tugas, label = [], []
    for artis_id, nama in _artis_sumber(favorit):
        tugas.append((dz.radio_artis, (artis_id,)))
        label.append(("radio", nama))
        tugas.append((dz.artis_terkait, (artis_id,)))
        label.append(("terkait", nama))
    for kata in _kata_kunci_sumber(tag):
        tugas.append((dz.cari_playlist, (kata,)))
        label.append(("playlist_era" if er.query_era(kata) else "playlist", kata))
    hasil, gagal = _jalankan(tugas)

    sumber = []
    tugas_lanjut, label_lanjut = [], []
    for (jenis, nama), isi in zip(label, hasil):
        if not isi:
            continue
        if jenis == "radio":
            sumber.append(("radio", nama, isi))
        elif jenis == "terkait":
            for artis_id, _ in isi[:MAKS_ARTIS_TERKAIT]:
                tugas_lanjut.append((dz.lagu_teratas, (artis_id, 5)))
                label_lanjut.append(("terkait", nama))
        else:
            for playlist in _pilih_playlist(isi, 3 if (tag.get("bahasa") and tag.get("era")) else 2 if (tag.get("bahasa") or tag.get("era")) else 1):
                tugas_lanjut.append((dz.lagu_playlist, (playlist["id"], 50)))
                label_lanjut.append((jenis, nama))
    hasil_lanjut, gagal_lanjut = _jalankan(tugas_lanjut)
    for (jenis, nama), isi in zip(label_lanjut, hasil_lanjut):
        if isi:
            sumber.append((jenis, nama, isi))

    total = len(tugas) + len(tugas_lanjut)
    if total and gagal + gagal_lanjut == total:
        raise dz.DeezerError(dz.PESAN_GAGAL)
    return sumber


MAKS_RONDE_AI = 3


def _saring_pilihan(pilihan):
    """Menyaring satu batch pilihan Gemini lewat tiga penjaga. Mengembalikan (lagu lolos, jumlah tema ditolak, jumlah tidak ditemukan)."""
    # penjaga 1: tema lirik versi Gemini saat memilih harus sesuai suasana pengguna
    sesuai = [p for p in pilihan if gm.tema_sesuai(p["suasana"], p["tema"])]
    # penjaga 2: Gemini menilai lagu-lagu itu lagi di panggilan terpisah tanpa tahu suasana pengguna,
    # supaya label tema tidak ikut menyesuaikan diri dengan suasana yang diminta
    try:
        periksa = gm.periksa_lagu([(p["judul"], p["artis"]) for p in sesuai])
    except gm.GeminiError:
        periksa = None  # pemeriksaan gagal: pakai penjaga 1 saja
    if periksa is not None:
        lolos = []
        for i, p in enumerate(sesuai):
            nilai = periksa.get(i)
            if nilai and nilai["yakin"] and gm.tema_sesuai(p["suasana"], nilai["tema"]) and (p["suasana"] not in ("senang", "semangat") or nilai["musik_ceria"]):
                lolos.append(dict(p, tema=nilai["tema"]))  # tema yang tampil ke pengguna = hasil penilai independen
        sesuai = lolos
    ditolak = len(pilihan) - len(sesuai)
    # penjaga 3: lagu karangan atau pasangan artis yang salah tidak ketemu di Deezer, jadi dibuang
    ditemukan = cocokkan_banyak([(p["judul"], p["artis"]) for p in sesuai])
    hasil = [(p, lagu) for p, lagu in zip(sesuai, ditemukan) if lagu]
    return hasil, ditolak, len(sesuai) - len(hasil)


def _lagu_ai(teks, favorit, jumlah, era=""):
    """Lagu pilihan Gemini yang lolos tiga penjaga, urutannya tetap seperti pilihan Gemini.
    Bila kurang dari jumlah yang diminta, Gemini diminta lagi (maksimal MAKS_RONDE_AI kali) dengan daftar lagu yang sudah dicoba.
    Mengembalikan (lagu, ringkasan)."""
    hasil, lihat, dicoba, daftar_dicoba = [], set(), set(), []
    ringkasan = {"suasana": "", "saran": 0, "tema_tidak_sesuai": 0, "tidak_ditemukan": 0}
    for ronde in range(MAKS_RONDE_AI):
        kurang = jumlah - len(hasil)
        if kurang <= 0:
            break
        banyak = math.ceil(jumlah * KELIPATAN_AI) if ronde == 0 else max(5, math.ceil(kurang * 3))
        try:
            pilihan = gm.rekomendasi_lagu(teks, favorit, banyak, era, daftar_dicoba)
        except gm.GeminiError:
            if ronde == 0:
                raise  # galat pada panggilan pertama ditangani pemanggil (cara cadangan + pesan ke pengguna)
            break
        baru = [p for p in pilihan if buat_kunci(p["artis"], p["judul"]) not in dicoba]
        if not baru:
            break
        for p in baru:
            dicoba.add(buat_kunci(p["artis"], p["judul"]))
            daftar_dicoba.append(f"{p['judul']} - {p['artis']}")
        ringkasan["suasana"] = ringkasan["suasana"] or baru[0]["suasana"]
        ringkasan["saran"] += len(baru)
        lolos, ditolak, hilang = _saring_pilihan(baru)
        ringkasan["tema_tidak_sesuai"] += ditolak
        ringkasan["tidak_ditemukan"] += hilang
        for p, lagu in lolos:
            if lagu["kunci"] not in lihat and len(hasil) < jumlah:
                lihat.add(lagu["kunci"])
                hasil.append(dict(lagu, alasan_ai=p["alasan"], latar_belakang=p["latar_belakang"], tema=p["tema"], suasana=p["suasana"]))
    return hasil, ringkasan


def _sumber_rekomendasi(favorit, tag, jumlah, teks, lapor):
    """Mengembalikan (sumber, catatan, ringkasan). Bila ada deskripsi suasana, Gemini dipakai dulu dan cara lama jadi cadangan."""
    if teks:
        lapor(10, "Meminta Gemini memilih lagu sesuai suasanamu...")
        try:
            lagu_ai, ringkasan = _lagu_ai(teks, favorit, jumlah, er.petunjuk_gemini(tag))
        except gm.GeminiError as galat:
            lapor(15, "Mengambil lagu mirip dari Deezer...")
            return _kumpulkan_sumber(favorit, tag), str(galat), {}
        # lagu cadangan dari playlist Deezer sengaja tidak dipakai bila Gemini berhasil: playlist tidak melihat suasana,
        # jadi lagu sendu bisa ikut masuk. Lebih baik jumlahnya kurang daripada isinya salah.
        return [("ai", "Gemini", lagu_ai)], "", ringkasan
    lapor(15, "Mengambil lagu mirip dari Deezer...")
    return _kumpulkan_sumber(favorit, tag), "", {}


def _gabung_kandidat(sumber, favorit):
    kunci_favorit = {lagu["kunci"] for lagu in favorit}
    id_favorit = {lagu["id"] for lagu in favorit}
    cache = CacheLagu()
    kandidat = set()
    muncul = {}
    alasan = {}
    for jenis, nama, isi in sumber:
        dalam_daftar = set()
        for lagu in isi:
            kunci = lagu["kunci"]
            if kunci in kunci_favorit or lagu["id"] in id_favorit or kunci in dalam_daftar:
                continue
            dalam_daftar.add(kunci)
            if not cache.ada(kunci):
                cache.simpan(lagu)
            kandidat.add(kunci)
            muncul[kunci] = muncul.get(kunci, 0) + (2 if jenis == "playlist_era" else 1)
            alasan.setdefault(kunci, []).append((jenis, nama))
    return cache, kandidat, muncul, alasan


def _pilih_beragam(urut, jumlah, kunci_urut):
    hitung = {}
    terpilih, sisa = [], []
    for lagu in urut:
        artis = lagu["artis"].lower()
        if hitung.get(artis, 0) < MAKS_PER_ARTIS:
            terpilih.append(lagu)
            hitung[artis] = hitung.get(artis, 0) + 1
        else:
            sisa.append(lagu)
        if len(terpilih) >= jumlah:
            break
    if len(terpilih) < jumlah:
        terpilih.extend(sisa[: jumlah - len(terpilih)])
        terpilih = merge_sort(terpilih, kunci_urut, menurun=True)
    return terpilih


def _saring_bahasa(kolam, permintaan, klasifikasi_bahasa=None):
    hasil_luar = {}
    if klasifikasi_bahasa is not None:
        try:
            hasil_luar = klasifikasi_bahasa(kolam) or {}
        except Exception:
            hasil_luar = {}
    belum = []
    for lagu in kolam:
        if lagu["id"] in hasil_luar:
            lagu["bahasa"] = hasil_luar[lagu["id"]]
        elif not lagu.get("bahasa"):
            if lagu.get("isrc", "").startswith("ID") or bh.label_indonesia(lagu.get("label")):
                lagu["bahasa"] = "id"
            else:
                belum.append(lagu)
    if belum:
        hasil_isrc, _ = _jalankan([(dz.isrc_lagu, (lagu["id"],)) for lagu in belum], pekerja=8)
        for lagu, isrc in zip(belum, hasil_isrc):
            lagu["isrc"] = isrc or ""
            lagu["bahasa"] = "id" if lagu["isrc"].startswith("ID") else "asing"
    return [lagu for lagu in kolam if bh.cocok_bahasa(lagu.get("bahasa", ""), permintaan)]


def teks_sumber(lagu):
    bagian = []
    for jenis, nama in lagu.get("alasan") or []:
        if jenis == "ai":
            teks = "pilihan Gemini berdasarkan suasanamu"
        elif jenis == "radio":
            teks = f"radio artis {nama}"
        elif jenis == "terkait":
            teks = f"artis yang mirip dengan {nama}"
        else:
            teks = f"playlist bertema \"{nama}\""
        if teks not in bagian:
            bagian.append(teks)
    return ", ".join(bagian) or "-"


def teks_alasan(lagu, genre_suasana, genre_pengguna, tag):
    """Menjelaskan dengan kalimat biasa komponen skor yang membuat lagu ini terpilih."""
    bagian = []
    if lagu.get("urutan_ai"):
        bagian.append(f"Pilihan Gemini urutan ke-{lagu['urutan_ai']}, lolos cek tema lirik dan ditemukan di Deezer.")
        if lagu.get("suasana") in gm.COCOK:
            bagian.append(f"Tema liriknya {lagu['tema']}, sesuai dengan suasana {lagu['suasana']} yang kamu inginkan.")
    if len(lagu.get("alasan") or []) >= 2:
        # satu tema bisa menghasilkan beberapa playlist, jadi yang dihitung daftar lagunya, bukan temanya
        bagian.append(f"Muncul di {len(lagu['alasan'])} daftar lagu dari sumber di atas.")
    genre = lagu.get("genre") or []
    dari_suasana = [g.lower() for g in genre if g.lower() in genre_suasana]
    dari_favorit = [g.lower() for g in genre if g.lower() in genre_pengguna and g.lower() not in genre_suasana]
    if dari_suasana:
        bagian.append(f"Genre {', '.join(dari_suasana)} sesuai dengan suasana yang kamu tulis.")
    if dari_favorit:
        bagian.append(f"Genre {', '.join(dari_favorit)} sama dengan lagu favoritmu.")
    if lagu.get("nilai_pop", 0) >= 0.5:
        bagian.append("Termasuk lagu yang populer di Deezer.")
    if tag.get("era") and lagu.get("tahun") and lagu.get("nilai_era", 0) >= 0.8:
        bagian.append(f"Rilis {lagu['tahun']}, cocok dengan kriteria {er.teks_era(tag)}.")
    return " ".join(bagian) or "Skornya termasuk yang tertinggi di antara lagu yang ditemukan."


def _hasil_kosong(tag, jumlah):
    return {"lagu": [], "tag": tag, "bahasa": tag.get("bahasa", ""), "jumlah_diminta": jumlah, "favorit_bergenre": []}


def buat_rekomendasi(favorit, tag, jumlah, lapor=None, klasifikasi_bahasa=None, teks=""):
    if lapor is None:
        def lapor(persen, teks):
            return None

    favorit = list(favorit or [])
    tag = dict(tag or {})
    jumlah = max(1, int(jumlah))
    permintaan = tag.get("bahasa", "")

    sumber, catatan_ai, ringkasan_ai = _sumber_rekomendasi(favorit, tag, jumlah, str(teks or "").strip(), lapor)
    urutan_ai = {lagu["kunci"]: i for jenis, _, isi in sumber if jenis == "ai" for i, lagu in enumerate(isi)}
    if urutan_ai:
        tag["dari_ai"] = True
    cache, kandidat, muncul, alasan = _gabung_kandidat(sumber, favorit)
    if not kandidat:
        return _hasil_kosong(tag, jumlah)

    maks_muncul = max([muncul[k] for k in kandidat if k not in urutan_ai] or [1])
    maks_pop = max(cache.ambil(k)["popularitas"] for k in kandidat) or 1
    daftar = []
    for kunci in kandidat:
        lagu = dict(cache.ambil(kunci))
        if kunci in urutan_ai:
            lagu["urutan_ai"] = urutan_ai[kunci] + 1
            # pilihan teratas Gemini bernilai 1, makin ke bawah makin kecil sampai mendekati 0,5
            lagu["nilai_muncul"] = 1 - 0.5 * urutan_ai[kunci] / len(urutan_ai)
        else:
            # lagu cadangan maksimal 0,5 supaya tidak mengalahkan pilihan Gemini
            lagu["nilai_muncul"] = muncul[kunci] / maks_muncul * (0.5 if urutan_ai else 1)
        lagu["nilai_pop"] = lagu["popularitas"] / maks_pop
        lagu["alasan"] = alasan[kunci]
        daftar.append(lagu)

    bobot_pop_awal = 0.05 if tag.get("era") else BOBOT_POPULARITAS
    # lagu pilihan Gemini selalu di atas lagu cadangan dari playlist
    pra_urut = merge_sort(
        daftar,
        lambda l: (l["kunci"] in urutan_ai, BOBOT_MUNCUL * l["nilai_muncul"] + bobot_pop_awal * l["nilai_pop"], l["popularitas"], l["kunci"]),
        menurun=True,
    )
    if permintaan:
        for lagu in pra_urut:
            lagu["bahasa"] = bh.bahasa_judul(lagu["judul"])
        pra_urut = [lagu for lagu in pra_urut if not lagu["bahasa"] or bh.cocok_bahasa(lagu["bahasa"], permintaan)]
        ukuran_kolam = max(60 if tag.get("era") else 40, jumlah * 4)
    else:
        ukuran_kolam = max(30, jumlah * 3)
    if tag.get("era"):
        ukuran_kolam = max(ukuran_kolam, 120 if permintaan else 80, jumlah * 6)
    kolam = pra_urut[: min(len(pra_urut), ukuran_kolam)]

    lapor(40, "Mengambil genre lagu dari Deezer...")
    album_ids = []
    lihat = set()
    for lagu in kolam + favorit:
        album_id = lagu.get("album_id")
        if album_id and album_id not in lihat:
            lihat.add(album_id)
            album_ids.append(album_id)
    hasil_album, _ = _jalankan([(dz.info_album, (album_id,)) for album_id in album_ids], pekerja=8)
    peta_info = {album_id: (info or {"genre": [], "label": "", "tahun": 0}) for album_id, info in zip(album_ids, hasil_album)}
    for lagu in kolam:
        lagu["label"] = peta_info.get(lagu.get("album_id"), {}).get("label", "")
        lagu["tahun"] = peta_info.get(lagu.get("album_id"), {}).get("tahun", 0)

    if permintaan:
        lapor(55, "Memeriksa bahasa lagu...")
        kolam = _saring_bahasa(kolam, permintaan, klasifikasi_bahasa)
        if not kolam:
            return _hasil_kosong(tag, jumlah)

    lapor(70, "Menghitung skor kemiripan...")
    tag_pengguna = {g.lower() for g in tag.get("genre", [])}
    genre_suasana = set(tag_pengguna)
    favorit_bergenre = []
    for lagu in favorit:
        salinan = dict(lagu)
        salinan["genre"] = list(peta_info.get(lagu.get("album_id"), {}).get("genre", []))
        favorit_bergenre.append(salinan)
        tag_pengguna.update(g.lower() for g in salinan["genre"])

    b_muncul, b_tag, b_pop, b_era = _bobot(tag)
    for lagu in kolam:
        lagu["genre"] = list(peta_info.get(lagu.get("album_id"), {}).get("genre", []))
        lagu["nilai_tag"] = jaccard({g.lower() for g in lagu["genre"]}, tag_pengguna)
        lagu["nilai_era"] = er.nilai_era(lagu.get("tahun", 0), tag)
        lagu["skor"] = round(
            b_muncul * lagu["nilai_muncul"]
            + b_tag * lagu["nilai_tag"]
            + b_pop * lagu["nilai_pop"]
            + b_era * lagu["nilai_era"],
            4,
        )
        lagu["kemiripan"] = int(round(lagu["skor"] * 100))
        lagu["sumber"] = teks_sumber(lagu)
        lagu["alasan_sistem"] = teks_alasan(lagu, genre_suasana, tag_pengguna, tag)

    def kunci_urut(l):
        return (l["kunci"] in urutan_ai, l["skor"], l["popularitas"], l["kunci"])

    kolam = er.saring_era(kolam, tag, jumlah)
    urut = merge_sort(kolam, kunci_urut, menurun=True)
    terpilih = _pilih_beragam(urut, jumlah, kunci_urut)
    return {
        "lagu": terpilih,
        "tag": tag,
        "bahasa": permintaan,
        "jumlah_diminta": jumlah,
        "favorit_bergenre": favorit_bergenre,
        "catatan_ai": catatan_ai,
        "ringkasan_ai": ringkasan_ai,
    }
