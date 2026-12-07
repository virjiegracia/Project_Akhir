import json
import os
import re

import requests

from core.cache import CacheAPI, buat_kunci

# API key dan model dibaca dari environment. Streamlit otomatis menyalin isi .streamlit/secrets.toml ke sana saat start.
ALAMAT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MODEL_BAWAAN = "gemini-flash-latest"
# dicoba berurutan bila model sebelumnya sibuk; model yang sudah dihapus Google (404) otomatis dilewati
MODEL_CADANGAN = ("gemini-3.5-flash-lite", "gemini-flash-lite-latest")
WAKTU_TUNGGU_UTAMA = 25  # lebih pendek supaya cepat pindah ke model cadangan saat model utama sibuk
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
# galat ini milik model tertentu (sibuk, kuota, model tidak ada), jadi model cadangan masih layak dicoba
STATUS_COBA_MODEL_LAIN = {404, 429, 500, 503, 504}

TEMA = ["semangat", "senang", "romantis", "tenang", "sedih", "rindu", "marah", "religi", "lainnya"]
# suasana pengguna -> tema lirik yang boleh direkomendasikan; suasana "lainnya" tidak disaring
COCOK = {
    "semangat": {"semangat", "senang"},
    "senang": {"senang", "semangat", "romantis"},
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
                # tema ditulis sebelum alasan, supaya label tema tidak menyesuaikan diri dengan alasan yang sudah ditulis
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


def _prompt(teks, favorit, jumlah):
    daftar_favorit = "\n".join(f"- {lagu['judul']} - {lagu['artis']}" for lagu in favorit[:MAKS_FAVORIT]) or "- (tidak ada)"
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
- Hanya pilih lagu yang tema liriknya sesuai dengan suasana pengguna. Jangan memilih lagu bertema sedih bila pengguna ingin semangat atau senang, begitu juga sebaliknya.
- Lagu favorit hanya acuan bahasa dan gaya musik. Jangan memilih lagu hanya karena artis atau temanya sama dengan lagu favorit.
- Bila pengguna menyebut bahasa, negara, era, atau genre, patuhi itu.
- Jangan memilih lagu favorit pengguna. Maksimal 2 lagu per artis.
- Urutkan dari yang paling cocok.
- "alasan": 1-2 kalimat Bahasa Indonesia tentang kenapa tema lirik atau judul lagu ini cocok dengan suasana pengguna. Jangan mengutip lirik.
- "latar_belakang": 1-2 kalimat Bahasa Indonesia tentang cerita di balik lagu (kenapa atau untuk siapa ditulis). Isi HANYA bila kamu yakin faktanya benar. Bila tidak yakin, isi string kosong "".
- Gaya bahasa santai dan lugas, tanpa emoji. Jangan mengarang fakta."""


def _rapikan(nilai):
    return " ".join(str(nilai or "").split())[:MAKS_PANJANG]


def _tema(nilai):
    nilai = str(nilai or "").strip().lower()
    return nilai if nilai in TEMA else "lainnya"


def baca_jawaban(data):
    """Mengubah respons mentah Gemini menjadi daftar {judul, artis, tema, suasana, alasan, latar_belakang}."""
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


def rekomendasi_lagu(teks, favorit, jumlah):
    """Meminta Gemini memilih lagu sesuai suasana. Kegagalan apa pun dilempar sebagai GeminiError."""
    kunci_api = os.environ.get("GEMINI_API_KEY", "").strip()
    if not kunci_api:
        raise GeminiError("GEMINI_API_KEY belum diisi.")
    model = os.environ.get("GEMINI_MODEL", "").strip() or MODEL_BAWAAN
    teks = " ".join(str(teks or "").split())[:BATAS_TEKS]
    prompt = _prompt(teks, list(favorit or []), jumlah)
    simpanan = _cache.ambil(model + prompt)
    if simpanan is not None:
        return simpanan
    # temperature sengaja tidak diatur: model Gemini terbaru disarankan memakai nilai bawaannya
    badan = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": SKEMA},
    }
    daftar_model = list(dict.fromkeys([model, *MODEL_CADANGAN]))
    galat = None
    for nama_model in daftar_model:
        tunggu = WAKTU_TUNGGU if nama_model == daftar_model[-1] else WAKTU_TUNGGU_UTAMA
        try:
            # key lewat header, bukan URL, supaya tidak ikut tercetak di pesan galat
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
        data = respon.json()
    except ValueError:
        raise GeminiError("Jawaban Gemini bukan JSON yang valid.") from None
    hasil = baca_jawaban(data)
    _cache.simpan(model + prompt, hasil)
    return hasil
