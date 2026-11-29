import io

import pytest

from core.recommender import recommend
from reports.charts import scatter_data, tag_distribution_data, top_scores_data
from reports.context import ReportData
from reports.excel_report import build_excel_report

FAVS = [{"title": "Holocene", "artist": "Bon Iver"}, {"title": "夜に駆ける", "artist": "YOASOBI"}]


@pytest.fixture
def report_data(demo_providers):
    results, meta = recommend("belajar malam yang tenang", FAVS, 12, demo_providers)
    return ReportData(description=meta["description"], mood_tags=meta["mood_tags"], favorites=meta["favorites"],
                      results=results, playlist=results[:3], summary="Ringkasan uji - 밤편지 ✓.", meta=meta,
                      mode_label="Demo")


def test_chart_data_helpers(report_data):
    labels, values = top_scores_data(report_data.results, 10)
    assert len(labels) == len(values) == 10
    assert all(values[i] >= values[i + 1] for i in range(len(values) - 1))
    tags, counts = tag_distribution_data(report_data.results, 8)
    assert len(tags) <= 9 and all(c > 0 for c in counts)
    assert all(p["listeners"] >= 1 for p in scatter_data(report_data.results))


def test_excel_report_sheets_and_formats(report_data):
    from openpyxl import load_workbook

    content = build_excel_report(report_data)
    wb = load_workbook(io.BytesIO(content))
    assert wb.sheetnames == ["Ringkasan", "Rekomendasi", "Favorit", "Playlist"]
    ws = wb["Rekomendasi"]
    assert ws["A1"].value == "Rank" and ws["A1"].font.bold
    assert ws.freeze_panes == "A2"
    assert ws["I2"].number_format == "0.0%"
    assert ws.max_row == len(report_data.results) + 1
    assert any("夜に駆ける" == c.value for c in wb["Favorit"]["B"])
    assert report_data.file_stem.startswith("TuneMatch_Laporan_")


def test_pdf_report_builds(report_data):
    pytest.importorskip("fpdf")
    from reports.pdf_report import build_pdf_report

    content = build_pdf_report(report_data)
    assert content[:4] == b"%PDF" and len(content) > 5000


def test_plotly_figures(report_data):
    pytest.importorskip("plotly")
    from reports.charts import listeners_vs_score_scatter, tag_distribution_donut, top_scores_bar

    for fig in (top_scores_bar(report_data.results), tag_distribution_donut(report_data.results),
                listeners_vs_score_scatter(report_data.results)):
        assert fig.data
