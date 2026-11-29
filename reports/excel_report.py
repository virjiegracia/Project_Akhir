"""Laporan Excel (openpyxl): sheet Ringkasan, Rekomendasi, Favorit, Playlist.

Header tebal berwarna, freeze pane, lebar kolom otomatis, format persen & ribuan.
"""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.config import APP_NAME, APP_TAGLINE, TEAM_NAME
from reports.context import ReportData

HEADER_FILL = PatternFill("solid", fgColor="257DE0")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14, color="257DE0")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(bottom=THIN)
PERCENT = "0.0%"
THOUSANDS = "#,##0"
_ILLEGAL = {chr(c) for c in range(32) if chr(c) not in "\t\n\r"}


def _safe(value):
    """Buang karakter kontrol yang ditolak openpyxl."""
    if isinstance(value, str):
        return "".join(ch for ch in value if ch not in _ILLEGAL)
    return value


def _write_table(ws, headers: list[str], rows: list[list], percent_cols: tuple[str, ...] = (),
                 thousands_cols: tuple[str, ...] = (), wrap_cols: tuple[str, ...] = (), start_row: int = 1) -> None:
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for r, row in enumerate(rows, start_row + 1):
        for c, value in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=_safe(value))
            cell.border = BORDER
            header = headers[c - 1]
            if header in percent_cols:
                cell.number_format = PERCENT
            elif header in thousands_cols:
                cell.number_format = THOUSANDS
            if header in wrap_cols:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                cell.alignment = Alignment(vertical="top")
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    _auto_width(ws, wrap_cols=[headers.index(h) + 1 for h in wrap_cols if h in headers])


def _auto_width(ws, wrap_cols: list[int] | None = None, max_width: int = 60) -> None:
    wrap_cols = wrap_cols or []
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None:
                continue
            text = str(cell.value)
            if isinstance(cell.value, float) and cell.number_format == PERCENT:
                text = "100.0%"
            longest = max(len(line) for line in text.split("\n")) if text else 0
            widths[cell.column] = max(widths.get(cell.column, 0), longest)
    for col, width in widths.items():
        limit = 70 if col in wrap_cols else max_width
        ws.column_dimensions[get_column_letter(col)].width = min(limit, max(8, width + 2))


def build_excel_report(data: ReportData) -> bytes:
    """Bangun workbook Excel dan kembalikan bytes-nya."""
    wb = Workbook()
    meta = data.meta or {}
    mood = data.mood_tags or {}

    # --- Ringkasan -------------------------------------------------------
    ws = wb.active
    ws.title = "Ringkasan"
    ws["A1"] = f"{APP_NAME} - Laporan Rekomendasi"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = APP_TAGLINE
    ws["A2"].font = Font(italic=True, color="666666")
    avg_score = (sum(float(s.get("score", 0)) for s in data.results) / len(data.results)) if data.results else 0
    rows = [
        ["Kelompok", TEAM_NAME],
        ["Tanggal laporan", data.generated_at.strftime("%d-%m-%Y %H:%M")],
        ["Mode data", data.mode_label],
        ["Deskripsi suasana", data.description or "(tidak diisi)"],
        ["Tag Last.fm (AI)", ", ".join(mood.get("lastfm_tags", []))],
        ["Genre", ", ".join(mood.get("genres", []))],
        ["Mood", ", ".join(mood.get("moods", []))],
        ["Tempo", mood.get("tempo", "")],
        ["Jumlah favorit", len(data.favorites)],
        ["Jumlah rekomendasi", len(data.results)],
        ["Rata-rata skor", avg_score],
        ["Kandidat unik", meta.get("n_candidates", 0)],
        ["Kandidat diperkaya", meta.get("n_enriched", 0)],
        ["Panggilan API", meta.get("api_calls", 0)],
        ["Cache hit", meta.get("cache_hits", 0)],
        ["Waktu proses (detik)", meta.get("elapsed", 0)],
        ["Profil selera", data.summary or ""],
    ]
    _write_table(ws, ["Keterangan", "Nilai"], rows, wrap_cols=("Nilai",), start_row=4)
    for r in range(5, 5 + len(rows)):
        ws.cell(row=r, column=1).font = Font(bold=True)
    ws.cell(row=5 + rows.index(["Rata-rata skor", avg_score]), column=2).number_format = PERCENT

    # --- Rekomendasi -----------------------------------------------------
    ws = wb.create_sheet("Rekomendasi")
    headers = ["Rank", "Judul", "Artis", "Tag", "Listeners", "S_similar", "S_tag", "S_pop", "Skor",
               "Penjelasan", "URL"]
    rows = [[s.get("rank", i), s.get("title", ""), s.get("artist", ""), ", ".join(s.get("tags", [])),
             int(s.get("listeners", 0) or 0), float(s.get("s_similar", 0)), float(s.get("s_tag", 0)),
             float(s.get("s_pop", 0)), float(s.get("score", 0)), s.get("reason", ""), s.get("url", "")]
            for i, s in enumerate(data.results, 1)]
    _write_table(ws, headers, rows, percent_cols=("S_similar", "S_tag", "S_pop", "Skor"),
                 thousands_cols=("Listeners",), wrap_cols=("Penjelasan",))
    for r, song in enumerate(data.results, 2):
        if song.get("url"):
            cell = ws.cell(row=r, column=len(headers))
            cell.hyperlink = song["url"]
            cell.font = Font(color="257DE0", underline="single")

    # --- Favorit ---------------------------------------------------------
    ws = wb.create_sheet("Favorit")
    rows = [[i, f.get("title", ""), f.get("artist", ""), ", ".join(f.get("tags", []))]
            for i, f in enumerate(data.favorites, 1)]
    _write_table(ws, ["No", "Judul", "Artis", "Tag"], rows)

    # --- Playlist --------------------------------------------------------
    ws = wb.create_sheet("Playlist")
    rows = [[i, p.get("title", ""), p.get("artist", ""), float(p.get("score", 0) or 0), p.get("url", "")]
            for i, p in enumerate(data.playlist, 1)]
    _write_table(ws, ["No", "Judul", "Artis", "Skor", "URL"], rows, percent_cols=("Skor",))
    if not rows:
        ws.cell(row=2, column=2, value="(playlist kosong)").font = Font(italic=True, color="666666")

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
