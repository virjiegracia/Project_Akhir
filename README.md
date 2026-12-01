# TuneMatch - Tahap 1

Ceritakan suasanamu, kami carikan lagunya.

Proyek Besar Praktikum Algoritma dan Struktur Data, Fakultas Teknologi Informasi, Universitas Kristen Duta Wacana.
Kelompok GGGG.

## Fitur tahap 1

1. Input preferensi: deskripsi suasana, lagu favorit, dan jumlah rekomendasi
2. Unggah daftar lagu favorit (CSV) dengan validasi kolom dan pembersihan data
3. Pencarian lagu dan artis melalui Deezer API, dengan sampul dan pratinjau 30 detik
4. Rekomendasi Top-N lagu berdasarkan skor kemiripan

Pada tahap ini deskripsi suasana dibaca dengan kamus kata kunci, belum memakai Gemini.

## Menjalankan

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Deezer API tidak memerlukan API key. Untuk mengecek koneksi ke Deezer jalankan `python scripts/check_api.py`.

## Format CSV

File CSV minimal berisi kolom `judul` dan `artis`. Contoh ada di `contoh_lagu_favorit.csv`.

## Struktur folder

```
app.py                  halaman Streamlit (Ocean)
modul/gaya.py           tampilan (Ocean)
services/deezer.py      klien Deezer API, penanganan galat, batas permintaan (Virjie)
core/search.py          pencarian lagu dan artis, pencocokan baris CSV (Virjie)
scripts/check_api.py    cek koneksi Deezer (Virjie)
tests/                  tes klien Deezer dan pencarian tanpa jaringan (Virjie)
modul/cache.py          cache dictionary untuk respons API dan data lagu (Grecia)
modul/suasana.py        membaca deskripsi suasana menjadi tag (Grecia)
modul/bahasa.py         deteksi permintaan dan bahasa lagu (Grecia)
modul/csv_lagu.py       membaca dan membersihkan file CSV (Grecia)
modul/struktur_data.py  merge sort dan Jaccard (Gian)
modul/rekomendasi.py    pengumpulan kandidat dan skor kemiripan (Gian)
uji_algoritma.py        pengujian logika rekomendasi (Gian)
```

## Rumus skor

Skor = 0,5 x kemunculan pada daftar lagu mirip Deezer + 0,3 x kemiripan tag (Jaccard) + 0,2 x popularitas ternormalisasi.
