"""Laporan PDF (fpdf2): sampul, preferensi & tag mood, tabel rekomendasi, penjelasan AI,
profil selera, minimal 2 grafik, dan nomor halaman.

Font: DejaVu Sans (dibundel di ``assets/fonts``) untuk Unicode. Untuk aksara CJK (Jepang/
Korea/Tionghoa) dicari font sistem sebagai *fallback*; karakter yang tetap tidak tersedia
diganti "?" agar PDF tidak rusak. Tanpa DejaVu -> font inti Helvetica + sanitasi latin-1.

Grafik: PNG Plotly via kaleido; bila kaleido/Chrome tidak tersedia, grafik batang digambar
langsung dengan primitif fpdf2 (tetap ≥2 grafik) dan diberi catatan.
"""
from __future__ import annotations

import io
import logging
import unicodedata
from pathlib import Path

from core.config import APP_NAME, APP_TAGLINE, COURSE_NAME, FONTS_DIR, TEAM_MEMBERS, TEAM_NAME
from reports import charts
from reports.context import ReportData

log = logging.getLogger("tunematch")

PAGE_W = 180  # lebar area tulis A4 (210 - 2×15 mm)
ACCENT = (37, 125, 224)
TEXT = (25, 25, 25)
MUTED = (102, 102, 102)
ZEBRA = (242, 246, 252)

CJK_FONT_CANDIDATES = [
    # Windows
    "C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/arialuni.ttf",
    # macOS
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf",
    # Linux
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf", "/usr/share/fonts/truetype/unfonts-core/UnDotum.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf", "/usr/share/fonts/truetype/arphic/uming.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]
LATIN1_REPLACEMENTS = {"—": "-", "–": "-", "“": '"', "”": '"', "‘": "'", "’": "'", "…": "...", "•": "-",
                       "×": "x", "≥": ">=", "≤": "<=", "→": "->"}


def _font_files() -> tuple[Path | None, Path | None, list[Path]]:
    regular = FONTS_DIR / "DejaVuSans.ttf"
    bold = FONTS_DIR / "DejaVuSans-Bold.ttf"
    extra = [p for p in FONTS_DIR.glob("extra/*.ttf")]
    for candidate in CJK_FONT_CANDIDATES:
        path = Path(candidate)
        if path.suffix.lower() == ".ttf" and path.exists():
            extra.append(path)
    return (regular if regular.exists() else None, bold if bold.exists() else None, extra)


def _coverage(paths: list[Path]) -> set[int] | None:
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return None
    covered: set[int] = set()
    for path in paths:
        try:
            covered |= set(TTFont(str(path), lazy=True).getBestCmap().keys())
        except Exception as exc:
            log.warning("Tidak bisa membaca font %s: %s", path, exc)
    return covered


class _Doc:
    """Pembungkus FPDF agar semua teks melewati sanitasi font."""

    def __init__(self) -> None:
        from fpdf import FPDF

        doc = self

        class _PDF(FPDF):
            def footer(self) -> None:  # nomor halaman
                self.set_y(-12)
                doc.font("", 8)
                self.set_text_color(*MUTED)
                self.cell(0, 6, doc.clean(f"{APP_NAME} - Halaman {self.page_no()}/{{nb}}"), align="C")

        self.pdf = _PDF(orientation="P", unit="mm", format="A4")
        self.pdf.set_margins(15, 15, 15)
        self.pdf.set_auto_page_break(auto=True, margin=18)
        self.pdf.set_title(f"{APP_NAME} - Laporan Rekomendasi")
        self.pdf.set_author(TEAM_NAME)
        self.family = "Helvetica"
        self.unicode = False
        self.covered: set[int] | None = None
        self.has_bold = True
        self._setup_fonts()

    def _setup_fonts(self) -> None:
        regular, bold, extra = _font_files()
        if not regular:
            log.warning("DejaVuSans.ttf tidak ditemukan; memakai Helvetica + sanitasi latin-1.")
            return
        try:
            self.pdf.add_font("DejaVu", "", str(regular))
            if bold:
                self.pdf.add_font("DejaVu", "B", str(bold))
            else:
                self.has_bold = False
            self.family, self.unicode = "DejaVu", True
        except Exception as exc:
            log.warning("Gagal memuat DejaVu: %s", exc)
            return
        loaded = [regular]
        fallback_names = []
        for index, path in enumerate(extra):
            name = f"Fallback{index}"
            try:
                self.pdf.add_font(name, "", str(path))
                fallback_names.append(name)
                loaded.append(path)
            except Exception as exc:
                log.warning("Font fallback %s dilewati: %s", path, exc)
        if fallback_names:
            try:
                self.pdf.set_fallback_fonts(fallback_names, exact_match=False)
            except TypeError:
                self.pdf.set_fallback_fonts(fallback_names)
            except AttributeError:
                loaded = [regular]
        self.covered = _coverage(loaded)

    # ---------------------------------------------------------------- teks --- #
    def clean(self, text) -> str:
        text = str(text if text is not None else "")
        if not self.unicode:
            for src, dst in LATIN1_REPLACEMENTS.items():
                text = text.replace(src, dst)
            return text.encode("latin-1", errors="replace").decode("latin-1")
        out = []
        for ch in text:
            if ch in "\n\t":
                out.append(ch)
            elif unicodedata.category(ch) in {"So", "Cs", "Co"} or 0xFE00 <= ord(ch) <= 0xFE0F:
                continue  # emoji & simbol dekoratif dibuang
            elif self.covered is None or ord(ch) in self.covered or ch == " ":
                out.append(ch)
            else:
                out.append("?")
        return "".join(out)

    def font(self, style: str = "", size: float = 10) -> None:
        if style == "B" and not self.has_bold:
            style = ""
        self.pdf.set_font(self.family, style, size)

    def fit(self, text: str, width: float) -> str:
        text = self.clean(text)
        ellipsis = "..."
        if self.pdf.get_string_width(text) <= width - 2:
            return text
        while text and self.pdf.get_string_width(text + ellipsis) > width - 2:
            text = text[:-1]
        return text + ellipsis

    def line(self, text: str, size: float = 10, style: str = "", h: float = 5.5,
             color: tuple = TEXT, align: str = "L") -> None:
        from fpdf.enums import XPos, YPos

        self.font(style, size)
        self.pdf.set_text_color(*color)
        self.pdf.multi_cell(0, h, self.clean(text), align=align, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def heading(self, text: str) -> None:
        self.ensure_space(20)
        self.pdf.ln(3)
        self.line(text, size=14, style="B", h=8, color=ACCENT)
        y = self.pdf.get_y()
        self.pdf.set_draw_color(*ACCENT)
        self.pdf.set_line_width(0.5)
        self.pdf.line(15, y, 15 + PAGE_W, y)
        self.pdf.ln(3)

    def ensure_space(self, needed: float) -> None:
        if self.pdf.get_y() + needed > self.pdf.page_break_trigger:
            self.pdf.add_page()

    def output(self) -> bytes:
        return bytes(self.pdf.output())


# ---------------------------------------------------------------- bagian --- #
def _cover(doc: _Doc, data: ReportData) -> None:
    pdf = doc.pdf
    pdf.add_page()
    pdf.set_fill_color(*ACCENT)
    pdf.rect(0, 0, 210, 70, style="F")
    pdf.set_y(24)
    doc.line(APP_NAME, size=34, style="B", h=14, color=(255, 255, 255), align="C")
    doc.line(APP_TAGLINE, size=13, h=7, color=(255, 255, 255), align="C")
    pdf.set_y(90)
    doc.line("Laporan Rekomendasi Lagu", size=20, style="B", h=10, align="C")
    doc.line(f"Dibuat: {data.generated_at:%d %B %Y, %H:%M}", size=11, h=7, color=MUTED, align="C")
    doc.line(f"Mode data: {data.mode_label}", size=11, h=7, color=MUTED, align="C")
    pdf.ln(14)
    doc.line(TEAM_NAME, size=13, style="B", h=7, align="C")
    doc.line(COURSE_NAME, size=10, h=6, color=MUTED, align="C")
    pdf.ln(4)
    for name, role in TEAM_MEMBERS:
        doc.line(f"{name} - {role}", size=10.5, h=6, align="C")


def _preferences(doc: _Doc, data: ReportData) -> None:
    doc.pdf.add_page()
    doc.heading("1. Preferensi & Tag Suasana")
    doc.line(f"Deskripsi suasana: {data.description or '(tidak diisi - berdasarkan lagu favorit)'}")
    mood = data.mood_tags or {}
    doc.line(f"Tag Last.fm: {', '.join(mood.get('lastfm_tags', [])) or '-'}")
    if mood.get("genres"):
        doc.line(f"Genre: {', '.join(mood['genres'])}")
    if mood.get("moods"):
        doc.line(f"Mood: {', '.join(mood['moods'])}")
    tempo = {"slow": "pelan", "medium": "sedang", "fast": "cepat"}.get(mood.get("tempo", ""), "-")
    doc.line(f"Tempo: {tempo}   |   Sumber analisis: {mood.get('source', '-')}")
    doc.pdf.ln(2)
    doc.line(f"Lagu favorit ({len(data.favorites)}):", style="B")
    for i, fav in enumerate(data.favorites, 1):
        tags = ", ".join(fav.get("tags", [])[:4])
        doc.line(f"{i}. {fav.get('title')} - {fav.get('artist')}" + (f"  [{tags}]" if tags else ""), size=9.5, h=5)
    meta = data.meta or {}
    if meta:
        doc.pdf.ln(2)
        doc.line(f"Proses: {meta.get('n_candidates', 0)} kandidat unik, {meta.get('n_enriched', 0)} diperkaya, "
                 f"{meta.get('api_calls', 0)} panggilan API, {meta.get('cache_hits', 0)} cache hit, "
                 f"waktu {meta.get('elapsed', 0)} detik.", size=9, color=MUTED)


def _table(doc: _Doc, data: ReportData) -> None:
    from fpdf.enums import XPos, YPos

    pdf = doc.pdf
    doc.heading("2. Tabel Rekomendasi")
    widths = [10, 62, 44, 48, 16]
    headers = ["No", "Judul", "Artis", "Genre / Tag", "Skor"]
    row_h = 7

    def header_row() -> None:
        doc.font("B", 9.5)
        pdf.set_fill_color(*ACCENT)
        pdf.set_text_color(255, 255, 255)
        for w, h in zip(widths, headers):
            pdf.cell(w, row_h, doc.clean(h), border=0, align="C", fill=True)
        pdf.ln(row_h)

    header_row()
    for i, song in enumerate(data.results, 1):
        if pdf.get_y() + row_h > pdf.page_break_trigger:
            pdf.add_page()
            header_row()
        doc.font("", 9)
        pdf.set_text_color(*TEXT)
        pdf.set_fill_color(*(ZEBRA if i % 2 == 0 else (255, 255, 255)))
        cells = [str(i), song.get("title", ""), song.get("artist", ""), ", ".join(song.get("tags", [])[:3]),
                 f"{float(song.get('score', 0)) * 100:.1f}%"]
        aligns = ["C", "L", "L", "L", "R"]
        for w, text, align in zip(widths, cells, aligns):
            pdf.cell(w, row_h, doc.fit(text, w), border=0, align=align, fill=True)
        pdf.ln(row_h)
    pdf.set_x(15)
    pdf.cell(0, 2, "", new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _explanations(doc: _Doc, data: ReportData) -> None:
    doc.heading("3. Penjelasan AI per Lagu")
    for i, song in enumerate(data.results, 1):
        doc.ensure_space(16)
        doc.line(f"{i}. {song.get('title')} - {song.get('artist')}  ({float(song.get('score', 0)) * 100:.0f}%)",
                 size=10, style="B", h=5.5)
        doc.line(song.get("reason") or "-", size=9.5, h=5, color=(60, 60, 60))
        doc.line(f"Komponen: kemiripan {float(song.get('s_similar', 0)) * 100:.0f}%, tag "
                 f"{float(song.get('s_tag', 0)) * 100:.0f}%, popularitas {float(song.get('s_pop', 0)) * 100:.0f}%",
                 size=8.5, h=4.5, color=MUTED)
        doc.pdf.ln(1.5)


def _summary(doc: _Doc, data: ReportData) -> None:
    doc.heading("4. Profil Selera")
    doc.line(data.summary or "Ringkasan belum dibuat.", size=10.5, h=6)
    if data.playlist:
        doc.pdf.ln(2)
        doc.line(f"Playlist ({len(data.playlist)} lagu):", style="B")
        for i, song in enumerate(data.playlist, 1):
            doc.line(f"{i}. {song.get('title')} - {song.get('artist')}", size=9.5, h=5)


def _native_bars(doc: _Doc, title: str, labels: list[str], values: list[float], suffix: str,
                 color: tuple) -> None:
    pdf = doc.pdf
    doc.ensure_space(14 + 7 * len(labels))
    doc.line(title, size=11, style="B", h=7)
    peak = max(values + [1])
    label_w, bar_max = 72, 88
    for label, value in zip(labels, values):
        y = pdf.get_y()
        doc.font("", 8.5)
        pdf.set_text_color(*TEXT)
        pdf.cell(label_w, 6, doc.fit(label, label_w))
        width = max(0.8, bar_max * value / peak)
        pdf.set_fill_color(*color)
        pdf.rect(15 + label_w, y + 1, width, 4, style="F")
        pdf.set_xy(15 + label_w + width + 2, y)
        pdf.cell(18, 6, doc.clean(f"{value:g}{suffix}"))
        pdf.set_xy(15, y + 6.5)
    pdf.ln(3)


def _charts(doc: _Doc, data: ReportData) -> None:
    doc.pdf.add_page()
    doc.heading("5. Grafik")
    figures = []
    try:
        figures = [charts.top_scores_bar(data.results), charts.tag_distribution_donut(data.results)]
    except Exception as exc:  # plotly tidak tersedia
        log.warning("Plotly tidak tersedia untuk PDF: %s", exc)
    images = [charts.fig_to_png(fig, width=900, height=520) for fig in figures]
    if images and all(images):
        for png in images:
            doc.ensure_space(105)
            doc.pdf.image(io.BytesIO(png), x=15, w=PAGE_W)
            doc.pdf.ln(4)
        return
    doc.line("Catatan: grafik Plotly tidak bisa diekspor (kaleido/Chrome tidak tersedia), "
             "sehingga grafik di bawah digambar langsung oleh fpdf2.", size=8.5, color=MUTED)
    doc.pdf.ln(2)
    labels, values = charts.top_scores_data(data.results, 10)
    _native_bars(doc, "Skor 10 rekomendasi teratas", labels, values, "%", ACCENT)
    labels, counts = charts.tag_distribution_data(data.results, 8)
    _native_bars(doc, "Distribusi tag (top 8 + lainnya)", labels, [float(c) for c in counts], "x", (244, 114, 48))


def build_pdf_report(data: ReportData) -> bytes:
    """Bangun laporan PDF dan kembalikan bytes-nya."""
    doc = _Doc()
    _cover(doc, data)
    _preferences(doc, data)
    _table(doc, data)
    _explanations(doc, data)
    _summary(doc, data)
    _charts(doc, data)
    return doc.output()
