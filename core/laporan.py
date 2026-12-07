"""Ekspor laporan hasil rekomendasi ke Excel (openpyxl) dan PDF (fpdf2)."""
import io
from datetime import date

import pandas as pd
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from openpyxl.utils import get_column_letter

from .hasil import hitung_genre, ringkasan

MAKS_GRAFIK = 10
MAKS_GENRE_PDF = 8
LEBAR_KOLOM_MAKS = 60
WARNA_BATANG = (37, 125, 224)
WARNA_TEKS = (38, 38, 38)
GANTI = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "..."})


def tabel_lagu(daftar):
    return [
        {
            "No": i,
            "Judul": lagu["judul"],
            "Artis": lagu["artis"],
            "Genre": ", ".join(g.lower() for g in lagu.get("genre") or []),
            "Tahun": lagu.get("tahun") or "",
            "Kemiripan (%)": int(lagu.get("kemiripan", 0)),
            "Popularitas Deezer": lagu.get("popularitas", 0),
            "Sumber": lagu.get("sumber") or "",
            "Alasan sistem": lagu.get("alasan_sistem") or "",
            "Penjelasan AI": lagu.get("alasan_ai") or "",
            "Latar belakang": lagu.get("latar_belakang") or "",
        }
        for i, lagu in enumerate(daftar, 1)
    ]


def _aman_excel(nilai):
    # teks dari Deezer atau Gemini yang diawali "=" akan dibaca Excel sebagai rumus
    return " " + nilai if isinstance(nilai, str) and nilai.startswith("=") else nilai


def buat_excel(hasil):
    daftar = hasil.get("lagu") or []
    lembar = {
        "Ringkasan": pd.DataFrame(ringkasan(hasil), columns=["Keterangan", "Isi"]),
        "Rekomendasi": pd.DataFrame(tabel_lagu(daftar)),
        "Profil genre": pd.DataFrame(hitung_genre(daftar), columns=["Genre", "Jumlah lagu"]),
    }
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as penulis:
        for nama, tabel in lembar.items():
            tabel = tabel.apply(lambda kolom: kolom.map(_aman_excel))
            tabel.to_excel(penulis, sheet_name=nama, index=False)
            for i, kolom in enumerate(tabel.columns, 1):
                panjang = max([len(str(kolom))] + [len(str(v)) for v in tabel[kolom]])
                penulis.sheets[nama].column_dimensions[get_column_letter(i)].width = min(panjang + 2, LEBAR_KOLOM_MAKS)
    return buffer.getvalue()


def _teks(nilai):
    # shortcut: font bawaan FPDF hanya latin-1, huruf lain (misalnya Korea atau Jepang) jadi "?"; daftarkan font TTF Unicode bila sering muncul
    return str(nilai).translate(GANTI).encode("latin-1", "replace").decode("latin-1")


def _tulis(pdf, teks, ukuran=10, gaya="", tinggi=5):
    pdf.set_font("Helvetica", gaya, ukuran)
    pdf.multi_cell(0, tinggi, _teks(teks), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _judul_bagian(pdf, teks):
    pdf.ln(3)
    _tulis(pdf, teks, 13, "B", 8)


def _potong(pdf, teks, lebar):
    teks = _teks(teks)
    if pdf.get_string_width(teks) <= lebar:
        return teks
    while teks and pdf.get_string_width(teks + "...") > lebar:
        teks = teks[:-1]
    return teks + "..."


def _grafik_batang(pdf, baris, satuan, maks=None):
    """Grafik batang horizontal yang digambar langsung dengan persegi FPDF. `baris` berisi (label, nilai)."""
    lebar_label, lebar_angka, tinggi = 70, 18, 6
    lebar_maks = pdf.epw - lebar_label - lebar_angka
    maks = maks or max([nilai for _, nilai in baris] + [1])
    if pdf.will_page_break(tinggi * len(baris)):
        pdf.add_page()
    pdf.set_font("Helvetica", "", 9)
    pdf.set_fill_color(*WARNA_BATANG)
    for label, nilai in baris:
        x, y = pdf.l_margin, pdf.get_y()
        pdf.set_xy(x, y)
        pdf.cell(lebar_label, tinggi, _potong(pdf, label, lebar_label - 2))
        lebar = max(lebar_maks * min(nilai, maks) / maks, 0.5)
        pdf.rect(x + lebar_label, y + 1, lebar, tinggi - 2, style="F")
        pdf.set_xy(x + lebar_label + lebar + 2, y)
        pdf.cell(lebar_angka, tinggi, f"{nilai}{satuan}")
        pdf.set_xy(x, y + tinggi)


def buat_pdf(hasil):
    daftar = hasil.get("lagu") or []
    pdf = FPDF(format="A4")
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_text_color(*WARNA_TEKS)
    _tulis(pdf, "Laporan Rekomendasi TuneMatch", 18, "B", 9)
    _tulis(pdf, f"Dibuat {date.today():%d-%m-%Y}", 9)

    _judul_bagian(pdf, "Ringkasan preferensi dan profil selera")
    for label, isi in ringkasan(hasil):
        _tulis(pdf, f"{label}: {isi}")

    _judul_bagian(pdf, f"Skor kemiripan {min(len(daftar), MAKS_GRAFIK)} lagu teratas")
    _grafik_batang(pdf, [(f"{i}. {lagu['judul']}", int(lagu.get("kemiripan", 0))) for i, lagu in enumerate(daftar[:MAKS_GRAFIK], 1)], "%", 100)

    _judul_bagian(pdf, "Distribusi genre")
    _grafik_batang(pdf, hitung_genre(daftar)[:MAKS_GENRE_PDF], " lagu")

    _judul_bagian(pdf, "Daftar lagu rekomendasi")
    _tulis(pdf, "Penjelasan AI dan latar belakang lagu dibuat oleh Gemini dan bisa keliru.", 8, "I")
    for baris in tabel_lagu(daftar):
        if pdf.will_page_break(22):
            pdf.add_page()
        pdf.ln(2)
        _tulis(pdf, f"{baris['No']}. {baris['Judul']} - {baris['Artis']}", 11, "B", 6)
        _tulis(pdf, f"Genre: {baris['Genre'] or '-'} | Tahun: {baris['Tahun'] or '-'} | Kemiripan: {baris['Kemiripan (%)']}% | Sumber: {baris['Sumber'] or '-'}", 9)
        _tulis(pdf, f"Alasan: {baris['Alasan sistem'] or '-'}", 9)
        if baris["Penjelasan AI"]:
            _tulis(pdf, f"Penjelasan AI: {baris['Penjelasan AI']}", 9)
        if baris["Latar belakang"]:
            _tulis(pdf, f"Latar belakang: {baris['Latar belakang']}", 9)
    return bytes(pdf.output())
