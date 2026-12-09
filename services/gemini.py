import json
import os
import re

import requests

from core.cache import CacheAPI, buat_kunci

ALAMAT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MODEL_BAWAAN = "gemini-flash-latest"
MODEL_CADANGAN = ("gemini-3.5-flash-lite", "gemini-flash-lite-latest")
WAKTU_TUNGGU_UTAMA = 25
WAKTU_TUNGGU = 60
UMUR_CACHE = 1800
BATAS_TEKS = 500
MAKS_FAVORIT = 10
MAKS_PANJANG = 400

PESAN_STATUS = {
    400: "Permintaan ke Gemini ditolak, periksa GEMINI_API_KEY dan GEMINI_MODEL.",
    401: "GEMINI_API_KEY tidak valid.",
    403: "GEMINI_API_KEY ditolak atau tidak punya akses ke model ini.",
    404: "Model Gemini tidak tersedia, ganti GEMINI_MODEL.",
    429: "Kuota Gemini habis, coba lagi beberapa menit lagi.",
}
STATUS_COBA_MODEL_LAIN = {404, 429, 500, 503, 504}

TEMA = ["semangat", "senang", "romantis", "tenang", "sedih", "rindu", "marah", "religi", "lainnya"]
COCOK = {
    "semangat": {"semangat", "senang"},
    "senang": {"senang", "semangat"},
    "romantis": {"romantis", "senang", "rindu", "tenang"},
    "tenang": {"tenang", "romantis", "religi"},
    "sedih": {"sedih", "rindu"},
    "rindu": {"rindu", "sedih", "romantis"},
    "marah": {"marah", "semangat"},
    "religi": {"religi", "tenang"},
}

_TEKS = {"type": "STRING"}
_PILIHAN_TEMA = {"type": "STRING", "enum": TEMA}
SKEMA = {
    "type": "OBJECT",
    "properties": {
        "suasana_pengguna": _PILIHAN_TEMA,
        "lagu": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"judul": _TEKS, "artis": _TEKS, "tema": _PILIHAN_TEMA, "alasan": _TEKS, "latar_belakang": _TEKS},
                "required": ["judul", "artis", "tema", "alasan", "latar_belakang"],
                "propertyOrdering": ["judul", "artis", "tema", "alasan", "latar_belakang"],
            },
        },
    },
    "required": ["suasana_pengguna", "lagu"],
    "propertyOrdering": ["suasana_pengguna", "lagu"],
}


class GeminiError(Exception):
    pass


_cache = CacheAPI(UMUR_CACHE)


def tema_sesuai(suasana, tema):
    return suasana not in COCOK or tema in COCOK[suasana]


def _prompt(teks, favorit, jumlah, era="", hindari=()):
    daftar_favorit = "\n".join(f"- {lagu['judul']} - {lagu['artis']}" for lagu in favorit[:MAKS_FAVORIT]) or "- (tidak ada)"
    baris_hindari = ("\n- Jangan pilih lagu berikut karena sudah dicoba: " + "; ".join(list(hindari)[:40])) if hindari else ""
    baris_era = f"\n- Era: pengguna menginginkan {era}. Patuhi itu dan jangan memilih lagu di luar rentang tahun tersebut." if era else ""
    return f"""Kamu kurator musik. Pilih {jumlah} lagu yang cocok dengan suasana hati pengguna.

Suasana pengguna: "{teks}"

Lagu favorit pengguna (hanya acuan bahasa dan gaya musik):
{daftar_favorit}

Daftar tema: {", ".join(TEMA)}.

Langkah:
1. Isi "suasana_pengguna" dengan satu tema dari daftar yang paling menggambarkan suasana yang DIINGINKAN pengguna. Perhatikan kalimat penolakan dan campuran: "capek tapi harus semangat" berarti semangat, "jangan lagu sedih, aku mau happy" berarti senang.
2. Pilih lagu yang tema liriknya sesuai dengan suasana itu.

Aturan:
- Hanya lagu yang benar-benar ada dan dirilis resmi. Tulis judul dan nama artis persis seperti di layanan streaming.
- "tema": nada emosi lirik lagu yang sebenarnya, satu dari daftar tema. Jujur: lagu tentang patah hati, perpisahan, atau kesedihan bertema "sedih" walaupun tempo musiknya cepat.
- Tema "senang" berarti liriknya gembira, bersyukur, merayakan, atau optimis DAN musiknya ceria. Lagu dengan musik ringan atau tempo sedang tetapi liriknya tentang melepas seseorang, penyesalan, minta maaf, hubungan yang berakhir, atau rindu BUKAN bertema senang.
- Bila kamu tidak yakin dengan isi lirik sebuah lagu, jangan pilih lagu itu.
- Hanya pilih lagu yang tema liriknya sesuai dengan suasana pengguna. Jangan memilih lagu bertema sedih bila pengguna ingin semangat atau senang, begitu juga sebaliknya.
- Lagu favorit hanya acuan bahasa dan gaya musik. Jangan memilih lagu hanya karena artis atau temanya sama dengan lagu favorit.
- Bila pengguna menyebut bahasa, negara, era, atau genre, patuhi itu.{baris_era}{baris_hindari}
- Jangan memilih lagu favorit pengguna. Maksimal 2 lagu per artis.
- Urutkan dari yang paling cocok.
- "alasan": 1-2 kalimat Bahasa Indonesia tentang kenapa tema lirik lagu ini cocok dengan suasana pengguna. Jangan mengutip lirik. Jangan menyebut aransemen, tempo, atau energi musik kecuali kamu yakin.
- "latar_belakang": 1-2 kalimat Bahasa Indonesia tentang cerita di balik lagu (kenapa atau untuk siapa ditulis). Isi HANYA bila kamu yakin faktanya benar. Bila tidak yakin, isi string kosong "".
- Gaya bahasa santai dan lugas, tanpa emoji. Jangan mengarang fakta."""


def _rapikan(nilai):
    return " ".join(str(nilai or "").split())[:MAKS_PANJANG]


def _tema(nilai):
    nilai = str(nilai or "").strip().lower()
    return nilai if nilai in TEMA else "lainnya"


def baca_jawaban(data):
    try:
        bagian = data["candidates"][0]["content"]["parts"]
        teks = "".join(p.get("text", "") for p in bagian if not p.get("thought"))
    except (KeyError, IndexError, TypeError, AttributeError):
        raise GeminiError("Jawaban Gemini kosong atau diblokir.") from None
    teks = re.sub(r"^```(?:json)?|```$", "", teks.strip()).strip()
    try:
        isi = json.loads(teks)
    except ValueError:
        raise GeminiError("Jawaban Gemini bukan JSON yang valid.") from None
    suasana = _tema(isi.get("suasana_pengguna")) if isinstance(isi, dict) else "lainnya"
    daftar = isi.get("lagu") if isinstance(isi, dict) else isi
    hasil, lihat = [], set()
    for item in daftar if isinstance(daftar, list) else []:
        if not isinstance(item, dict):
            continue
        judul, artis = _rapikan(item.get("judul")), _rapikan(item.get("artis"))
        kunci = buat_kunci(artis, judul)
        if not judul or not artis or kunci in lihat:
            continue
        lihat.add(kunci)
        hasil.append({
            "judul": judul,
            "artis": artis,
            "tema": _tema(item.get("tema")),
            "suasana": suasana,
            "alasan": _rapikan(item.get("alasan")),
            "latar_belakang": _rapikan(item.get("latar_belakang")),
        })
    if not hasil:
        raise GeminiError("Gemini tidak mengembalikan lagu.")
    return hasil


def _kirim(badan, model):
    kunci_api = os.environ.get("GEMINI_API_KEY", "").strip()
    if not kunci_api:
        raise GeminiError("GEMINI_API_KEY belum diisi.")
    daftar_model = list(dict.fromkeys([model, *MODEL_CADANGAN]))
    galat = None
    for nama_model in daftar_model:
        tunggu = WAKTU_TUNGGU if nama_model == daftar_model[-1] else WAKTU_TUNGGU_UTAMA
        try:
            respon = requests.post(ALAMAT.format(model=nama_model), json=badan, headers={"x-goog-api-key": kunci_api}, timeout=tunggu)
        except requests.RequestException:
            galat = GeminiError("Gemini tidak dapat dihubungi atau terlalu lama menjawab.")
            continue
        if respon.status_code == 200:
            break
        pesan = PESAN_STATUS.get(respon.status_code, "Server Gemini sedang sibuk, coba lagi nanti.")
        galat = GeminiError(f"{pesan} (kode {respon.status_code})")
        if respon.status_code not in STATUS_COBA_MODEL_LAIN:
            raise galat
    else:
        raise galat
    try:
        return respon.json()
    except ValueError:
        raise GeminiError("Jawaban Gemini bukan JSON yang valid.") from None


def _model():
    return os.environ.get("GEMINI_MODEL", "").strip() or MODEL_BAWAAN


def rekomendasi_lagu(teks, favorit, jumlah, era="", hindari=()):
    model = _model()
    teks = " ".join(str(teks or "").split())[:BATAS_TEKS]
    prompt = _prompt(teks, list(favorit or []), jumlah, era, hindari)
    simpanan = _cache.ambil(model + prompt)
    if simpanan is not None:
        return simpanan
    badan = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": SKEMA},
    }
    hasil = baca_jawaban(_kirim(badan, model))
    _cache.simpan(model + prompt, hasil)
    return hasil


SKEMA_PERIKSA = {
    "type": "OBJECT",
    "properties": {
        "hasil": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "nomor": {"type": "INTEGER"},
                    "tema": _PILIHAN_TEMA,
                    "musik_ceria": {"type": "BOOLEAN"},
                    "yakin": {"type": "BOOLEAN"},
                },
                "required": ["nomor", "tema", "musik_ceria", "yakin"],
                "propertyOrdering": ["nomor", "tema", "musik_ceria", "yakin"],
            },
        }
    },
    "required": ["hasil"],
}


def _prompt_periksa(daftar):
    baris = "\n".join(f"{i}. {judul} - {artis}" for i, (judul, artis) in enumerate(daftar))
    return f"""Kamu penilai lirik lagu. Nilai setiap lagu di bawah ini secara independen.

Daftar lagu:
{baris}

Untuk setiap lagu isi:
- "tema": emosi dominan LIRIK lagu, satu dari: {", ".join(TEMA)}. Lagu tentang melepas seseorang, perpisahan, penyesalan, minta maaf, atau hubungan yang berakhir bertema "sedih" atau "rindu", walaupun musiknya ringan.
- "musik_ceria": true hanya bila musiknya memang upbeat atau ceria.
- "yakin": true hanya bila kamu benar-benar mengenal lagu ini dan isi liriknya. Bila ragu, isi false.
Jangan menebak. Jawab sesuai nomor lagu."""


def periksa_lagu(daftar):
    if not daftar:
        return {}
    model = _model()
    prompt = _prompt_periksa(daftar)
    simpanan = _cache.ambil(model + prompt)
    if simpanan is not None:
        return simpanan
    badan = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": SKEMA_PERIKSA},
    }
    data = _kirim(badan, model)
    try:
        bagian = data["candidates"][0]["content"]["parts"]
        teks = "".join(p.get("text", "") for p in bagian if not p.get("thought"))
        isi = json.loads(re.sub(r"^```(?:json)?|```$", "", teks.strip()).strip())
        daftar_hasil = isi["hasil"]
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise GeminiError("Jawaban pemeriksaan Gemini tidak valid.") from None
    hasil = {}
    for item in daftar_hasil if isinstance(daftar_hasil, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            nomor = int(item.get("nomor"))
        except (TypeError, ValueError):
            continue
        if 0 <= nomor < len(daftar):
            hasil[nomor] = {"tema": _tema(item.get("tema")), "musik_ceria": bool(item.get("musik_ceria")), "yakin": bool(item.get("yakin"))}
    _cache.simpan(model + prompt, hasil)
    return hasil
