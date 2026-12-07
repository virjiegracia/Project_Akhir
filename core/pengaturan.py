import json
import os
import re
import tempfile
from pathlib import Path

from core.aturan_bawaan import ATURAN_BAWAAN, DAFTAR_GENRE

JALUR_KUSTOM = Path(__file__).resolve().parent.parent / "config" / "suasana_kustom.json"
TEMPO_VALID = ("lambat", "sedang", "cepat")
MAKS_PANJANG_KATA = 40
MAKS_KATA_PER_ATURAN = 80
MAKS_ATURAN_KUSTOM = 60
POLA_KATA_VALID = re.compile(r"^[a-z0-9&'.\- ]+$")


class PengaturanTidakValid(ValueError):
    pass


def bersihkan_kata(teks):
    kata = " ".join(str(teks or "").lower().split())
    if len(kata) < 2:
        raise PengaturanTidakValid("Kata minimal 2 karakter.")
    if len(kata) > MAKS_PANJANG_KATA:
        raise PengaturanTidakValid(f"Kata terlalu panjang (maksimal {MAKS_PANJANG_KATA} karakter).")
    if not POLA_KATA_VALID.match(kata):
        raise PengaturanTidakValid("Kata hanya boleh berisi huruf a-z, angka, spasi, dan tanda - & ' .")
    return kata


def _daftar_kata(nilai):
    if isinstance(nilai, str):
        nilai = [bagian for bagian in re.split(r"[,\n;]", nilai)]
    hasil = []
    for item in nilai or []:
        if not str(item).strip():
            continue
        kata = bersihkan_kata(item)
        if kata not in hasil:
            hasil.append(kata)
    return hasil


def _daftar_genre(nilai):
    hasil = []
    for item in nilai or []:
        if item not in DAFTAR_GENRE:
            raise PengaturanTidakValid(f"Genre \"{item}\" tidak dikenal Deezer.")
        if item not in hasil:
            hasil.append(item)
    return hasil


def _tempo(nilai):
    if nilai not in TEMPO_VALID:
        raise PengaturanTidakValid("Tempo harus lambat, sedang, atau cepat.")
    return nilai


def _kosong():
    return {"aturan": []}


def muat_kustom():
    """Membaca pengaturan pengguna. Tidak pernah melempar galat: file rusak diabaikan dengan peringatan."""
    if not JALUR_KUSTOM.exists():
        return _kosong(), []
    try:
        data = json.loads(JALUR_KUSTOM.read_text(encoding="utf-8"))
    except (OSError, ValueError) as galat:
        return _kosong(), [f"File pengaturan tidak bisa dibaca dan diabaikan ({galat.__class__.__name__}). Periksa penulisan JSON-nya."]
    if not isinstance(data, dict) or not isinstance(data.get("aturan"), list):
        return _kosong(), ["Isi file pengaturan tidak sesuai format (harus ada daftar \"aturan\"), jadi diabaikan."]
    bersih = [entri for entri in data["aturan"] if isinstance(entri, dict) and str(entri.get("kunci", "")).strip()]
    peringatan = []
    if len(bersih) != len(data["aturan"]):
        peringatan.append("Sebagian entri pengaturan tidak valid dan dilewati.")
    return {"aturan": bersih[:MAKS_ATURAN_KUSTOM]}, peringatan


def simpan_kustom(data):
    JALUR_KUSTOM.parent.mkdir(parents=True, exist_ok=True)
    isi = json.dumps(data, indent=2, ensure_ascii=False)
    deskriptor, sementara = tempfile.mkstemp(dir=str(JALUR_KUSTOM.parent), suffix=".tmp")
    try:
        with os.fdopen(deskriptor, "w", encoding="utf-8") as berkas:
            berkas.write(isi)
        os.replace(sementara, JALUR_KUSTOM)
    except OSError:
        try:
            os.unlink(sementara)
        except OSError:
            pass
        raise PengaturanTidakValid("Pengaturan tidak bisa disimpan (folder config tidak dapat ditulis).")


def _salin(aturan):
    return {
        "kata": list(aturan["kata"]), "genre": list(aturan["genre"]), "mood": list(aturan["mood"]),
        "tempo": aturan["tempo"], "kunci": aturan["kunci"], "kueri": list(aturan["kueri"]),
    }


def _ubah(aturan, entri):
    for kata in _daftar_kata(entri.get("kata_hapus")):
        if kata in aturan["kata"]:
            aturan["kata"].remove(kata)
    for kata in _daftar_kata(entri.get("kata_tambahan")):
        if kata not in aturan["kata"]:
            aturan["kata"].append(kata)
    if entri.get("genre") is not None:
        aturan["genre"] = _daftar_genre(entri["genre"])
    if entri.get("mood") is not None:
        aturan["mood"] = _daftar_kata(entri["mood"])
    if entri.get("tempo") is not None:
        aturan["tempo"] = _tempo(entri["tempo"])
    if entri.get("kueri") is not None:
        aturan["kueri"] = _daftar_kata(entri["kueri"])


def _buat(kunci, entri):
    kata = _daftar_kata(entri.get("kata"))
    if not kata:
        raise PengaturanTidakValid("Suasana baru butuh minimal satu kata pemicu.")
    genre = _daftar_genre(entri.get("genre"))
    mood = _daftar_kata(entri.get("mood")) or [re.sub(r"^lagu\s+", "", kunci)]
    return {
        "kata": kata[:MAKS_KATA_PER_ATURAN], "genre": genre, "mood": mood,
        "tempo": _tempo(entri.get("tempo") or "sedang"), "kunci": kunci,
        "kueri": _daftar_kata(entri.get("kueri")),
    }


def gabungkan(data):
    """Menggabungkan aturan bawaan dengan pengaturan pengguna. Mengembalikan (aturan, peringatan)."""
    aturan = [_salin(a) for a in ATURAN_BAWAAN]
    peta = {a["kunci"]: a for a in aturan}
    baru, peringatan = [], []
    for entri in data.get("aturan", []):
        kunci = " ".join(str(entri.get("kunci", "")).lower().split())
        if not kunci:
            continue
        try:
            if kunci in peta:
                _ubah(peta[kunci], entri)
            else:
                dibuat = _buat(kunci, entri)
                peta[kunci] = dibuat
                baru.append(dibuat)
        except PengaturanTidakValid as galat:
            peringatan.append(f"Pengaturan \"{kunci}\" dilewati: {galat}")
    return baru + aturan, peringatan


def semua_kunci():
    aturan, _ = gabungkan(muat_kustom()[0])
    return [a["kunci"] for a in aturan]


def kunci_bawaan():
    return [a["kunci"] for a in ATURAN_BAWAAN]


def aturan_efektif(kunci):
    aturan, _ = gabungkan(muat_kustom()[0])
    return next((a for a in aturan if a["kunci"] == kunci), None)


def pemilik_kata(kata):
    """Daftar suasana yang sudah memakai kata ini (untuk peringatan bentrok)."""
    try:
        kata = bersihkan_kata(kata)
    except PengaturanTidakValid:
        return []
    aturan, _ = gabungkan(muat_kustom()[0])
    return [a["kunci"] for a in aturan if kata in a["kata"]]


def _entri(data, kunci):
    for entri in data["aturan"]:
        if " ".join(str(entri.get("kunci", "")).lower().split()) == kunci:
            return entri
    if len(data["aturan"]) >= MAKS_ATURAN_KUSTOM:
        raise PengaturanTidakValid(f"Pengaturan kustom sudah mencapai batas {MAKS_ATURAN_KUSTOM} entri.")
    baru = {"kunci": kunci}
    data["aturan"].append(baru)
    return baru


def tambah_kata_pemicu(kunci, kata):
    kata = bersihkan_kata(kata)
    efektif = aturan_efektif(kunci)
    if efektif is None:
        raise PengaturanTidakValid("Suasana tidak ditemukan.")
    if kata in efektif["kata"]:
        raise PengaturanTidakValid(f"Kata \"{kata}\" sudah ada di suasana ini.")
    if len(efektif["kata"]) >= MAKS_KATA_PER_ATURAN:
        raise PengaturanTidakValid(f"Satu suasana maksimal {MAKS_KATA_PER_ATURAN} kata pemicu.")
    data, _ = muat_kustom()
    entri = _entri(data, kunci)
    if kunci in kunci_bawaan():
        entri["kata_hapus"] = [k for k in entri.get("kata_hapus", []) if k != kata]
        if not entri["kata_hapus"]:
            entri.pop("kata_hapus")
        tambahan = entri.setdefault("kata_tambahan", [])
        if kata not in tambahan:
            tambahan.append(kata)
    else:
        entri.setdefault("kata", []).append(kata)
    simpan_kustom(data)


def hapus_kata_pemicu(kunci, kata):
    kata = bersihkan_kata(kata)
    data, _ = muat_kustom()
    entri = _entri(data, kunci)
    if kunci in kunci_bawaan():
        if kata in entri.get("kata_tambahan", []):
            entri["kata_tambahan"].remove(kata)
            if not entri["kata_tambahan"]:
                entri.pop("kata_tambahan")
        else:
            hapus = entri.setdefault("kata_hapus", [])
            if kata not in hapus:
                hapus.append(kata)
    else:
        entri["kata"] = [k for k in entri.get("kata", []) if k != kata]
    _rapikan(data)
    simpan_kustom(data)


def buat_suasana_baru(kunci, kata, genre, mood, tempo, kueri):
    kunci = " ".join(str(kunci or "").lower().split())
    if len(kunci) < 3:
        raise PengaturanTidakValid("Nama suasana minimal 3 karakter, misalnya \"lagu begadang\".")
    if len(kunci) > MAKS_PANJANG_KATA:
        raise PengaturanTidakValid("Nama suasana terlalu panjang.")
    if not POLA_KATA_VALID.match(kunci):
        raise PengaturanTidakValid("Nama suasana hanya boleh berisi huruf a-z, angka, dan spasi.")
    if aturan_efektif(kunci) is not None:
        raise PengaturanTidakValid("Nama suasana itu sudah ada. Pilih nama lain atau tambahkan kata ke suasana yang ada.")
    entri = {"kunci": kunci, "kata": kata, "genre": genre, "mood": mood, "tempo": tempo, "kueri": kueri}
    _buat(kunci, entri)  # validasi saja; galat dilempar ke pemanggil
    data, _ = muat_kustom()
    if len(data["aturan"]) >= MAKS_ATURAN_KUSTOM:
        raise PengaturanTidakValid(f"Pengaturan kustom sudah mencapai batas {MAKS_ATURAN_KUSTOM} entri.")
    bersih = _buat(kunci, entri)
    data["aturan"].append({k: bersih[k] for k in ("kunci", "kata", "genre", "mood", "tempo", "kueri")})
    simpan_kustom(data)


def ubah_suasana(kunci, genre=None, mood=None, tempo=None, kueri=None):
    entri_baru = {}
    if genre is not None:
        entri_baru["genre"] = _daftar_genre(genre)
    if mood is not None:
        entri_baru["mood"] = _daftar_kata(mood)
    if tempo is not None:
        entri_baru["tempo"] = _tempo(tempo)
    if kueri is not None:
        entri_baru["kueri"] = _daftar_kata(kueri)
    if aturan_efektif(kunci) is None:
        raise PengaturanTidakValid("Suasana tidak ditemukan.")
    data, _ = muat_kustom()
    entri = _entri(data, kunci)
    entri.update(entri_baru)
    simpan_kustom(data)


def hapus_pengaturan(kunci):
    """Mengembalikan suasana bawaan ke aslinya, atau menghapus suasana buatan sendiri."""
    data, _ = muat_kustom()
    data["aturan"] = [e for e in data["aturan"] if " ".join(str(e.get("kunci", "")).lower().split()) != kunci]
    simpan_kustom(data)


def _rapikan(data):
    bersih = []
    for entri in data["aturan"]:
        if len(entri) > 1 or entri.get("kunci") not in kunci_bawaan():
            bersih.append(entri)
    data["aturan"] = bersih


def ringkasan_kustom():
    """Daftar perubahan pengguna untuk ditampilkan: (kunci, bawaan?, tambahan, dihapus)."""
    data, _ = muat_kustom()
    hasil = []
    for entri in data["aturan"]:
        kunci = " ".join(str(entri.get("kunci", "")).lower().split())
        bawaan = kunci in kunci_bawaan()
        hasil.append({
            "kunci": kunci, "bawaan": bawaan,
            "tambahan": list(entri.get("kata_tambahan", [])) if bawaan else list(entri.get("kata", [])),
            "dihapus": list(entri.get("kata_hapus", [])),
        })
    return hasil
