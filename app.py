import html
import inspect
from collections import deque
from datetime import date

import pandas as pd
import streamlit as st

from core.search import cari_lagu, cocokkan_banyak
from core import hasil as hs, laporan as lp, pengaturan, playlist as pl, suasana
from ui import grafik as gf
from core.aturan_bawaan import DAFTAR_GENRE
from core.csv_lagu import MAKS_BARIS, CSVTidakValid, baca_csv
from ui.gaya import CSS
from core.rekomendasi import buat_rekomendasi
from core.era import teks_era
from services import deezer as dz

st.set_page_config(page_title="TuneMatch", layout="wide", initial_sidebar_state="expanded")

HALAMAN = ["Beranda", "Rekomendasi", "Playlist & Dashboard", "Atur Suasana", "Tentang"]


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
PENUH_UNDUH = _lebar_penuh(st.download_button)
PENUH_GRAFIK = _lebar_penuh(st.plotly_chart)
OPSI_GRAFIK = {"theme": None, "config": {"displayModeBar": False}}  # theme None: warna grafik tidak ditimpa tema Streamlit
OPSI_GRAFIK = {"theme": None, "config": {"displayModeBar": False}}  
MAKS_FAVORIT = 30
MAKS_TAMPIL_CARI = 8
OPSI_AUDIO = {"autoplay": True} if "autoplay" in _parameter(st.audio) else {}
OPSI_FORM = {"border": False} if "border" in _parameter(st.form) else {}


def e(teks):
    return html.escape(str(teks))


def _durasi(detik):
    try:
        detik = int(detik or 0)
    except (TypeError, ValueError):
        return "-"
    return f"{detik // 60}:{detik % 60:02d}" if detik > 0 else "-"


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
        "preview_cari": None,
        "csv_tanda": None,
        "pesan_csv": [],
        "pesan": None,
        "pesan_atur": None,
        "playlist": [],
        "riwayat_hapus": [],  # stack lagu yang dihapus dari playlist, untuk undo
        "antrean": deque(),  # queue antrean putar
        "riwayat_hapus": [],  
        "antrean": deque(),  
        "diputar": None,
        "saring_genre": hs.SEMUA_GENRE,
        "urut_hasil": hs.URUTAN[0],
        "cari_hasil": "",
    }
    for kunci, nilai in bawaan.items():
        if kunci not in st.session_state:
            st.session_state[kunci] = nilai
    # nilai widget disalin ulang supaya tidak hilang saat pindah halaman
    for kunci in ("mood_teks", "jumlah_rek", "saring_genre", "urut_hasil", "cari_hasil"):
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
    if len(st.session_state.favorit) >= MAKS_FAVORIT:
        st.session_state.pesan = f"Daftar favorit penuh (maksimal {MAKS_FAVORIT} lagu). Hapus beberapa lagu dulu."
        return
    st.session_state.favorit.append(lagu)
    st.session_state.pesan = f"Ditambahkan: {lagu['judul']} - {lagu['artis']}"


def _kosongkan_favorit():
    st.session_state.favorit = []


def _atur_preview_cari(id_lagu):
    st.session_state.preview_cari = None if st.session_state.get("preview_cari") == id_lagu else id_lagu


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
    penuh = False
    tidak_ketemu = []
    for (judul, artis), lagu in zip(pasangan, hasil):
        if lagu is None:
            tidak_ketemu.append(f"{judul} - {artis}")
            continue
        if lagu["kunci"] not in {f["kunci"] for f in st.session_state.favorit}:
            if len(st.session_state.favorit) >= MAKS_FAVORIT:
                penuh = True
                continue
            st.session_state.favorit.append(lagu)
            ditambah += 1
    if ditambah:
        pesan.insert(0, ("sukses", f"{ditambah} lagu dari CSV ditambahkan ke favorit."))
    elif not tidak_ketemu:
        pesan.insert(0, ("info", "Semua lagu di CSV sudah ada di daftar favorit."))
    if penuh:
        pesan.append(("peringatan", f"Daftar favorit penuh (maksimal {MAKS_FAVORIT} lagu), sebagian lagu CSV tidak ditambahkan."))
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
            hasil = buat_rekomendasi(favorit, tag, st.session_state.jumlah_rek, lapor, teks=teks)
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
    hasil["teks"] = teks
    st.session_state.hasil = hasil
    st.session_state.preview_id = None
    st.session_state.saring_genre = hs.SEMUA_GENRE
    st.session_state.urut_hasil = hs.URUTAN[0]
    st.session_state.cari_hasil = ""
    st.session_state.halaman = "Rekomendasi"
    st.rerun()


def _daftar_hasil_cari(hasil_cari):
    if not hasil_cari:
        return
    sudah = {f["kunci"] for f in st.session_state.favorit}
    for lagu in hasil_cari[:MAKS_TAMPIL_CARI]:
        with st.container(border=True):
            kolom_cover, kolom_isi, kolom_aksi = st.columns([0.9, 6, 1.6])
            with kolom_cover:
                if lagu.get("cover"):
                    st.image(lagu["cover"], width=56)
                else:
                    st.markdown("<div class='cover-kecil'></div>", unsafe_allow_html=True)
            with kolom_isi:
                album = f" &nbsp;|&nbsp; {e(lagu['album'])}" if lagu.get("album") else ""
                st.markdown(
                    f"<div class='judul-hasil'>{e(lagu['judul'])}</div>"
                    f"<div class='meta-kartu'>{e(lagu['artis'])}{album} &nbsp;|&nbsp; {_durasi(lagu.get('durasi'))}</div>",
                    unsafe_allow_html=True,
                )
            with kolom_aksi:
                ada = lagu["kunci"] in sudah
                st.button(
                    "Sudah ditambah" if ada else "Tambah",
                    key=f"tambah_{lagu['id']}",
                    on_click=_tambah_favorit,
                    args=(lagu,),
                    disabled=ada,
                    **PENUH_TOMBOL,
                )
                st.button("Dengar", key=f"dengar_{lagu['id']}", on_click=_atur_preview_cari, args=(lagu["id"],), **PENUH_TOMBOL)
        if st.session_state.get("preview_cari") == lagu["id"]:
            if lagu.get("preview"):
                st.audio(lagu["preview"], format="audio/mpeg", **OPSI_AUDIO)
            else:
                _kosong("Pratinjau 30 detik tidak tersedia untuk lagu ini.")
    if len(hasil_cari) > MAKS_TAMPIL_CARI:
        st.markdown(f"<div class='catatan'>Menampilkan {MAKS_TAMPIL_CARI} dari {len(hasil_cari)} hasil. Perjelas kata kunci untuk mempersempit.</div>", unsafe_allow_html=True)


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
    st.markdown(
        "<div class='catatan'>Ada kata yang belum terbaca dengan tepat? Ajari aplikasi di menu Atur Suasana.</div>",
        unsafe_allow_html=True,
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
        st.session_state.preview_cari = None
        st.session_state.galat_cari = pesan

    if st.session_state.galat_cari:
        st.warning(st.session_state.galat_cari)
        st.session_state.galat_cari = None

    _daftar_hasil_cari(st.session_state.hasil_cari)

    favorit = st.session_state.favorit
    if favorit:
        kolom_info, kolom_hapus = st.columns([5.3, 1.4])
        with kolom_info:
            st.markdown(f"<div class='catatan'>{len(favorit)} dari {MAKS_FAVORIT} lagu favorit. Klik lagu untuk menghapusnya.</div>", unsafe_allow_html=True)
        with kolom_hapus:
            st.button("Hapus semua", key="hapus_semua", on_click=_kosongkan_favorit, **PENUH_TOMBOL)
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
    st.markdown("<div class='catatan'>Kolom yang dikenali: judul/title/track name dan artis/artist/artist name(s). Format satu kolom \"Artis - Judul\" juga bisa. Maksimal " + str(MAKS_BARIS) + " baris.</div>", unsafe_allow_html=True)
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


def _tambah_playlist(lagu):
    if pl.tambah(st.session_state.playlist, lagu):
        st.session_state.pesan = f"Ditambahkan ke playlist: {lagu['judul']} - {lagu['artis']}"


def _hapus_playlist(kunci):
    lagu = pl.hapus(st.session_state.playlist, st.session_state.riwayat_hapus, kunci)
    if lagu:
        st.session_state.pesan = f"Dihapus dari playlist: {lagu['judul']}. Tekan Undo untuk mengembalikan."


def _undo_playlist():
    lagu = pl.undo(st.session_state.playlist, st.session_state.riwayat_hapus)
    if lagu:
        st.session_state.pesan = f"Dikembalikan ke playlist: {lagu['judul']}"


def _antre(lagu):
    pl.antre(st.session_state.antrean, lagu)
    st.session_state.pesan = f"Masuk antrean: {lagu['judul']}"


def _antre_semua():
    for lagu in st.session_state.playlist:
        pl.antre(st.session_state.antrean, lagu)


def _putar_berikutnya():
    st.session_state.diputar = pl.putar_berikutnya(st.session_state.antrean)


def _kosongkan_antrean():
    st.session_state.antrean.clear()


def _kartu_lagu(nomor, lagu, di_playlist):
    with st.container(border=True):
        kolom_cover, kolom_isi, kolom_tombol = st.columns([1.1, 6, 1.35])
        with kolom_cover:
            if lagu.get("cover"):
                st.image(lagu["cover"], width=100)
            else:
                st.markdown("<div class='cover-kosong'></div>", unsafe_allow_html=True)
        with kolom_isi:
            genre = ", ".join(g.lower() for g in lagu.get("genre") or []) or "-"
            isi_kotak = (
                f"<div class='label-ai'>Sumber rekomendasi:</div><div class='isi-ai'>Ditemukan dari {e(lagu.get('sumber') or '-')}.</div>"
                f"<div class='label-ai'>Alasan direkomendasikan:</div><div class='isi-ai'>{e(lagu.get('alasan_sistem') or '-')}</div>"
            )
            if lagu.get("alasan_ai"):
                isi_kotak += f"<div class='label-ai'>Kenapa cocok dengan suasanamu:</div><div class='isi-ai'>{e(lagu['alasan_ai'])}</div>"
            if lagu.get("latar_belakang"):
                isi_kotak += f"<div class='label-ai'>Latar belakang lagu:</div><div class='isi-ai'>{e(lagu['latar_belakang'])}</div>"
            if lagu.get("alasan_ai"):
                isi_kotak += "<div class='catatan-ai'>Dijelaskan oleh AI, bisa keliru.</div>"
            st.markdown(
                f"<div class='judul-kartu'>{nomor}. {e(lagu['judul'])} - {e(lagu['artis'])}</div>"
                f"<div class='meta-kartu'>Genre: {e(genre)} &nbsp;&nbsp;|&nbsp;&nbsp; Tahun: {e(lagu.get('tahun') or '-')} &nbsp;&nbsp;|&nbsp;&nbsp; Durasi: {_durasi(lagu.get('durasi'))} &nbsp;&nbsp;|&nbsp;&nbsp; Kemiripan: {int(lagu.get('kemiripan', 0))}%</div>"
                f"<div class='kotak-ai'>{isi_kotak}</div>",
                unsafe_allow_html=True,
            )
        with kolom_tombol:
            st.button("Preview", key=f"preview_{lagu['id']}", on_click=_atur_preview, args=(lagu["id"],), **PENUH_TOMBOL)
            st.button(
                "Di playlist" if di_playlist else "+ Playlist",
                key=f"playlist_{lagu['id']}",
                on_click=_tambah_playlist,
                args=(lagu,),
                disabled=di_playlist,
                **PENUH_TOMBOL,
            )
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
    st.button("Ubah preferensi", key="ubah_pref", on_click=_pindah, args=("Beranda",))
    bagian_tag = []
    if tag.get("mood"):
        bagian_tag.append("mood " + ", ".join(tag["mood"]))
    if tag.get("genre"):
        bagian_tag.append("genre " + ", ".join(g.lower() for g in tag["genre"]))
    if tag.get("tempo"):
        bagian_tag.append("tempo " + tag["tempo"])
    if teks_era(tag):
        bagian_tag.append(teks_era(tag) + (" (otomatis dari suasana)" if tag.get("era_otomatis") else ""))
    if hasil.get("bahasa") == "indonesia":
        bagian_tag.append("hanya lagu berbahasa Indonesia")
    elif hasil.get("bahasa") == "asing":
        bagian_tag.append("hanya lagu berbahasa asing")
    if bagian_tag:
        st.markdown(f"<div class='catatan'>Tag dari deskripsimu: {e(' | '.join(bagian_tag))}</div>", unsafe_allow_html=True)
    ringkasan = hasil.get("ringkasan_ai")
    if ringkasan:
        st.markdown(
            f"<div class='catatan'>Suasana menurut Gemini: {e(ringkasan['suasana'])}. Gemini menyarankan {ringkasan['saran']} lagu: "
            f"{ringkasan['tema_tidak_sesuai']} dibuang karena tema liriknya tidak sesuai, {ringkasan['tidak_ditemukan']} tidak ditemukan di Deezer.</div>",
            unsafe_allow_html=True,
        )
    if hasil.get("catatan_ai"):
        st.markdown(
            f"<div class='catatan'>Gemini tidak dipakai: {e(hasil['catatan_ai'])} Rekomendasi memakai cara lama.</div>",
            unsafe_allow_html=True,
        )
    if hasil.get("bahasa") and len(daftar) < int(hasil.get("jumlah_diminta") or 0):
        nama_bahasa = "Indonesia" if hasil["bahasa"] == "indonesia" else "asing"
        st.markdown(
            f"<div class='catatan'>Hanya {len(daftar)} lagu berbahasa {nama_bahasa} yang ditemukan di Deezer untuk permintaan ini.</div>",
            unsafe_allow_html=True,
        )
    st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)

    opsi_genre = [hs.SEMUA_GENRE] + hs.daftar_genre(daftar)
    _pastikan_pilihan("saring_genre", opsi_genre)
    kolom_genre, kolom_urut, kolom_cari = st.columns([1, 1, 1.4])
    with kolom_genre:
        st.selectbox("Genre", opsi_genre, key="saring_genre")
    with kolom_urut:
        st.selectbox("Urutkan", hs.URUTAN, key="urut_hasil")
    with kolom_cari:
        st.text_input("Cari judul di hasil (binary search)", key="cari_hasil", placeholder="ketik judul atau kata di judul...")
    tampil = hs.saring_genre(daftar, st.session_state.saring_genre)
    tampil = hs.urutkan(tampil, st.session_state.urut_hasil)
    tampil = hs.cari_judul(tampil, st.session_state.cari_hasil)
    if len(tampil) < len(daftar):
        st.markdown(f"<div class='catatan'>Menampilkan {len(tampil)} dari {len(daftar)} lagu.</div>", unsafe_allow_html=True)
    if not tampil:
        _kosong("Tidak ada lagu yang cocok dengan filter atau kata pencarian.")

    peringkat = {lagu["kunci"]: nomor for nomor, lagu in enumerate(daftar, 1)}
    di_playlist = {lagu["kunci"] for lagu in st.session_state.playlist}
    for lagu in tampil:
        _kartu_lagu(peringkat[lagu["kunci"]], lagu, lagu["kunci"] in di_playlist)


def _bagian_playlist():
    _label("Playlist Saya")
    playlist = st.session_state.playlist
    if not playlist:
        _kosong("Playlist masih kosong. Tambahkan lagu dari halaman Rekomendasi dengan tombol + Playlist.")
    for nomor, lagu in enumerate(playlist, 1):
        with st.container(border=True):
            kolom_teks, kolom_antre, kolom_hapus = st.columns([2.6, 1.5, 1.5])
            with kolom_teks:
                st.markdown(
                    f"<div class='judul-hasil'>{nomor}. {e(lagu['judul'])}</div><div class='meta-kartu'>{e(lagu['artis'])}</div>",
                    unsafe_allow_html=True,
                )
            with kolom_antre:
                st.button("Antre", key=f"antre_{lagu['id']}", on_click=_antre, args=(lagu,), help="Masukkan ke antrean putar", **PENUH_TOMBOL)
            with kolom_hapus:
                st.button("Hapus", key=f"hapus_pl_{lagu['id']}", on_click=_hapus_playlist, args=(lagu["kunci"],), **PENUH_TOMBOL)
    riwayat = st.session_state.riwayat_hapus
    kolom_undo, kolom_semua = st.columns(2)
    with kolom_undo:
        st.button(
            f"Undo ({len(riwayat)})" if riwayat else "Undo",
            key="undo_playlist",
            on_click=_undo_playlist,
            disabled=not riwayat,
            help="Kembalikan lagu yang terakhir dihapus (stack)",
            **PENUH_TOMBOL,
        )
    with kolom_semua:
        st.button("Antre semua", key="antre_semua", on_click=_antre_semua, disabled=not playlist, **PENUH_TOMBOL)


def _bagian_antrean():
    _label("Antrean Putar")
    diputar = st.session_state.diputar
    if diputar:
        st.markdown(f"<div class='catatan'>Sedang diputar: {e(diputar['judul'])} - {e(diputar['artis'])}</div>", unsafe_allow_html=True)
        if diputar.get("preview"):
            st.audio(diputar["preview"], format="audio/mpeg", **OPSI_AUDIO)
        else:
            _kosong("Pratinjau 30 detik tidak tersedia untuk lagu ini.")
    antrean = st.session_state.antrean
    if antrean:
        st.markdown(
            "".join(f"<div class='item-antrean'>{nomor}. {e(lagu['judul'])} - {e(lagu['artis'])}</div>" for nomor, lagu in enumerate(antrean, 1)),
            unsafe_allow_html=True,
        )
    else:
        _kosong("Antrean kosong. Tekan Antre pada lagu di playlist.")
    kolom_putar, kolom_kosong = st.columns(2)
    with kolom_putar:
        st.button("Putar berikutnya", key="putar_berikutnya", on_click=_putar_berikutnya, disabled=not antrean, **PENUH_TOMBOL)
    with kolom_kosong:
        st.button("Kosongkan antrean", key="kosongkan_antrean", on_click=_kosongkan_antrean, disabled=not antrean, **PENUH_TOMBOL)


def _bagian_dashboard():
    _label("Dashboard")
    hasil = st.session_state.hasil
    if not hasil or not hasil.get("lagu"):
        _kosong("Dashboard dan ekspor laporan muncul setelah ada hasil rekomendasi.")
        return
    daftar = hasil["lagu"]
    st.plotly_chart(gf.grafik_skor(daftar), key="grafik_skor", **PENUH_GRAFIK, **OPSI_GRAFIK)
    st.plotly_chart(gf.grafik_genre(daftar), key="grafik_genre", **PENUH_GRAFIK, **OPSI_GRAFIK)
    st.plotly_chart(gf.grafik_sebar(daftar), key="grafik_sebar", **PENUH_GRAFIK, **OPSI_GRAFIK)
    with st.expander("Lihat data grafik dalam tabel"):
        st.dataframe(pd.DataFrame(lp.tabel_lagu(daftar)), hide_index=True)

    _label("Profil selera musik")
    st.markdown(
        "<div class='kotak-ai'>" + "".join(f"<div class='isi-ai'><b>{e(label)}:</b> {e(isi)}</div>" for label, isi in hs.ringkasan(hasil)) + "</div>",
        unsafe_allow_html=True,
    )

    _label("Ekspor laporan")
    nama_berkas = f"laporan_tunematch_{date.today():%Y%m%d}"
    kolom_pdf, kolom_excel = st.columns(2)
    with kolom_pdf:
        st.download_button("Ekspor PDF", data=lp.buat_pdf(hasil), file_name=nama_berkas + ".pdf", mime="application/pdf", key="unduh_pdf", **PENUH_UNDUH)
    with kolom_excel:
        st.download_button(
            "Ekspor Excel",
            data=lp.buat_excel(hasil),
            file_name=nama_berkas + ".xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="unduh_excel",
            **PENUH_UNDUH,
        )


def halaman_playlist():
    _judul("Playlist & Dashboard")
    kolom_kiri, kolom_kanan = st.columns([1, 1.1], gap="large")
    with kolom_kiri:
        _bagian_playlist()
        _bagian_antrean()
    with kolom_kanan:
        _bagian_dashboard()


def _atur_pesan(jenis, teks):
    st.session_state.pesan_atur = (jenis, teks)


def _jalankan_atur(fungsi, *argumen, sukses):
    try:
        fungsi(*argumen)
    except pengaturan.PengaturanTidakValid as galat:
        _atur_pesan("galat", str(galat))
        return False
    suasana.muat_ulang()
    _atur_pesan("ok", sukses)
    return True


def _teks_catatan_bentrok(kata, kunci):
    pemilik = [k for k in pengaturan.pemilik_kata(kata) if k != kunci]
    return f" Catatan: kata ini juga dipakai di {', '.join(pemilik)}." if pemilik else ""


def _cb_tambah_kata():
    kunci = st.session_state.get("atur_kunci")
    kata = st.session_state.get("atur_kata", "")
    catatan = _teks_catatan_bentrok(kata, kunci)
    if _jalankan_atur(pengaturan.tambah_kata_pemicu, kunci, kata, sukses=f"Kata ditambahkan ke \"{kunci}\".{catatan}"):
        st.session_state.atur_kata = ""


def _cb_tambah_dari_uji(kata):
    kunci = st.session_state.get("uji_kunci")
    catatan = _teks_catatan_bentrok(kata, kunci)
    _jalankan_atur(pengaturan.tambah_kata_pemicu, kunci, kata, sukses=f"\"{kata}\" ditambahkan ke \"{kunci}\".{catatan}")


def _cb_hapus_kata():
    kunci = st.session_state.get("atur_kunci")
    terpilih = list(st.session_state.get("atur_hapus") or [])
    if not terpilih:
        _atur_pesan("galat", "Pilih dulu kata yang ingin dihapus.")
        return
    def hapus_semua():
        for kata in terpilih:
            pengaturan.hapus_kata_pemicu(kunci, kata)
    if _jalankan_atur(hapus_semua, sukses=f"{len(terpilih)} kata dihapus dari \"{kunci}\"."):
        st.session_state.atur_hapus = []


def _cb_buat_baru():
    ambil = st.session_state.get
    kata = [b for b in str(ambil("baru_kata", "")).replace("\n", ",").replace(";", ",").split(",")]
    kueri = [b for b in str(ambil("baru_kueri", "")).replace("\n", ",").replace(";", ",").split(",")]
    mood = [b for b in str(ambil("baru_mood", "")).replace("\n", ",").replace(";", ",").split(",")]
    def buat():
        pengaturan.buat_suasana_baru(
            ambil("baru_nama", ""), pengaturan._daftar_kata(kata), list(ambil("baru_genre") or []),
            pengaturan._daftar_kata(mood), ambil("baru_tempo", "sedang"), pengaturan._daftar_kata(kueri),
        )
    if _jalankan_atur(buat, sukses=f"Suasana \"{ambil('baru_nama', '')}\" dibuat."):
        for kunci in ("baru_nama", "baru_kata", "baru_mood", "baru_kueri"):
            st.session_state[kunci] = ""
        st.session_state.baru_genre = []


def _cb_reset(kunci):
    if _jalankan_atur(pengaturan.hapus_pengaturan, kunci, sukses=f"Pengaturan \"{kunci}\" dikembalikan ke bawaan."):
        daftar = pengaturan.semua_kunci()
        for kunci_state in ("atur_kunci", "uji_kunci"):
            if st.session_state.get(kunci_state) not in daftar:
                st.session_state[kunci_state] = daftar[0]
        st.session_state.atur_hapus = []


def _pastikan_pilihan(kunci_state, daftar):
    if st.session_state.get(kunci_state) not in daftar:
        st.session_state[kunci_state] = daftar[0]


def halaman_atur_suasana():
    _judul("Atur Suasana", "Ajari TuneMatch memahami kata-katamu sendiri")
    for peringatan in suasana.PERINGATAN_KONFIG:
        st.warning(peringatan)
    if st.session_state.pesan_atur:
        jenis, teks = st.session_state.pesan_atur
        (st.success if jenis == "ok" else st.error)(teks)
        st.session_state.pesan_atur = None

    daftar = pengaturan.semua_kunci()
    _pastikan_pilihan("atur_kunci", daftar)
    _pastikan_pilihan("uji_kunci", daftar)
    tab_uji, tab_kata, tab_baru, tab_saya = st.tabs(["Uji teks", "Kata pemicu", "Suasana baru", "Perubahan saya"])

    with tab_uji:
        _label("Cek bagaimana aplikasi membaca kalimatmu")
        st.text_input("Kalimat uji", key="uji_teks", placeholder="contoh: lagi nyesek banget gara-gara mantan", label_visibility="collapsed")
        teks_uji = str(st.session_state.get("uji_teks") or "").strip()
        if not teks_uji:
            _kosong("Ketik kalimat yang tadi tidak terbaca dengan baik, lalu lihat hasilnya di sini.")
        else:
            hasil = suasana.diagnosa(teks_uji)
            tag = hasil["tag"]
            if hasil["cocok"]:
                for item in hasil["cocok"]:
                    st.markdown(
                        f"- Kata **{e(item['kata'])}** terbaca sebagai suasana **{e(item['kunci'])}** "
                        f"(genre {e(', '.join(item['genre']) or '-')}, tempo {e(item['tempo'])})"
                    )
            else:
                st.warning("Tidak ada suasana yang cocok. Kalimat ini hanya dipakai sebagai kata kunci pencarian playlist.")
            for kunci in hasil["ditolak"]:
                st.markdown(f"- Suasana **{e(kunci)}** disebut tetapi dinegasikan (misalnya \"jangan\", \"tidak\"), jadi diabaikan.")
            ringkas = [
                f"Genre: {', '.join(tag['genre']) or '-'}",
                f"Mood: {', '.join(tag['mood']) or '-'}",
                f"Tempo: {tag['tempo'] or '-'}",
                f"Kata kunci playlist: {', '.join(tag['kata_kunci']) or '-'}",
                f"Era: {teks_era(tag) or '-'}",
                f"Bahasa: {tag['bahasa'] or 'bebas'}",
            ]
            st.markdown("<div class='catatan'>" + " &nbsp;|&nbsp; ".join(e(r) for r in ringkas) + "</div>", unsafe_allow_html=True)
            if hasil["tidak_dikenali"]:
                _label("Kata yang belum dikenali")
                st.markdown("<div class='catatan'>Pilih suasana tujuan, lalu klik kata yang ingin diajarkan.</div>", unsafe_allow_html=True)
                st.selectbox("Masukkan ke suasana", daftar, key="uji_kunci")
                kolom = st.columns(min(len(hasil["tidak_dikenali"]), 5))
                for i, kata in enumerate(hasil["tidak_dikenali"][:10]):
                    with kolom[i % len(kolom)]:
                        st.button(f"+ {kata}", key=f"uji_tambah_{i}_{kata}", on_click=_cb_tambah_dari_uji, args=(kata,), **PENUH_TOMBOL)

    with tab_kata:
        _label("Pilih suasana")
        st.selectbox("Suasana", daftar, key="atur_kunci", label_visibility="collapsed")
        kunci = st.session_state.atur_kunci
        efektif = pengaturan.aturan_efektif(kunci) or {"kata": [], "genre": [], "mood": [], "tempo": "-", "kueri": []}
        st.markdown(
            f"<div class='catatan'>Genre: {e(', '.join(efektif['genre']) or '-')} &nbsp;|&nbsp; Tempo: {e(efektif['tempo'])} "
            f"&nbsp;|&nbsp; {len(efektif['kata'])} kata pemicu</div>",
            unsafe_allow_html=True,
        )
        st.markdown(e(", ".join(efektif["kata"]) or "(belum ada kata pemicu)"))
        _label("Tambah kata pemicu")
        st.text_input("Kata baru", key="atur_kata", placeholder="contoh: nyesek", label_visibility="collapsed")
        st.button("Tambah kata", key="atur_tambah", on_click=_cb_tambah_kata, **PENUH_TOMBOL)
        _label("Hapus kata yang salah menangkap")
        st.multiselect("Kata yang dihapus", efektif["kata"], key="atur_hapus", label_visibility="collapsed", placeholder="Pilih kata yang ingin dihapus")
        st.button("Hapus kata terpilih", key="atur_hapus_tombol", on_click=_cb_hapus_kata, **PENUH_TOMBOL)

    with tab_baru:
        _label("Buat suasana atau aktivitas baru")
        st.text_input("Nama suasana", key="baru_nama", placeholder="contoh: lagu begadang (dipakai juga sebagai kata kunci playlist)")
        st.text_input("Kata pemicu (pisahkan dengan koma)", key="baru_kata", placeholder="begadang, ngelembur, lembur malam")
        st.multiselect("Genre", DAFTAR_GENRE, key="baru_genre", placeholder="Pilih satu atau lebih genre")
        st.text_input("Mood (opsional, pisahkan dengan koma)", key="baru_mood", placeholder="fokus, sendu")
        st.selectbox("Tempo", list(pengaturan.TEMPO_VALID), index=1, key="baru_tempo")
        st.text_input("Query playlist tambahan (opsional, pisahkan dengan koma)", key="baru_kueri", placeholder="late night songs, night owl")
        st.button("Simpan suasana baru", key="baru_simpan", on_click=_cb_buat_baru, **PENUH_TOMBOL)

    with tab_saya:
        _label("Perubahan yang sudah kamu buat")
        ringkasan = pengaturan.ringkasan_kustom()
        if not ringkasan:
            _kosong("Belum ada perubahan. Semua suasana masih memakai aturan bawaan.")
        for i, item in enumerate(ringkasan):
            with st.container(border=True):
                kolom_isi, kolom_aksi = st.columns([5, 1.6])
                with kolom_isi:
                    jenis = "Diubah" if item["bawaan"] else "Buatan sendiri"
                    st.markdown(f"<div class='judul-hasil'>{e(item['kunci'])}</div><div class='meta-kartu'>{jenis}</div>", unsafe_allow_html=True)
                    if item["tambahan"]:
                        st.markdown(f"<div class='catatan'>Kata ditambah: {e(', '.join(item['tambahan']))}</div>", unsafe_allow_html=True)
                    if item["dihapus"]:
                        st.markdown(f"<div class='catatan'>Kata dihapus: {e(', '.join(item['dihapus']))}</div>", unsafe_allow_html=True)
                with kolom_aksi:
                    st.button("Kembalikan" if item["bawaan"] else "Hapus", key=f"reset_{i}", on_click=_cb_reset, args=(item["kunci"],), **PENUH_TOMBOL)
        st.markdown(
            "<div class='catatan'>Pengaturan tersimpan di config/suasana_kustom.json dan berlaku untuk semua pengguna aplikasi ini.</div>",
            unsafe_allow_html=True,
        )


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

    _label("Fitur")
    st.markdown(
        """
1. Input preferensi: deskripsi suasana, lagu favorit, dan jumlah rekomendasi.
2. Unggah daftar lagu favorit dari file CSV dengan validasi kolom dan pembersihan data.
3. Pencarian lagu dan artis melalui Deezer API, lengkap dengan sampul dan pratinjau 30 detik.
4. Rekomendasi Top-N lagu berdasarkan skor kemiripan.
5. Gemini memilih lagu dari deskripsi suasana berdasarkan tema lirik dan judul, lengkap dengan alasan dan latar belakang lagu.
6. Filter hasil berdasarkan genre, urutkan berdasarkan skor, popularitas, atau judul, dan cari judul dengan binary search.
7. Playlist dengan hapus dan undo, serta antrean putar.
8. Dashboard tiga grafik (batang, donat, sebar) dan ekspor laporan PDF dan Excel.
9. Menu Atur Suasana untuk mengajari aplikasi kata-kata baru tanpa mengubah kode.
"""
    )

    _label("Rumus skor kemiripan")
    st.markdown(
        "Skor = 0,5 x kemunculan pada daftar lagu mirip Deezer + 0,3 x kemiripan tag (Jaccard) + 0,2 x popularitas ternormalisasi."
    )
    st.markdown(
        "Jika deskripsi suasana menyiratkan era (misalnya suasana senang atau semangat otomatis condong ke lagu baru, "
        "atau kata seperti \"lagu lama\", \"nostalgia\", \"90an\"), bobotnya menjadi "
        "0,4 x kemunculan + 0,2 x tag + 0,1 x popularitas + 0,3 x kecocokan tahun rilis."
    )
    st.markdown(
        "Jika Gemini dipakai, nilai kemunculan diganti urutan pilihan Gemini (pilihan teratas bernilai 1, makin ke bawah sampai 0,5), "
        "sedangkan lagu cadangan maksimal 0,5. "
        "Lagu pilihan Gemini yang ditemukan di Deezer selalu diurutkan di atas lagu cadangan dari playlist Deezer. "
        "Jika Gemini gagal atau API key belum diisi, aplikasi otomatis memakai cara lama."
    )

    _label("Struktur data dan algoritma")
    st.markdown(
        """
- **Dictionary**: cache data lagu dengan kunci "artis | judul" dan cache respons API.
- **Set**: menggabungkan kandidat dari beberapa sumber tanpa duplikat dan membuang lagu favorit.
- **List**: daftar favorit, hasil rekomendasi, dan playlist.
- **Stack (LIFO)**: lagu yang dihapus dari playlist didorong ke stack; Undo mengambil yang teratas.
- **Queue (FIFO)**: antrean putar dengan collections.deque; lagu yang pertama masuk diputar lebih dulu.
- **Merge Sort**: mengurutkan kandidat berdasarkan skor kemiripan, serta mengurutkan hasil berdasarkan skor, popularitas, atau judul.
- **Binary Search**: judul hasil diurutkan, lalu dicari dengan binary search (bisa dari kata mana pun di judul).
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
    elif halaman == "Atur Suasana":
        halaman_atur_suasana()
    elif halaman == "Tentang":
        halaman_tentang()
    else:
        halaman_beranda()


main()
