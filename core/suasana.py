import re

from core import era as er
from core import pengaturan
from core.aturan_bawaan import DAFTAR_GENRE
from core.bahasa import minta_bahasa

KATA_ABAIKAN = {
    "ingin", "mau", "pengen", "pingin", "lagu", "lagu2", "yang", "untuk", "buat", "saat", "ketika",
    "aku", "saya", "gue", "gw", "lagi", "sedang", "dan", "atau", "di", "ke", "dari", "dengan",
    "yg", "nih", "dong", "deh", "sih", "musik", "cari", "carikan", "tolong", "hari", "ini", "itu",
    "sama", "banget", "bgt", "temen", "teman", "aja", "saja", "agak", "bikin", "biar", "supaya",
    "pas", "waktu", "kayak", "seperti", "punya", "enak", "cocok", "bisa", "lebih",
}
KATA_NEGASI = {"jangan", "bukan", "tidak", "nggak", "ngga", "gak", "ga", "tanpa", "no", "not", "dont"}
JENDELA_NEGASI = 2
MAKS_KUERI_TAMBAHAN = 2

_aturan = []
PERINGATAN_KONFIG = []


def muat_ulang():
    global _aturan
    kustom, peringatan_muat = pengaturan.muat_kustom()
    aturan, peringatan_gabung = pengaturan.gabungkan(kustom)
    _aturan = aturan
    PERINGATAN_KONFIG[:] = list(peringatan_muat) + list(peringatan_gabung)


muat_ulang()


def tag_kosong():
    return {"genre": [], "mood": [], "tempo": "", "kata_kunci": [], "dari_ai": False, "bahasa": ""}


def _kata_ada(kata, kecil):
    return re.search(r"(?<![a-z0-9])" + re.escape(kata) + r"(?![a-z0-9])", kecil)


def _dinegasikan(kata, kecil):
    ada = False
    for cocok in re.finditer(r"(?<![a-z0-9])" + re.escape(kata) + r"(?![a-z0-9])", kecil):
        ada = True
        sebelum = re.findall(r"[a-z0-9]+", kecil[: cocok.start()])[-JENDELA_NEGASI:]
        if not any(k in KATA_NEGASI for k in sebelum):
            return False
    return ada


def _cocokkan(kecil):
    cocok, ditolak = [], []
    for aturan in _aturan:
        kata_cocok = [k for k in aturan["kata"] if _kata_ada(k, kecil)]
        if not kata_cocok:
            continue
        positif = [k for k in kata_cocok if not _dinegasikan(k, kecil)]
        if positif:
            cocok.append((positif[0], aturan))
        else:
            ditolak.append(aturan["kunci"])
    return cocok, ditolak


def _sisa_kata(kecil):
    return [k for k in re.findall(r"[a-z0-9]+", kecil) if k not in KATA_ABAIKAN and k not in KATA_NEGASI and len(k) > 2]


def _bangun_tag(teks, kecil):
    cocok, ditolak = _cocokkan(kecil)
    genre, mood, kata_kunci, kueri = [], [], [], []
    tempo = ""
    for _, aturan in cocok:
        for g in aturan["genre"]:
            if g not in genre:
                genre.append(g)
        for m in aturan["mood"]:
            if m not in mood:
                mood.append(m)
        if not tempo:
            tempo = aturan["tempo"]
        if aturan["kunci"] not in kata_kunci:
            kata_kunci.append(aturan["kunci"])
        for q in aturan.get("kueri", [])[:1]:
            if q not in kueri:
                kueri.append(q)
    kunci_penuh = list(kata_kunci)
    sisa = _sisa_kata(kecil)
    if sisa:
        frasa = " ".join(sisa[:3])
        if frasa not in kata_kunci:
            kata_kunci.append(frasa)
    tag = {
        "genre": genre[:3],
        "mood": mood[:4],
        "tempo": tempo,
        "kata_kunci": kata_kunci[:2],
        "dari_ai": False,
        "bahasa": minta_bahasa(teks),
    }
    if kueri:
        tag["kueri_tambahan"] = kueri[:MAKS_KUERI_TAMBAHAN]
    eksplisit = er.baca_era(teks)
    if eksplisit["era"]:
        tag.update(eksplisit)
    else:
        er.terapkan_era_otomatis(tag, kunci_penuh)
    return tag, cocok, ditolak, sisa


def tag_dari_teks(teks):
    teks = " ".join(str(teks or "").split())[:500]
    if not teks:
        return tag_kosong()
    return _bangun_tag(teks, " " + teks.lower() + " ")[0]


def diagnosa(teks):
    teks = " ".join(str(teks or "").split())[:500]
    if not teks:
        return {"tag": tag_kosong(), "cocok": [], "ditolak": [], "tidak_dikenali": []}
    kecil = " " + teks.lower() + " "
    tag, cocok, ditolak, sisa = _bangun_tag(teks, kecil)
    dikenal = set()
    for _, aturan in cocok:
        for k in aturan["kata"]:
            dikenal.update(k.split())
    tidak_dikenali = []
    for k in sisa:
        if k not in dikenal and k not in tidak_dikenali:
            tidak_dikenali.append(k)
    return {
        "tag": tag,
        "cocok": [
            {"kata": kata, "kunci": a["kunci"], "genre": a["genre"], "tempo": a["tempo"]}
            for kata, a in cocok
        ],
        "ditolak": ditolak,
        "tidak_dikenali": tidak_dikenali,
    }
