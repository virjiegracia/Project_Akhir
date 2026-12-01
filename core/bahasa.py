import re

KATA_INDONESIA = {
    "aku", "kamu", "kau", "engkau", "dikau", "dia", "kita", "kami", "mereka", "diriku", "dirimu",
    "cinta", "hati", "rindu", "sayang", "kasih", "kekasih", "pacar", "mantan", "teman", "sahabat", "kawan",
    "sedih", "bahagia", "senang", "gembira", "duka", "lara", "pilu", "sepi", "sunyi", "hampa", "luka",
    "lagi", "yang", "dan", "di", "ke", "dari", "untuk", "buat", "dengan", "tanpa", "bersama", "berdua",
    "tak", "tidak", "bukan", "jangan", "takkan", "tiada", "ingin", "mau", "akan", "kan", "sudah", "telah",
    "tlah", "belum", "masih", "selalu", "pernah", "hanya", "cuma", "saja", "juga", "pun", "lah", "kah",
    "hujan", "malam", "pagi", "siang", "senja", "langit", "bintang", "bulan", "mentari", "matahari",
    "laut", "pantai", "gunung", "angin", "awan", "pelangi", "bunga", "rumah", "jalan", "pulang", "pergi",
    "datang", "kembali", "tinggal", "selamat", "sampai", "jumpa", "nanti", "esok", "kemarin", "hari",
    "waktu", "masa", "lalu", "depan", "mimpi", "harapan", "harap", "doa", "tuhan", "ibu", "ayah", "bunda",
    "mata", "tangis", "menangis", "tertawa", "senyum", "senyuman", "peluk", "pelukan", "cium", "janji",
    "setia", "bodoh", "gila", "indah", "cantik", "manis", "satu", "dua", "tiga", "seribu", "sejuta",
    "semua", "segala", "sendiri", "sendirian", "hilang", "jatuh", "bangun", "terbang", "mati", "hidup",
    "jiwa", "raga", "rasa", "perasaan", "suara", "lagu", "nada", "kisah", "cerita", "akhir", "awal",
    "mulai", "baru", "lama", "muda", "kecil", "besar", "panjang", "jauh", "dekat", "benci", "takut",
    "berani", "lelah", "kuat", "lemah", "sakit", "salah", "benar", "maaf", "terima", "tolong", "coba",
    "biar", "biarlah", "kini", "dulu", "sekarang", "tetap", "terus", "pasti", "mungkin", "entah", "apa",
    "siapa", "mengapa", "kenapa", "bagaimana", "dimana", "kapan", "ada", "adalah", "ini", "itu", "begitu",
    "seperti", "bagai", "bagaikan", "sebuah", "wahai", "tentang", "kepada", "bila", "jika",
    "kalau", "andai", "seandainya", "semoga", "agar", "supaya", "karena", "tapi", "namun", "atau",
    "sebelum", "sesudah", "setelah", "selamanya", "abadi", "rahasia", "asmara", "cemburu", "patah",
    "kecewa", "tenang", "damai", "rela", "ikhlas", "melepas", "pamit", "rumpang", "garam",
    "madu", "kopi", "manusia", "dunia", "bumi", "semesta", "cahaya", "gelap", "terang", "dingin",
    "hangat", "panas", "tidur", "bangunkan", "tunggu", "menunggu", "mencari", "cari", "temukan",
    "bertemu", "berpisah", "pisah", "putus", "jadian", "selingkuh", "galau", "baper", "kangen",
    "sementara", "tinggi", "rendah", "anak", "orang", "bapak", "adik", "kakak", "nenek",
    "kampung", "kota", "desa", "negeri", "tanah", "merah", "putih", "biru", "hitam", "hijau",
    "kali", "kedua", "pertama", "terakhir", "sial", "kowe", "ojo", "tresno", "ati", "lungo", "tanpo",
    "udan", "mendung", "wong", "opo", "durung", "isih", "lali", "neng",
}

KATA_ASING = {
    "the", "you", "your", "you're", "youre", "me", "my", "mine", "i", "i'm", "im", "we", "our", "us",
    "they", "their", "he", "she", "his", "her", "love", "baby", "girl", "boy", "heart", "night", "day",
    "don't", "dont", "can't", "cant", "won't", "wont", "is", "are", "was", "were", "be", "been", "of",
    "in", "on", "at", "to", "for", "with", "without", "and", "all", "what", "when", "where", "why", "how",
    "this", "that", "it", "it's", "its", "just", "like", "so", "yes", "go", "come", "back", "home",
    "feel", "know", "never", "ever", "forever", "again", "still", "want", "need", "time", "life", "world",
    "light", "dream", "fall", "call", "tell", "say", "gone", "alone", "lonely", "loneliest", "together",
    "better", "good", "bad", "sorry", "hold", "stay", "run", "away", "down", "up", "out", "over", "into",
    "around", "wish", "kiss", "sweet", "beautiful", "crazy", "little", "more", "last", "first", "only",
    "every", "everything", "nothing", "something", "someone", "somebody", "nobody", "people", "song",
    "songs", "sad", "happy", "cry", "crying", "tears", "goodbye", "hello", "tonight", "today",
    "tomorrow", "yesterday", "summer", "winter", "rain", "sun", "moon", "star", "stars", "sky", "fire",
    "blue", "red", "black", "white", "gold", "golden", "young", "wild", "free", "lost", "found", "broken",
    "remember", "forget", "believe", "think", "thinking", "will", "would", "could", "should", "have",
    "has", "had", "do", "does", "did", "make", "made", "take", "give", "let", "get", "got", "see", "look",
    "kind", "fly", "dance", "dancing", "party", "talk", "walk", "boyfriend", "girlfriend", "lover",
    "friend", "friends", "ocean", "river", "road", "city", "town", "street", "eyes", "face", "body",
}

LABEL_INDONESIA = [
    "indonesia", "musica studio", "trinity optima", "aquarius musikindo", "nagaswara", "e-motion entertainment",
    "juni records", "demajors", "sun eater", "netrilis", "hits records", "my music records", "ffwd records",
    "elevation records", "tulus company", "aksara records", "ivy league music", "orange cliff records",
    "falcon music",
]

AKHIRAN = ("nya", "ku", "mu", "lah", "kah", "pun")

POLA_INDONESIA = re.compile(r"(?<![a-z])(indonesia|indo|lokal|nusantara|dalam negeri|tanah air)(?![a-z])")
POLA_ASING = re.compile(
    r"(?<![a-z])(barat|inggris|english|luar negeri|mancanegara|internasional|western|korea|kpop|k-pop|jepang|jpop|j-pop)(?![a-z])"
)


def minta_bahasa(teks):
    kecil = " ".join(str(teks or "").lower().split())
    indonesia = bool(POLA_INDONESIA.search(kecil))
    asing = bool(POLA_ASING.search(kecil))
    if indonesia and not asing:
        return "indonesia"
    if asing and not indonesia:
        return "asing"
    return ""


def _bersihkan_judul(judul):
    teks = str(judul or "").lower()
    teks = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", teks)
    teks = re.split(r"\s-\s", teks)[0]
    teks = teks.replace("\u2019", "'")
    return re.findall(r"[a-z']+", teks)


def _kata_indonesia(kata):
    if kata in KATA_INDONESIA:
        return True
    for akhiran in AKHIRAN:
        if kata.endswith(akhiran) and len(kata) - len(akhiran) >= 3 and kata[: -len(akhiran)] in KATA_INDONESIA:
            return True
    return False


def bahasa_judul(judul):
    jumlah_id = 0
    jumlah_asing = 0
    for kata in _bersihkan_judul(judul):
        if _kata_indonesia(kata):
            jumlah_id += 1
        elif kata in KATA_ASING:
            jumlah_asing += 1
    if jumlah_id > jumlah_asing:
        return "id"
    if jumlah_asing > jumlah_id:
        return "asing"
    return ""


def label_indonesia(label):
    kecil = str(label or "").lower()
    return any(nama in kecil for nama in LABEL_INDONESIA)


def cocok_bahasa(nilai, permintaan):
    if permintaan == "indonesia":
        return nilai == "id"
    if permintaan == "asing":
        return nilai == "asing"
    return True
