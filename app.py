import html
import inspect

import streamlit as st

from core.search import cari_lagu, cocokkan_banyak
from ui import suasana
from modul.csv_lagu import MAKS_BARIS, CSVTidakValid, baca_csv
from ui.gaya import CSS
from modul.rekomendasi import buat_rekomendasi
from services import deezer as dz

st.set_page_config(page_title="TuneMatch", layout="wide", initial_sidebar_state="expanded")

HALAMAN = ["Beranda", "Rekomendasi", "Playlist & Dashboard", "Tentang"]


def _parameter(fungsi):
    try:
        return inspect.signature(fungsi).parameters
    except (TypeError, ValueError):
        return {}


def _lebar_penuh(fungsi):
    parameter = _parameter(fungsi)
    if "width" in parameter:
        return {"width": "stretch"}
    if "use_container_width" in parameter:
        return {"use_container_width": True}
    return {}


PENUH_TOMBOL = _lebar_penuh(st.button)
PENUH_KIRIM = _lebar_penuh(st.form_submit_button)
OPSI_AUDIO = {"autoplay": True} if "autoplay" in _parameter(st.audio) else {}
OPSI_FORM = {"border": False} if "border" in _parameter(st.form) else {}


def e(teks):
    return html.escape(str(teks))


def _pendek(teks, batas):
    teks = str(teks)
    if len(teks) <= batas:
        return teks
    return teks[: batas - 3].rstrip() + "..."


def _siapkan_state():
    bawaan = {
        "halaman": "Beranda",
        "favorit": [],
        "hasil_cari": [],
        "galat_cari": None,
        "mood_teks": "",
        "jumlah_rek": 10,
        "hasil": None,
        "preview_id": None,
        "csv_tanda": None,
        "pesan_csv": [],
        "pesan": None,
    }
    for kunci, nilai in bawaan.items():
        if kunci not in st.session_state:
            st.session_state[kunci] = nilai
    for kunci in ("mood_teks", "jumlah_rek"):
        st.session_state[kunci] = st.session_state[kunci]


def _judul(teks, sub=None):
    st.markdown(f"<div class='judul-halaman'>{e(teks)}</div>", unsafe_allow_html=True)
    if sub:
        st.markdown(f"<div class='sub-halaman'>{e(sub)}</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)


def _label(teks):
    st.markdown(f"<div class='label-bagian'>{e(teks)}</div>", unsafe_allow_html=True)


def _kosong(teks):
    st.markdown(f"<div class='kosong'>{e(teks)}</div>", unsafe_allow_html=True)


def _pindah(nama):
    st.session_state.halaman = nama


def _tambah_favorit(lagu):
    if lagu["kunci"] in {f["kunci"] for f in st.session_state.favorit}:
        st.session_state.pesan = "Lagu tersebut sudah ada di daftar favorit."
        return
    st.session_state.favorit.append(lagu)


def _tambah_dari_hasil():
    hasil = st.session_state.hasil_cari
    pilihan = st.session_state.get("pilih_hasil")
    if isinstance(pilihan, int) and 0 <= pilihan < len(hasil):
        _tambah_favorit(hasil[pilihan])


def _hapus_favorit(kunci):
    st.session_state.favorit = [f for f in st.session_state.favorit if f["kunci"] != kunci]


def _atur_preview(id_lagu):
    st.session_state.preview_id = None if st.session_state.preview_id == id_lagu else id_lagu


def _sidebar():
    with st.sidebar:
        st.markdown("<div class='judul-sidebar'>TuneMatch</div>", unsafe_allow_html=True)
        for i, nama in enumerate(HALAMAN):
            st.button(
                nama,
                key=f"nav_{i}",
                type="primary" if st.session_state.halaman == nama else "secondary",
                on_click=_pindah,
                args=(nama,),
                **PENUH_TOMBOL,
            )


def _proses_csv(berkas):
    pesan = []
    try:
        pasangan, terpotong = baca_csv(berkas.getvalue())
    except CSVTidakValid as galat:
        st.session_state.pesan_csv = [("galat", str(galat))]
        return
    if terpotong:
        pesan.append(("info", f"Hanya {MAKS_BARIS} baris pertama yang diproses."))
    try:
        with st.spinner("Mencocokkan lagu dari CSV dengan Deezer..."):
            hasil = cocokkan_banyak(pasangan)
    except dz.DeezerError as galat:
        st.session_state.pesan_csv = [("galat", str(galat))]
        return
    ditambah = 0
    tidak_ketemu = []
    for (judul, artis), lagu in zip(pasangan, hasil):
        if lagu is None:
            tidak_ketemu.append(f"{judul} - {artis}")
            continue
        if lagu["kunci"] not in {f["kunci"] for f in st.session_state.favorit}:
            st.session_state.favorit.append(lagu)
            ditambah += 1
    if ditambah:
        pesan.insert(0, ("sukses", f"{ditambah} lagu dari CSV ditambahkan ke favorit."))
    elif not tidak_ketemu:
        pesan.insert(0, ("info", "Semua lagu di CSV sudah ada di daftar favorit."))
    if tidak_ketemu:
        pesan.append(("peringatan", "Tidak ditemukan di Deezer: " + "; ".join(tidak_ketemu[:8]) + (" ..." if len(tidak_ketemu) > 8 else "")))
    st.session_state.pesan_csv = pesan


def _tampilkan_pesan_csv():
    for jenis, teks in st.session_state.pesan_csv:
        if jenis == "sukses":
            st.success(teks)
        elif jenis == "peringatan":
            st.warning(teks)
        elif jenis == "galat":
            st.error(teks)
        else:
            st.info(teks)


def _jalankan_rekomendasi(tempat):
    teks = str(st.session_state.mood_teks or "").strip()
    favorit = list(st.session_state.favorit)
    if not teks and not favorit:
        tempat.warning("Ceritakan suasana hatimu atau pilih minimal satu lagu favorit terlebih dahulu.")
        return
    with tempat.container():
        bar = st.progress(0, text="Membaca deskripsi suasana...")

        def lapor(persen, keterangan):
            bar.progress(max(0, min(100, int(persen))), text=keterangan)

        try:
            tag = suasana.tag_dari_teks(teks)
            hasil = buat_rekomendasi(favorit, tag, st.session_state.jumlah_rek, lapor)
        except dz.DeezerError as galat:
            bar.empty()
            st.error(str(galat))
            return
        except Exception:
            bar.empty()
            st.error("Terjadi kendala saat menyusun rekomendasi. Silakan coba beberapa saat lagi.")
            return
        bar.empty()
        if not hasil["lagu"]:
            if hasil.get("bahasa"):
                st.warning("Belum ada lagu dengan bahasa yang diminta. Coba ubah deskripsi suasana atau tambahkan lagu favorit lain.")
            else:
                st.warning("Belum ada lagu yang cocok. Coba tambahkan lagu favorit lain atau ubah deskripsi suasana.")
            return
    st.session_state.hasil = hasil
    st.session_state.preview_id = None
    st.session_state.halaman = "Rekomendasi"
    st.rerun()


def halaman_beranda():
    _judul("Temukan Lagu yang Pas untuk Suasanamu", "Ceritakan mood atau aktivitasmu, pilih lagu favorit, dapatkan rekomendasi.")

    _label("1. Ceritakan suasana hatimu")
    st.text_area(
        "Suasana hati",
        key="mood_teks",
        placeholder="contoh: ingin lagu santai untuk belajar malam hari...",
        height=100,
        max_chars=500,
        label_visibility="collapsed",
    )

    _label("2. Lagu / artis favorit")
    with st.form("form_cari", clear_on_submit=False, **OPSI_FORM):
        kolom_input, kolom_tombol, _ = st.columns([4.3, 1, 1.4])
        with kolom_input:
            st.text_input("Cari lagu", key="kata_cari", placeholder="Cari lagu atau artis...  (Deezer)", label_visibility="collapsed")
        with kolom_tombol:
            dicari = st.form_submit_button("Cari", **PENUH_KIRIM)

    if dicari:
        kata = str(st.session_state.get("kata_cari") or "").strip()
        with st.spinner("Mencari di Deezer..."):
            hasil, pesan = cari_lagu(kata)
        st.session_state.hasil_cari = hasil
        st.session_state.pilih_hasil = 0
        st.session_state.galat_cari = pesan

    if st.session_state.galat_cari:
        st.warning(st.session_state.galat_cari)
        st.session_state.galat_cari = None

    hasil_cari = st.session_state.hasil_cari
    if hasil_cari:
        if st.session_state.get("pilih_hasil") not in range(len(hasil_cari)):
            st.session_state.pilih_hasil = 0
        kolom_pilih, kolom_tambah, _ = st.columns([4.3, 1, 1.4])
        with kolom_pilih:
            st.selectbox(
                "Hasil pencarian",
                options=list(range(len(hasil_cari))),
                format_func=lambda i: f"{hasil_cari[i]['judul']} - {hasil_cari[i]['artis']}"
                + (f"  ({hasil_cari[i]['album']})" if hasil_cari[i]["album"] else ""),
                key="pilih_hasil",
                label_visibility="collapsed",
            )
        with kolom_tambah:
            st.button("Tambah", key="tombol_tambah", on_click=_tambah_dari_hasil, **PENUH_TOMBOL)

    favorit = st.session_state.favorit
    if favorit:
        st.markdown("<div style='height:0.4rem'></div>", unsafe_allow_html=True)
        for awal in range(0, len(favorit), 3):
            kolom = st.columns(3)
            for tempat, lagu in zip(kolom, favorit[awal: awal + 3]):
                with tempat:
                    st.button(
                        f"x  {_pendek(lagu['artis'] + ' - ' + lagu['judul'], 34)}",
                        key=f"chip_{lagu['id']}",
                        on_click=_hapus_favorit,
                        args=(lagu["kunci"],),
                        help="Hapus dari daftar favorit",
                        **PENUH_TOMBOL,
                    )
    else:
        _kosong("Belum ada lagu favorit. Cari lalu tekan Tambah, atau unggah file CSV.")

    _label("atau unggah file CSV (judul, artis)")
    kolom_unggah, _ = st.columns([4.3, 2.4])
    with kolom_unggah:
        berkas = st.file_uploader("Unggah CSV", type=["csv"], key="berkas_csv", label_visibility="collapsed")
    if berkas is None:
        st.session_state.csv_tanda = None
        st.session_state.pesan_csv = []
    else:
        tanda = (berkas.name, len(berkas.getvalue()))
        if tanda != st.session_state.csv_tanda:
            st.session_state.csv_tanda = tanda
            _proses_csv(berkas)
            st.rerun()
    _tampilkan_pesan_csv()

    _label("3. Jumlah rekomendasi")
    kolom_geser, kolom_angka, _ = st.columns([4.3, 1, 1.4])
    with kolom_geser:
        st.slider("Jumlah rekomendasi", min_value=5, max_value=30, step=1, key="jumlah_rek", label_visibility="collapsed")
    with kolom_angka:
        st.markdown(f"<div class='label-jumlah'>{int(st.session_state.jumlah_rek)} lagu</div>", unsafe_allow_html=True)

    st.markdown("<div style='height:0.8rem'></div>", unsafe_allow_html=True)
    kolom_mulai, _ = st.columns([2.4, 4.3])
    with kolom_mulai:
        mulai = st.button("Cari Rekomendasi", key="tombol_rekomendasi", type="primary", **PENUH_TOMBOL)
    tempat_proses = st.empty()
    if mulai:
        _jalankan_rekomendasi(tempat_proses)


def _kartu_lagu(nomor, lagu):
    with st.container(border=True):
        kolom_cover, kolom_isi, kolom_tombol = st.columns([1.1, 6, 1.35])
        with kolom_cover:
            if lagu.get("cover"):
                st.image(lagu["cover"], width=100)
            else:
                st.markdown("<div class='cover-kosong'></div>", unsafe_allow_html=True)
        with kolom_isi:
            genre = ", ".join(g.lower() for g in lagu.get("genre") or []) or "-"
            st.markdown(
                f"<div class='judul-kartu'>{nomor}. {e(lagu['judul'])} - {e(lagu['artis'])}</div>"
                f"<div class='meta-kartu'>Genre: {e(genre)} &nbsp;&nbsp;|&nbsp;&nbsp; Kemiripan: {int(lagu.get('kemiripan', 0))}%</div>"
                f"<div class='kotak-ai'><div class='label-ai'>Sumber rekomendasi:</div>"
                f"<div class='isi-ai'>Ditemukan dari {e(lagu.get('sumber') or '-')}.</div></div>",
                unsafe_allow_html=True,
            )
        with kolom_tombol:
            st.button("Preview", key=f"preview_{lagu['id']}", on_click=_atur_preview, args=(lagu["id"],), **PENUH_TOMBOL)
        if st.session_state.preview_id == lagu["id"]:
            if lagu.get("preview"):
                st.audio(lagu["preview"], format="audio/mpeg", **OPSI_AUDIO)
            else:
                _kosong("Pratinjau 30 detik tidak tersedia untuk lagu ini.")


def halaman_rekomendasi():
    _judul("Hasil Rekomendasi")
    hasil = st.session_state.hasil
    if not hasil or not hasil.get("lagu"):
        _kosong("Belum ada rekomendasi. Isi preferensi di halaman Beranda lalu tekan Cari Rekomendasi.")
        st.button("Ke Beranda", key="ke_beranda", on_click=_pindah, args=("Beranda",))
        return

    daftar = hasil["lagu"]
    tag = hasil.get("tag") or {}
    bagian_tag = []
    if tag.get("mood"):
        bagian_tag.append("mood " + ", ".join(tag["mood"]))
    if tag.get("genre"):
        bagian_tag.append("genre " + ", ".join(g.lower() for g in tag["genre"]))
    if tag.get("tempo"):
        bagian_tag.append("tempo " + tag["tempo"])
    if hasil.get("bahasa") == "indonesia":
        bagian_tag.append("hanya lagu berbahasa Indonesia")
    elif hasil.get("bahasa") == "asing":
        bagian_tag.append("hanya lagu berbahasa asing")
    if bagian_tag:
        st.markdown(f"<div class='catatan'>Tag dari deskripsimu: {e(' | '.join(bagian_tag))}</div>", unsafe_allow_html=True)
    if hasil.get("bahasa") and len(daftar) < int(hasil.get("jumlah_diminta") or 0):
        nama_bahasa = "Indonesia" if hasil["bahasa"] == "indonesia" else "asing"
        st.markdown(
            f"<div class='catatan'>Hanya {len(daftar)} lagu berbahasa {nama_bahasa} yang ditemukan di Deezer untuk permintaan ini.</div>",
            unsafe_allow_html=True,
        )
    st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)

    for nomor, lagu in enumerate(daftar, 1):
        _kartu_lagu(nomor, lagu)


def halaman_playlist():
    _judul("Playlist & Dashboard")
    _kosong("Playlist, antrean putar, dashboard, dan ekspor laporan dikerjakan pada tahap berikutnya.")


def halaman_tentang():
    _judul("Tentang TuneMatch", "Ceritakan suasanamu, kami carikan lagunya")
    st.markdown(
        """
<div class='teks-tentang'>
TuneMatch adalah aplikasi web berbasis Python dan Streamlit yang merekomendasikan lagu berdasarkan lagu favorit
dan deskripsi suasana hati pengguna. Data lagu diambil dari Deezer API.
</div>
""",
        unsafe_allow_html=True,
    )

    _label("Fitur tahap 1")
    st.markdown(
        """
1. Input preferensi: deskripsi suasana, lagu favorit, dan jumlah rekomendasi.
2. Unggah daftar lagu favorit dari file CSV dengan validasi kolom dan pembersihan data.
3. Pencarian lagu dan artis melalui Deezer API, lengkap dengan sampul dan pratinjau 30 detik.
4. Rekomendasi Top-N lagu berdasarkan skor kemiripan.
"""
    )

    _label("Rumus skor kemiripan")
    st.markdown(
        "Skor = 0,5 x kemunculan pada daftar lagu mirip Deezer + 0,3 x kemiripan tag (Jaccard) + 0,2 x popularitas ternormalisasi."
    )

    _label("Struktur data dan algoritma")
    st.markdown(
        """
- **Dictionary**: cache data lagu dengan kunci "artis | judul" dan cache respons API.
- **Set**: menggabungkan kandidat dari beberapa sumber tanpa duplikat dan membuang lagu favorit.
- **List**: daftar favorit dan hasil rekomendasi.
- **Merge Sort**: mengurutkan kandidat berdasarkan skor kemiripan.
"""
    )

    _label("Kelompok GGGG")
    st.markdown(
        """
- Virjie Gracia Tumimomor (71251191) - Data dan API (Deezer)
- Natalia Grecia Putri (71251235) - Data dan API (Gemini, caching)
- Gian Evan Misire (71251222) - Algoritma dan struktur data
- Ocean Gabryel Wuru (71251219) - Antarmuka, visualisasi, dan laporan

Praktikum Algoritma dan Struktur Data, Fakultas Teknologi Informasi, Universitas Kristen Duta Wacana.
"""
    )


def main():
    _siapkan_state()
    st.markdown(CSS, unsafe_allow_html=True)
    _sidebar()
    if st.session_state.pesan:
        st.toast(st.session_state.pesan)
        st.session_state.pesan = None
    halaman = st.session_state.halaman
    if halaman == "Rekomendasi":
        halaman_rekomendasi()
    elif halaman == "Playlist & Dashboard":
        halaman_playlist()
    elif halaman == "Tentang":
        halaman_tentang()
    else:
        halaman_beranda()


main()
