def merge_sort(data, kunci, menurun=False):
    data = list(data)
    if len(data) <= 1:
        return data
    tengah = len(data) // 2
    kiri = merge_sort(data[:tengah], kunci, menurun)
    kanan = merge_sort(data[tengah:], kunci, menurun)
    return _gabung(kiri, kanan, kunci, menurun)


def _gabung(kiri, kanan, kunci, menurun):
    hasil = []
    i = 0
    j = 0
    while i < len(kiri) and j < len(kanan):
        a = kunci(kiri[i])
        b = kunci(kanan[j])
        ambil_kiri = a >= b if menurun else a <= b
        if ambil_kiri:
            hasil.append(kiri[i])
            i += 1
        else:
            hasil.append(kanan[j])
            j += 1
    hasil.extend(kiri[i:])
    hasil.extend(kanan[j:])
    return hasil


def jaccard(himpunan_a, himpunan_b):
    a = set(himpunan_a)
    b = set(himpunan_b)
    gabungan = a | b
    if not gabungan:
        return 0.0
    return len(a & b) / len(gabungan)


def binary_search_awalan(data, awalan, kunci):
    """Semua elemen yang kuncinya diawali `awalan`. `data` harus sudah urut naik menurut `kunci`."""
    kiri, kanan = 0, len(data)
    while kiri < kanan:
        tengah = (kiri + kanan) // 2
        if kunci(data[tengah]) < awalan:
            kiri = tengah + 1
        else:
            kanan = tengah
    # kiri sekarang posisi pertama yang >= awalan; elemen berawalan sama pasti berderet setelahnya
    hasil = []
    while kiri < len(data) and kunci(data[kiri]).startswith(awalan):
        hasil.append(data[kiri])
        kiri += 1
    return hasil
