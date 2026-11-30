# TuneMatch

*Ceritakan suasanamu, kami carikan lagunya.*

Proyek Besar Praktikum Algoritma & Struktur Data, FTI Universitas Kristen Duta Wacana, **Kelompok GGGG**.

TuneMatch merekomendasikan lagu dari **lagu favorit + deskripsi suasana** (Python + Streamlit).

## Fitur minggu ini (Tahap 2: sampai rekomendasi dasar)

| No | Fitur | Modul utama |
|---|---|---|
| 1 | Input preferensi (suasana, jumlah rekomendasi, daftar favorit) | `app.py`, `core/favorites.py`, `core/validators.py` |
| 2 | Unggah CSV favorit | `core/validators.py` |
| 3 | Pencarian lagu dan artis (Last.fm, sampul Deezer) | `core/search.py`, `services/lastfm.py`, `services/deezer.py` |
| 4 | Rekomendasi lagu (skor 0,5 / 0,3 / 0,2, tanpa penjelasan AI) | `core/recommender.py`, `core/algorithms.py` |

Menyusul: penjelasan AI, filter/urut/cari hasil, playlist (stack, queue), dashboard, ekspor PDF/Excel.

## Arsitektur

```
UI (app.py, pages/, ui/)  ->  core/ (logika & algoritma)  ->  services/base.py (interface)
                                                                 ^ lastfm / deezer / gemini / fake / rule_based_ai
```
`core/` hanya bergantung pada interface di `services/base.py`, jadi pipeline yang sama dipakai di mode API asli,
Mode Demo, dan unit test. `services/factory.py` memilih implementasi per layanan.

Rumus skor: `Skor = 0,5 x S_similar + 0,3 x S_tag + 0,2 x S_pop`. Pengurutan memakai `merge_sort` buatan sendiri
(`core/algorithms.py`); `tests/test_algorithms.py` memastikan `core/` tidak memakai `sorted()`/`.sort()`.

## Menjalankan

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Tanpa API key, aplikasi otomatis berjalan di **Mode Demo** (53 lagu di `data/demo_tracks.json`, nilai listeners hanya perkiraan).

### API key (opsional)
Salin `.env.example` menjadi `.env`, isi `LASTFM_API_KEY` dan `GEMINI_API_KEY`, lalu jalankan ulang aplikasi atau tekan
**Reset sesi**. **Jangan commit `.env`** (sudah ada di `.gitignore`). Cek koneksi: `python scripts/check_api.py` dan
`python scripts/check_gemini.py`.

## Pengujian
```bash
pytest -q
```
Semua tes berjalan tanpa jaringan (HTTP dan Gemini disimulasikan).

## Pembagian tugas

| Anggota | Branch | File |
|---|---|---|
| Virjie G. Tumimomor | `feature/api-lastfm-deezer` | `services/lastfm.py`, `services/deezer.py`, `core/search.py`, `scripts/check_api.py` |
| Natalia G. Putri | `feature/api-gemini-cache` | `core/caching.py`, `services/gemini.py`, `services/factory.py`, `services/fake_providers.py`, `services/rule_based_ai.py`, `data/demo_tracks.json` |
| Gian Evan Misire | `feature/algoritma` | `core/algorithms.py`, `core/recommender.py` |
| Ocean G. Wuru | `feature/ui-laporan` | `app.py`, `pages/`, `ui/`, `core/validators.py`, `core/favorites.py` |

Alur kerja: `feature/*` -> Pull Request ke `dev` (wajib `pytest -q` lulus) -> `dev` -> `main` saat demo.
