import re

from core.bahasa import minta_bahasa

DAFTAR_GENRE = [
    "Pop", "Rap/Hip Hop", "Rock", "Dance", "R&B", "Alternative", "Electro", "Folk",
    "Reggae", "Jazz", "Classical", "Films/Games", "Metal", "Soul & Funk", "Blues",
    "Country", "Latin Music", "Asian Music", "Indian Music", "African Music",
    "Brazilian Music", "Arabic Music", "Kids",
]

ATURAN_MOOD = [
    (["santai", "rileks", "relax", "chill", "selow", "slow"], ["Pop", "Jazz", "Folk"], ["santai", "tenang"], "lambat", "lagu santai"),
    (["tenang", "damai", "kalem"], ["Jazz", "Classical", "Folk"], ["tenang", "damai"], "lambat", "lagu tenang"),
    (["belajar", "fokus", "konsentrasi", "ngerjain tugas", "study"], ["Jazz", "Classical", "Electro"], ["fokus", "tenang"], "lambat", "lagu belajar"),
    (["kerja", "kantor", "ngoding", "coding"], ["Pop", "Electro", "Jazz"], ["fokus", "stabil"], "sedang", "lagu kerja"),
    (["tidur", "ngantuk", "istirahat"], ["Classical", "Jazz"], ["tenang", "lembut"], "lambat", "lagu tidur"),
    (["sedih", "galau", "patah hati", "kecewa", "menangis", "nangis", "sad"], ["Pop", "R&B"], ["sedih", "melankolis"], "lambat", "lagu galau"),
    (["rindu", "kangen"], ["Pop", "R&B"], ["rindu", "sendu"], "lambat", "lagu rindu"),
    (["senang", "bahagia", "ceria", "gembira", "happy"], ["Pop", "Dance"], ["ceria", "bahagia"], "sedang", "lagu ceria"),
    (["semangat", "motivasi", "bangkit"], ["Pop", "Rock", "Dance"], ["semangat", "energik"], "cepat", "lagu semangat"),
    (["olahraga", "gym", "lari", "jogging", "workout", "fitness"], ["Dance", "Rap/Hip Hop", "Electro", "Rock"], ["energik", "kuat"], "cepat", "workout"),
    (["pesta", "party", "joget", "dansa", "clubbing"], ["Dance", "Electro", "Pop"], ["meriah", "energik"], "cepat", "party"),
    (["romantis", "cinta", "jatuh cinta", "pacar", "kencan", "love"], ["R&B", "Pop", "Soul & Funk"], ["romantis", "hangat"], "sedang", "lagu cinta"),
    (["hujan", "mendung", "senja"], ["Pop", "Folk", "Jazz"], ["sendu", "tenang"], "lambat", "lagu senja"),
    (["perjalanan", "road trip", "nyetir", "menyetir", "mudik", "liburan"], ["Pop", "Rock"], ["riang", "bebas"], "sedang", "road trip"),
    (["pagi", "sarapan"], ["Pop", "Folk"], ["segar", "ringan"], "sedang", "lagu pagi"),
    (["marah", "kesal", "emosi"], ["Rock", "Metal"], ["intens", "keras"], "cepat", "lagu rock"),
    (["rock"], ["Rock"], ["bertenaga"], "cepat", "rock"),
    (["metal"], ["Metal"], ["keras"], "cepat", "metal"),
    (["jazz"], ["Jazz"], ["hangat"], "lambat", "jazz"),
    (["indie"], ["Alternative"], ["indie"], "sedang", "indie indonesia"),
    (["akustik", "acoustic"], ["Folk", "Pop"], ["akustik", "hangat"], "lambat", "akustik"),
    (["dangdut", "koplo"], ["Asian Music", "Pop"], ["meriah"], "sedang", "dangdut"),
    (["kpop", "k-pop", "korea"], ["Asian Music", "Pop"], ["ceria"], "sedang", "kpop"),
    (["rap", "hip hop", "hiphop"], ["Rap/Hip Hop"], ["percaya diri"], "sedang", "hip hop"),
    (["edm", "elektronik", "electronic"], ["Electro", "Dance"], ["energik"], "cepat", "edm"),
    (["lofi", "lo-fi"], ["Electro", "Jazz"], ["tenang", "fokus"], "lambat", "lofi"),
]

KATA_ABAIKAN = {
    "ingin", "mau", "pengen", "pingin", "lagu", "lagu2", "yang", "untuk", "buat", "saat", "ketika",
    "aku", "saya", "gue", "gw", "lagi", "sedang", "dan", "atau", "di", "ke", "dari", "dengan",
    "yg", "nih", "dong", "deh", "sih", "musik", "cari", "carikan", "tolong", "hari", "ini", "itu",
    "sama", "banget", "bgt", "temen", "teman", "aja", "saja", "agak", "bikin", "biar", "supaya",
    "pas", "waktu", "kayak", "seperti", "punya", "enak", "cocok", "bisa", "lebih",
}


def tag_kosong():
    return {"genre": [], "mood": [], "tempo": "", "kata_kunci": [], "dari_ai": False, "bahasa": ""}


def tag_dari_teks(teks):
    teks = " ".join(str(teks or "").split())[:500]
    if not teks:
        return tag_kosong()
    kecil = " " + teks.lower() + " "
    genre, mood, kata_kunci = [], [], []
    tempo = ""
    for kata_list, daftar_genre, daftar_mood, nilai_tempo, kunci in ATURAN_MOOD:
        if any(re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", kecil) for k in kata_list):
            for g in daftar_genre:
                if g not in genre:
                    genre.append(g)
            for m in daftar_mood:
                if m not in mood:
                    mood.append(m)
            if not tempo:
                tempo = nilai_tempo
            if kunci not in kata_kunci:
                kata_kunci.append(kunci)
    sisa = [k for k in re.findall(r"[a-z0-9]+", kecil) if k not in KATA_ABAIKAN and len(k) > 2]
    if sisa:
        frasa = " ".join(sisa[:3])
        if frasa not in kata_kunci:
            kata_kunci.append(frasa)
    return {
        "genre": genre[:3],
        "mood": mood[:4],
        "tempo": tempo,
        "kata_kunci": kata_kunci[:2],
        "dari_ai": False,
        "bahasa": minta_bahasa(teks),
    }
