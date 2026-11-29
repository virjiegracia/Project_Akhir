# TuneMatch

*Ceritakan suasanamu, kami carikan lagunya.*

Proyek Besar Praktikum Algoritma & Struktur Data - FTI Universitas Kristen Duta Wacana - **Kelompok GGGG**

## Masalah & solusi

Pendengar sering kesulitan menemukan lagu baru yang cocok dengan selera **dan** suasana atau aktivitas
(mis. *"lagu untuk belajar malam hari"*). Pencarian biasa hanya mengenali judul, artis, atau genre,
sedangkan rekomendasi platform jarang menjelaskan alasannya.

**TuneMatch** adalah web app Python + Streamlit yang merekomendasikan lagu dari **lagu favorit + deskripsi suasana**:

- **Last.fm API**: lagu mirip (`track.getSimilar`), tag, popularitas, dan lagu teratas per tag.
- **Deezer API**: sampul album dan pratinjau audio 30 detik.
- **Struktur data & algoritma buatan sendiri** (merge sort, binary search, Jaccard, normalisasi) untuk pemeringkatan.
- **Google Gemini** untuk (1) mengubah suasana menjadi tag, (2) menjelaskan tiap rekomendasi, dan (3) meringkas profil selera.
  Ada cadangan AI berbasis aturan bila Gemini tidak tersedia.
- **Mode Demo** aktif otomatis saat API key kosong, memakai 80 lagu nyata di `data/demo_tracks.json`.

## Arsitektur berlapis

```mermaid
flowchart TB
    subgraph UI["UI (Streamlit) - tanpa logika bisnis"]
        A[app.py Beranda] --- P1[1_Rekomendasi] --- P2[2_Playlist] --- P3[3_Dashboard]
        S[ui/state · ui/components · ui/sidebar]
    end
    subgraph CORE["Core - logika & algoritma"]
        R[recommender.py pipeline]
        AL[algorithms.py]
        DS[data_structures.py]
        PL[playlist.py · browse.py · search.py]
        V[validators.py · models.py · config.py]
    end
    subgraph SVC["Services - klien API (interface + DI)"]
        B[base.py: MusicDataProvider · MediaProvider · AIProvider]
        F[factory.get_providers]
        L[LastFMClient]
        D[DeezerClient]
        G[GeminiClient]
        FK[FakeMusicProvider · FakeMediaProvider · RuleBasedAI]
    end
    subgraph REP["Reports"]
        C[charts.py Plotly]
        PDF[pdf_report.py fpdf2]
        XL[excel_report.py openpyxl]
    end
    UI --> CORE --> B
    F --> L & D & G & FK
    UI --> REP
```

`core/recommender.py` hanya bergantung pada interface di `services/base.py`. Karena itu pipeline yang sama
dipakai di mode asli, Mode Demo, dan unit test. `services/factory.py` memilih implementasi per layanan:

| Layanan | Ada key / berhasil | Tanpa key / gagal |
|---|---|---|
| Last.fm | `LastFMClient` | `FakeMusicProvider` (data demo) |
| Gemini | `GeminiClient` dibungkus `FallbackAI` | `RuleBasedAI` + pesan `st.info` |
| Deezer (tanpa key) | `DeezerClient` | `None` → sampul placeholder |
| `TUNEMATCH_DEMO=1` | - | semua dipaksa demo, tanpa jaringan |

### Alur pipeline rekomendasi

```mermaid
flowchart LR
    I[Input: suasana + favorit + Top-N] --> VAL[Validasi]
    VAL --> FAV[getSimilar + getTopTags<br/>tiap favorit - cache-first]
    FAV --> AI1[Gemini mood_to_tags<br/>→ lastfm_tags]
    AI1 --> TAG[tag.getTopTracks<br/>tiap tag - cache-first]
    TAG --> SET[Gabung SET kandidat<br/>− favorit − duplikat]
    SET --> PRE[Pra-peringkat → ±60 teratas]
    PRE --> EN[Enrich track.getInfo]
    EN --> SC[Skor 0.5/0.3/0.2]
    SC --> MS[merge_sort menurun → Top-N]
    MS --> AI2[Gemini explain - 1 panggilan batch]
    AI2 --> DZ[Deezer sampul + pratinjau]
    DZ --> OUT[(results, meta)]
```

## Pemetaan struktur data & algoritma

| Konsep | File / fungsi | Dipakai untuk | Kompleksitas |
|---|---|---|---|
| **Dictionary** | `core/data_structures.py` → `SongCache` (get/put/has/get_field) | Cache lagu dengan kunci `"artis \| judul"` ternormalisasi, statistik hit/miss | O(1) rata-rata |
| **Set** | `core/recommender.py` (`candidate_keys = set(candidates) - favorite_keys`), `core/playlist.py` | Menggabungkan kandidat, membuang favorit/duplikat, mencegah duplikat playlist | O(1) per operasi |
| **List** | favorit, hasil, playlist (list of dict) | Urutan data di semua halaman | O(1) akses indeks |
| **Stack** | `Stack` di `core/data_structures.py`; `Playlist.undo` di `core/playlist.py`; riwayat pencarian di `ui/state.py` | Undo penghapusan playlist (posisi semula) & 5 pencarian terakhir | push/pop O(1) |
| **Queue** | `PlayQueue` (collections.deque); `Player` di `core/playlist.py` | Antrean putar (tombol "Putar berikutnya") | enqueue/dequeue O(1) |
| **Merge sort** | `core/algorithms.py` → `merge_sort` (rekursif, stabil, case-insensitive) | Peringkat skor, urutkan hasil (skor/listeners/judul/artis), frekuensi tag | O(n log n) |
| **Binary search** | `binary_search`, `binary_search_all`, `binary_search_prefix` | Cari judul di hasil & playlist (persis / awalan) | O(log n) / O(log n + k) |
| **Jaccard** | `jaccard(a, b)` | S_tag: kecocokan tag kandidat dengan tag favorit ∪ tag AI | O(\|A\| + \|B\|) |
| **Normalisasi** | `normalize`, `popularity_scores` (log1p + min-max) | S_pop | O(n) |
| **Skoring** | `score_candidates`, `combine_score`, `similarity_score` | Skor akhir tiap kandidat | O(c·f + c·t) |

Fitur inti **tidak** memakai `sorted()`, `list.sort()`, `bisect`, maupun `df.sort_values`. Ini dicek otomatis oleh
`tests/test_algorithms.py::test_core_does_not_use_builtin_sorting`.

### Rumus skor (bobot tetap)

```
Skor     = 0.5 × S_similar + 0.3 × S_tag + 0.2 × S_pop
S_similar = (jumlah favorit yang daftar mirip-nya memuat kandidat ÷ jumlah favorit) × rata-rata match
S_tag     = Jaccard(tag kandidat, tag favorit ∪ lastfm_tags dari AI)
S_pop     = min-max( log1p(listeners) )          (semua sama → 1.0)
```
Nilai `s_similar`, `s_tag`, `s_pop`, dan `score` disimpan di setiap lagu dan ditampilkan di expander "Rincian skor".

## Instalasi

```bash
# Python 3.10+
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

> **Grafik di PDF:** `kaleido` versi 1.x membutuhkan Google Chrome. Jika Chrome belum terpasang, jalankan
> `plotly_get_chrome` sekali. Bila tetap gagal, PDF tetap memuat 2 grafik yang digambar langsung oleh fpdf2.

## Menjalankan Mode Demo (tanpa API key)

```bash
streamlit run app.py
```
Jika `.env` kosong, bagian "Sumber data" di sidebar menunjukkan Last.fm dan Gemini dalam mode demo. Semua fitur tetap berjalan memakai 80 lagu nyata di
`data/demo_tracks.json`. Nilai listeners di sana hanya perkiraan, dan daftar lagu mirip dihitung dari kemiripan tag.
Jalankan `python scripts/build_demo_data.py` untuk membangun ulang dataset.

## Cara memasukkan API key

1. **Last.fm**: buka <https://www.last.fm/api/account/create>, login, lalu isi *Application name* (mis. "TuneMatch UKDW")
   dan *Description*. Kolom callback boleh dikosongkan. Salin nilai **API key** (bukan *Shared secret*).
2. **Gemini**: buka <https://aistudio.google.com/apikey>, klik **Create API key**, lalu salin key-nya.
3. Di folder proyek, salin `.env.example` menjadi `.env`. File `.env` kosong sudah tersedia.
   ```
   LASTFM_API_KEY=tempel_key_lastfm_di_sini
   GEMINI_API_KEY=tempel_key_gemini_di_sini
   GEMINI_MODEL=gemini-3.5-flash
   TUNEMATCH_DEMO=0
   ```
   Tulis tanpa tanda kutip dan tanpa spasi di sekitar `=`. **Jangan pernah commit `.env`** (sudah ada di `.gitignore`).
4. Cek koneksi: `python scripts/check_api.py`. Semua layanan harus ✅.
5. Jalankan ulang `streamlit run app.py`, atau tekan **Reset sesi** di sidebar. Ketiga sumber data di sidebar akan berstatus API asli.

Untuk Streamlit Community Cloud, isi `.streamlit/secrets.toml` (contoh: `.streamlit/secrets.toml.example`).
Urutan pembacaan konfigurasi: `st.secrets` → `.env` → variabel lingkungan.

### `scripts/check_api.py`
Skrip ini menguji 1 panggilan ringan ke setiap layanan:
- Last.fm: `track.search "Bon Iver Holocene"`
- Deezer: search
- Gemini: `mood_to_tags("lagu belajar malam")`

Hasilnya dicetak sebagai tabel ✅/❌ dengan diagnosis (key salah, model tidak tersedia, kuota habis, jaringan)
dan saran perbaikan. Jika model Gemini tidak tersedia, skrip menampilkan model Flash yang tersedia untuk key
tersebut; pilih salah satu, misalnya `GEMINI_MODEL=gemini-flash-latest`. Nilai key tidak pernah dicetak.

## Pengujian

```bash
pytest -q
```
Semua pengujian berjalan **tanpa jaringan**: provider palsu dipakai, dan respons HTTP Last.fm, Deezer, serta Gemini disimulasikan.
Yang diuji:
- **Algoritma**: list kosong, 1 elemen, duplikat, stabilitas, reverse, case-insensitive, prefix, bobot dan rentang skor 0–1.
- **Struktur data**: LIFO/FIFO, pop/dequeue pada struktur kosong, normalisasi key.
- **Validator CSV**.
- **Recommender end-to-end**: favorit tidak muncul di hasil, tanpa duplikat, terurut menurun, ≤ top_n, fallback AI, cache mengurangi panggilan API.
- **Klien API & laporan Excel**.

Uji PDF dan Plotly otomatis dilewati (`skip`) bila paketnya belum terpasang.

## Format CSV favorit

```csv
judul,artis
Holocene,Bon Iver
Weightless,Marconi Union
```
Header boleh `judul,artis` atau `title,artist`. Pemisah `,`, `;`, dan tab dikenali otomatis, termasuk file CSV dari
Excel berbahasa Indonesia. Spasi di-trim, duplikat dibuang, dan jumlah favorit dibatasi maksimal 20. Baris yang
ditolak dilaporkan beserta nomor baris dan alasannya. Contoh file: `data/sample_favorites.csv`, juga bisa diunduh di Beranda.

## Struktur folder

```
tunematch/
├── app.py                  # Beranda
├── pages/                  # 1_Rekomendasi · 2_Playlist · 3_Dashboard
├── core/                   # config, models, data_structures, algorithms, recommender, validators,
│                           # playlist, browse, search, caching
├── services/               # base, factory, lastfm, deezer, gemini, fake_providers, rule_based_ai
├── reports/                # charts, pdf_report, excel_report, context
├── ui/                     # state, components, sidebar
├── data/                   # demo_tracks.json (80 lagu), sample_favorites.csv
├── assets/fonts/           # DejaVu Sans (Unicode PDF) + lisensi
├── scripts/                # check_api.py, build_demo_data.py
└── tests/                  # pytest
```

## Pembagian tugas & branch GitHub

| Anggota | Peran | Branch | Modul utama |
|---|---|---|---|
| Virjie G. Tumimomor | Data & API | `feature/api` | `services/lastfm.py`, `services/deezer.py`, `scripts/check_api.py` |
| Natalia G. Putri | Data & API | `feature/api` | `services/gemini.py`, `services/factory.py`, `data/` |
| Gian Evan Misire | Algoritma | `feature/algoritma` | `core/algorithms.py`, `core/data_structures.py`, `core/recommender.py`, `tests/` |
| Ocean G. Wuru | UI & Laporan | `feature/ui-laporan` | `app.py`, `pages/`, `ui/`, `reports/`, README |

Alur kerja: `feature/*` → Pull Request ke `dev` (wajib `pytest -q` lulus) → `dev` → `main` saat rilis atau demo.

## Checklist requirement

- [x] Python + Streamlit + visualisasi data: `app.py`, `pages/`, `reports/charts.py`
- [x] ≥1 input pengguna (manual, pencarian, CSV) dan ≥1 data eksternal (Last.fm + Deezer): `app.py`, `core/validators.py`, `services/`
- [x] Struktur data dictionary, set, list, stack, dan queue, semuanya terpakai nyata (lihat tabel pemetaan)
- [x] Algoritma merge sort, binary search, dan skoring (Jaccard + normalisasi), semuanya manual: `core/algorithms.py`
- [x] ≥2 visualisasi (bar, donat, scatter): `reports/charts.py`, `pages/3_Dashboard.py`
- [x] Ekspor PDF dan Excel: `reports/pdf_report.py`, `reports/excel_report.py`
- [x] AI API (Gemini) untuk tag, penjelasan, dan ringkasan, dengan fallback: `services/gemini.py`, `services/factory.py`, `services/rule_based_ai.py`
- [x] Menyelesaikan masalah yang jelas: rekomendasi lagu berbasis suasana dengan penjelasan
