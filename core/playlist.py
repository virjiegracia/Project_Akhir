"""Playlist (list), riwayat hapus untuk undo (stack, LIFO), dan antrean putar (queue, FIFO dengan collections.deque)."""


def ada(playlist, kunci):
    return any(lagu["kunci"] == kunci for lagu in playlist)


def tambah(playlist, lagu):
    if ada(playlist, lagu["kunci"]):
        return False
    playlist.append(lagu)
    return True


def hapus(playlist, riwayat, kunci):
    """Menghapus lagu dari playlist dan mendorongnya ke stack riwayat bersama posisinya."""
    for posisi, lagu in enumerate(playlist):
        if lagu["kunci"] == kunci:
            riwayat.append((posisi, playlist.pop(posisi)))
            return lagu
    return None


def undo(playlist, riwayat):
    """Mengambil lagu teratas dari stack (yang terakhir dihapus) dan mengembalikannya ke posisi semula."""
    if not riwayat:
        return None
    posisi, lagu = riwayat.pop()
    # lagu yang sudah ditambahkan lagi dari halaman Rekomendasi tidak dimasukkan dua kali
    if not ada(playlist, lagu["kunci"]):
        playlist.insert(min(posisi, len(playlist)), lagu)
    return lagu


def antre(antrean, lagu):
    antrean.append(lagu)


def putar_berikutnya(antrean):
    """Lagu yang pertama masuk antrean diputar lebih dulu."""
    return antrean.popleft() if antrean else None
