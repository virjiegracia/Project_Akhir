from concurrent.futures import ThreadPoolExecutor

from services import deezer as dz

from . import bahasa as bh
from .cache import CacheLagu
from .struktur_data import jaccard, merge_sort

BOBOT_MUNCUL = 0.5
BOBOT_TAG = 0.3
BOBOT_POPULARITAS = 0.2
MAKS_ARTIS_SUMBER = 6
MAKS_ARTIS_TERKAIT = 2
MAKS_PER_ARTIS = 2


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
    if permintaan == "indonesia" and not any("indo" in k.lower() for k in kata):
        kata.append(f"lagu indonesia {mood}".strip())
    elif permintaan == "asing" and not any(bh.minta_bahasa(k) == "asing" for k in kata):
        kata.append(f"lagu barat {mood}".strip())
    return kata[:3]


def _kumpulkan_sumber(favorit, tag):
    tugas, label = [], []
    for artis_id, nama in _artis_sumber(favorit):
        tugas.append((dz.radio_artis, (artis_id,)))
        label.append(("radio", nama))
        tugas.append((dz.artis_terkait, (artis_id,)))
        label.append(("terkait", nama))
    for kata in _kata_kunci_sumber(tag):
        tugas.append((dz.cari_playlist, (kata,)))
        label.append(("playlist", kata))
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
            for playlist in _pilih_playlist(isi, 2 if tag.get("bahasa") else 1):
                tugas_lanjut.append((dz.lagu_playlist, (playlist["id"], 50)))
                label_lanjut.append(("playlist", nama))
    hasil_lanjut, gagal_lanjut = _jalankan(tugas_lanjut)
    for (jenis, nama), isi in zip(label_lanjut, hasil_lanjut):
        if isi:
            sumber.append((jenis, nama, isi))

    total = len(tugas) + len(tugas_lanjut)
    if total and gagal + gagal_lanjut == total:
        raise dz.DeezerError(dz.PESAN_GAGAL)
    return sumber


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
            muncul[kunci] = muncul.get(kunci, 0) + 1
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
        if jenis == "radio":
            teks = f"radio artis {nama}"
        elif jenis == "terkait":
            teks = f"artis yang mirip dengan {nama}"
        else:
            teks = f"playlist bertema \"{nama}\""
        if teks not in bagian:
            bagian.append(teks)
    return ", ".join(bagian) or "-"


def _hasil_kosong(tag, jumlah):
    return {"lagu": [], "tag": tag, "bahasa": tag.get("bahasa", ""), "jumlah_diminta": jumlah, "favorit_bergenre": []}


def buat_rekomendasi(favorit, tag, jumlah, lapor=None, klasifikasi_bahasa=None):
    if lapor is None:
        def lapor(persen, teks):
            return None

    favorit = list(favorit or [])
    tag = dict(tag or {})
    jumlah = max(1, int(jumlah))
    permintaan = tag.get("bahasa", "")

    lapor(15, "Mengambil lagu mirip dari Deezer...")
    sumber = _kumpulkan_sumber(favorit, tag)
    cache, kandidat, muncul, alasan = _gabung_kandidat(sumber, favorit)
    if not kandidat:
        return _hasil_kosong(tag, jumlah)

    maks_muncul = max(muncul.values()) or 1
    maks_pop = max(cache.ambil(k)["popularitas"] for k in kandidat) or 1
    daftar = []
    for kunci in kandidat:
        lagu = dict(cache.ambil(kunci))
        lagu["nilai_muncul"] = muncul[kunci] / maks_muncul
        lagu["nilai_pop"] = lagu["popularitas"] / maks_pop
        lagu["alasan"] = alasan[kunci]
        daftar.append(lagu)

    pra_urut = merge_sort(
        daftar,
        lambda l: (BOBOT_MUNCUL * l["nilai_muncul"] + BOBOT_POPULARITAS * l["nilai_pop"], l["popularitas"], l["kunci"]),
        menurun=True,
    )
    if permintaan:
        for lagu in pra_urut:
            lagu["bahasa"] = bh.bahasa_judul(lagu["judul"])
        pra_urut = [lagu for lagu in pra_urut if not lagu["bahasa"] or bh.cocok_bahasa(lagu["bahasa"], permintaan)]
        ukuran_kolam = max(40, jumlah * 4)
    else:
        ukuran_kolam = max(30, jumlah * 3)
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
    peta_info = {album_id: (info or {"genre": [], "label": ""}) for album_id, info in zip(album_ids, hasil_album)}
    for lagu in kolam:
        lagu["label"] = peta_info.get(lagu.get("album_id"), {}).get("label", "")

    if permintaan:
        lapor(55, "Memeriksa bahasa lagu...")
        kolam = _saring_bahasa(kolam, permintaan, klasifikasi_bahasa)
        if not kolam:
            return _hasil_kosong(tag, jumlah)

    lapor(70, "Menghitung skor kemiripan...")
    tag_pengguna = {g.lower() for g in tag.get("genre", [])}
    favorit_bergenre = []
    for lagu in favorit:
        salinan = dict(lagu)
        salinan["genre"] = list(peta_info.get(lagu.get("album_id"), {}).get("genre", []))
        favorit_bergenre.append(salinan)
        tag_pengguna.update(g.lower() for g in salinan["genre"])

    for lagu in kolam:
        lagu["genre"] = list(peta_info.get(lagu.get("album_id"), {}).get("genre", []))
        lagu["nilai_tag"] = jaccard({g.lower() for g in lagu["genre"]}, tag_pengguna)
        lagu["skor"] = round(
            BOBOT_MUNCUL * lagu["nilai_muncul"] + BOBOT_TAG * lagu["nilai_tag"] + BOBOT_POPULARITAS * lagu["nilai_pop"],
            4,
        )
        lagu["kemiripan"] = int(round(lagu["skor"] * 100))
        lagu["sumber"] = teks_sumber(lagu)

    def kunci_urut(l):
        return (l["skor"], l["popularitas"], l["kunci"])

    urut = merge_sort(kolam, kunci_urut, menurun=True)
    terpilih = _pilih_beragam(urut, jumlah, kunci_urut)
    return {
        "lagu": terpilih,
        "tag": tag,
        "bahasa": permintaan,
        "jumlah_diminta": jumlah,
        "favorit_bergenre": favorit_bergenre,
    }
