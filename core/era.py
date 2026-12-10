import re
from datetime import date

ERA_BARU = "baru"
ERA_LAMA = "lama"

USIA_BARU = 3
USIA_LAMA = 15
USIA_SEGAR_MAKS = 12

POLA_LAMA = re.compile(
    r"(?<![a-z])(lama|jadul|nostalgia|nostalgi|nostalgic|klasik|classic|oldies|old school|throwback|tempo dulu|zaman dulu|jaman dulu|kenangan|masa kecil|masa sekolah|zaman sekolah|reuni)(?![a-z])"
)
POLA_BARU = re.compile(
    r"(?<![a-z])(baru|terbaru|kekinian|masa kini|terkini|viral|trending|hits terbaru|new release|fresh)(?![a-z])"
)
POLA_DEKADE = re.compile(r"(?<![0-9])(?:tahun\s*)?((?:19)?[5-9]0|20[0-2]0|00|10|20)\s*-?\s*(?:an|s)(?![a-z])")

KUNCI_ERA_BARU_OTOMATIS = {
    "lagu ceria", "lagu semangat", "workout", "party", "road trip", "lagu pagi", "edm", "kpop",
    "lagu hits", "lagu gaming", "lagu percaya diri", "lagu bersih-bersih", "jpop",
}
KUNCI_ERA_LAMA_OTOMATIS = {"lagu nostalgia"}


def tahun_sekarang():
    return date.today().year


def _dekade_ke_rentang(teks):
    angka = int(teks)
    if angka < 100:
        awal = 2000 + angka if angka <= 20 else 1900 + angka
    else:
        awal = angka
    return awal, awal + 9


def baca_era(teks):
    kecil = " ".join(str(teks or "").lower().split())
    hasil = {"era": "", "otomatis": False, "tahun_min": 0, "tahun_maks": 0}
    dekade = POLA_DEKADE.search(kecil)
    if dekade:
        hasil["tahun_min"], hasil["tahun_maks"] = _dekade_ke_rentang(dekade.group(1))
        hasil["era"] = ERA_LAMA if hasil["tahun_maks"] < tahun_sekarang() - USIA_BARU else ERA_BARU
        return hasil
    lama = bool(POLA_LAMA.search(kecil))
    baru = bool(POLA_BARU.search(kecil))
    if lama and not baru:
        hasil["era"] = ERA_LAMA
    elif baru and not lama:
        hasil["era"] = ERA_BARU
    return hasil


def terapkan_era_otomatis(tag, kata_kunci_penuh=None):
    if tag.get("era"):
        return tag
    kunci = kata_kunci_penuh if kata_kunci_penuh is not None else tag.get("kata_kunci", [])
    if any(k in KUNCI_ERA_LAMA_OTOMATIS for k in kunci):
        tag["era"] = ERA_LAMA
        tag["era_otomatis"] = True
    elif any(k in KUNCI_ERA_BARU_OTOMATIS for k in kunci):
        tag["era"] = ERA_BARU
        tag["era_otomatis"] = True
    return tag


def nilai_era(tahun, tag, sekarang=None):
    era = tag.get("era", "")
    if not era:
        return 0.0
    try:
        tahun = int(tahun or 0)
    except (TypeError, ValueError):
        tahun = 0
    if tahun <= 0:
        return 0.3
    sekarang = sekarang or tahun_sekarang()
    tmin, tmaks = tag.get("tahun_min", 0), tag.get("tahun_maks", 0)
    if tmin and tmaks:
        if tmin <= tahun <= tmaks:
            return 1.0
        jarak = tmin - tahun if tahun < tmin else tahun - tmaks
        return max(0.0, 1.0 - jarak / 10)
    usia = sekarang - tahun
    if era == ERA_BARU:
        if usia <= USIA_BARU:
            return 1.0
        return max(0.0, 1.0 - (usia - USIA_BARU) / (USIA_SEGAR_MAKS - USIA_BARU))
    if usia >= USIA_LAMA:
        return 1.0
    return max(0.0, (usia - USIA_BARU) / (USIA_LAMA - USIA_BARU))


def saring_era(kolam, tag, jumlah, ambang=0.5):
    if not tag.get("era"):
        return kolam
    cocok = [lagu for lagu in kolam if lagu.get("nilai_era", 0.0) >= ambang]
    return cocok if len(cocok) >= jumlah else kolam


def kata_kunci_era(tag, mood=""):
    era = tag.get("era", "")
    tmin = tag.get("tahun_min", 0)
    if tmin:
        return f"lagu {tmin}an {mood}".strip()
    if era == ERA_BARU:
        return f"lagu {mood} terbaru {tahun_sekarang()}".strip()
    if era == ERA_LAMA:
        return f"lagu {mood} nostalgia lama".strip()
    return ""


def teks_era(tag):
    tmin, tmaks = tag.get("tahun_min", 0), tag.get("tahun_maks", 0)
    if tmin and tmaks:
        return f"era {tmin}-{tmaks}"
    if tag.get("era") == ERA_BARU:
        return "lagu terbaru"
    if tag.get("era") == ERA_LAMA:
        return "lagu lama"
    return ""


def query_era(kata):
    kecil = str(kata or "").lower()
    return "terbaru" in kecil or "nostalgia" in kecil or "hits" in kecil or bool(re.search(r"(?<![0-9])(19|20)[0-9]0?an|20[0-9]{2}", kecil))


def petunjuk_gemini(tag):
    """Kalimat era untuk prompt Gemini; kosong bila pengguna tidak menyiratkan era."""
    tmin, tmaks = tag.get("tahun_min", 0), tag.get("tahun_maks", 0)
    if tmin and tmaks:
        return f"dirilis antara tahun {tmin} dan {tmaks}"
    if tag.get("era") == ERA_BARU:
        return f"lagu baru, dirilis {tahun_sekarang() - USIA_BARU} sampai {tahun_sekarang()}"
    if tag.get("era") == ERA_LAMA:
        return f"lagu lama, dirilis {USIA_LAMA} tahun lalu atau lebih (sebelum {tahun_sekarang() - USIA_LAMA + 1})"
    return ""
