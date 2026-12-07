"""Tes fitur 8 dan halaman Streamlit: grafik dashboard, ekspor PDF dan Excel, serta alur halaman."""
import importlib
import io
import re
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
if str(AKAR) not in sys.path:
    sys.path.insert(0, str(AKAR))

lp = importlib.import_module("core.laporan")
gf = importlib.import_module("ui.grafik")
buat_kunci = importlib.import_module("core.cache").buat_kunci


def _lagu(id_lagu, judul, artis, genre=("Pop",), skor=0.5, popularitas=100, **lain):
    return dict(
        id=id_lagu, judul=judul, artis=artis, genre=list(genre), skor=skor, kemiripan=int(skor * 100),
        popularitas=popularitas, nilai_pop=popularitas / 1000, kunci=buat_kunci(artis, judul), preview="", cover="", **lain,
    )


DAFTAR = [
    _lagu(1, "Mengejar Matahari", "Ari Lasso", ("Pop",), 0.8, 300, urutan_ai=1, tahun=2004, alasan_ai="Tentang berjuang."),
    _lagu(2, "Hidup Adalah Perjuangan", "Dewa 19", ("Rock",), 0.6, 900, urutan_ai=2, tahun=2005),
    _lagu(3, "Menunggu Pagi", "Peterpan", ("Pop", "Rock"), 0.7, 500, tahun=2003),
    _lagu(4, "Live Is Life", "Opus", ("Pop",), 0.4, 1000, tahun=1985),
]
HASIL = {
    "lagu": DAFTAR, "tag": {"mood": ["semangat"]}, "teks": "aku lagi pengen semangat kerjakan tugas",
    "favorit_bergenre": [_lagu(9, "Sisa Rasa", "Mahalini")], "ringkasan_ai": {"suasana": "semangat", "saran": 6, "tema_tidak_sesuai": 1, "tidak_ditemukan": 3},
}


def test_ekspor_excel():
    from openpyxl import load_workbook

    aneh = dict(DAFTAR[3], judul="=HYPERLINK(\"x\")", kunci="aneh")
    buku = load_workbook(io.BytesIO(lp.buat_excel(dict(HASIL, lagu=DAFTAR + [aneh]))))
    assert buku.sheetnames == ["Ringkasan", "Rekomendasi", "Profil genre"]
    lembar = buku["Rekomendasi"]
    assert lembar["B2"].value == "Mengejar Matahari" and lembar["J2"].value == "Tentang berjuang."
    assert lembar["B6"].data_type == "s" and not str(lembar["B6"].value).startswith("=")
    assert lp.buat_excel({"lagu": []})


def test_ekspor_pdf_tahan_huruf_non_latin():
    korea = dict(DAFTAR[0], judul="봄날 “Spring Day” – BTS", kunci="korea")
    data = lp.buat_pdf(dict(HASIL, lagu=[korea] + DAFTAR * 8))
    halaman = re.search(rb"/Count (\d+)", data)
    assert data.startswith(b"%PDF") and halaman and int(halaman.group(1)) >= 2
    assert lp.buat_pdf({"lagu": []}).startswith(b"%PDF")


def test_grafik():
    assert len(gf.grafik_skor(DAFTAR).data[0].x) == 4
    donat = gf.grafik_genre([_lagu(i, f"L{i}", "A", (f"g{i}",)) for i in range(8)])
    assert list(donat.data[0].labels)[-1] == "lainnya" and len(donat.data[0].labels) == gf.MAKS_IRISAN + 1
    assert [t.name for t in gf.grafik_sebar(DAFTAR).data] == ["Pilihan Gemini", "Lagu lain"]
    assert len(gf.grafik_sebar(DAFTAR[2:]).data) == 1


def _app(halaman):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(AKAR / "app.py"), default_timeout=60)
    at.run()
    at.session_state["hasil"] = dict(HASIL)
    at.session_state["halaman"] = halaman
    return at


def test_halaman_rekomendasi_filter_cari_dan_tambah_playlist():
    at = _app("Rekomendasi")
    at.run()
    assert not at.exception
    at.text_input(key="cari_hasil").input("matahari").run()
    judul = [m.value for m in at.markdown if m.value.startswith("<div class='judul-kartu'>")]
    assert len(judul) == 1 and "1. Mengejar Matahari" in judul[0]
    at.text_input(key="cari_hasil").input("").run()
    at.selectbox(key="saring_genre").select("rock").run()
    assert len([m for m in at.markdown if m.value.startswith("<div class='judul-kartu'>")]) == 2
    at.button(key="playlist_2").click().run()
    assert [l["id"] for l in at.session_state["playlist"]] == [2]
    assert at.button(key="playlist_2").disabled


def test_halaman_playlist_undo_antrean_dan_dashboard():
    at = _app("Playlist & Dashboard")
    at.session_state["playlist"] = list(DAFTAR[:3])
    at.run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 3
    assert {b.label for b in at.get("download_button")} == {"Ekspor PDF", "Ekspor Excel"}
    at.button(key="hapus_pl_1").click().run()
    assert [l["id"] for l in at.session_state["playlist"]] == [2, 3] and len(at.session_state["riwayat_hapus"]) == 1
    at.button(key="undo_playlist").click().run()
    assert [l["id"] for l in at.session_state["playlist"]] == [1, 2, 3]
    at.button(key="antre_3").click().run()
    at.button(key="antre_1").click().run()
    at.button(key="putar_berikutnya").click().run()
    assert at.session_state["diputar"]["id"] == 3 and [l["id"] for l in at.session_state["antrean"]] == [1]
    assert not at.exception


def test_dashboard_kosong_tanpa_hasil():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(AKAR / "app.py"), default_timeout=60)
    at.run()
    at.session_state["halaman"] = "Playlist & Dashboard"
    at.run()
    assert not at.exception and not at.get("plotly_chart")


if __name__ == "__main__":
    daftar = [(nama, fungsi) for nama, fungsi in sorted(globals().items()) if nama.startswith("test_") and callable(fungsi)]
    gagal = 0
    for nama, fungsi in daftar:
        try:
            fungsi()
            print(f"OK     {nama}")
        except Exception as galat:
            gagal += 1
            print(f"GAGAL  {nama}: {galat!r}")
    print(f"{len(daftar) - gagal} dari {len(daftar)} tes lulus.")
    raise SystemExit(1 if gagal else 0)
