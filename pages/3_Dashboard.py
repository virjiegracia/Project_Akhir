"""Dashboard: metrik ringkas, 3 visualisasi, ringkasan profil selera, unduh PDF & Excel."""
from __future__ import annotations

import logging
from datetime import datetime

import streamlit as st

st.set_page_config(page_title="Dashboard, TuneMatch", layout="wide")

from core.browse import collect_tags  # noqa: E402
from core.recommender import build_taste_summary  # noqa: E402
from reports import charts  # noqa: E402
from reports.context import ReportData  # noqa: E402
from ui import components, state  # noqa: E402
from ui.sidebar import render_sidebar  # noqa: E402

log = logging.getLogger("tunematch")


def _summary() -> str:
    ss = st.session_state
    signature = tuple(s["key"] for s in ss.results)
    if ss.summary is None or ss.summary_sig != signature:
        with st.spinner("Menyusun ringkasan..."):
            ss.summary = build_taste_summary(ss.providers, ss.favorites.items, ss.results, ss.meta.get("mood_tags", {}))
            ss.summary_sig = signature
    return ss.summary


def _report_data() -> ReportData:
    ss = st.session_state
    return ReportData(
        description=ss.meta.get("description", ""), mood_tags=ss.meta.get("mood_tags", {}),
        favorites=ss.meta.get("favorites") or ss.favorites.items, results=ss.results,
        playlist=ss.playlist.items, summary=ss.summary or "", meta=ss.meta,
        mode_label=ss.providers.mode_label, generated_at=datetime.now())


def _build_reports() -> None:
    from reports.excel_report import build_excel_report
    from reports.pdf_report import build_pdf_report

    data = _report_data()
    files, errors = {}, []
    try:
        files["pdf"] = (f"{data.file_stem}.pdf", build_pdf_report(data))
    except ImportError:
        log.exception("PDF gagal")
        errors.append("PDF gagal dibuat: paket fpdf2 belum terpasang (jalankan pip install -r requirements.txt).")
    except Exception as exc:
        log.exception("PDF gagal")
        errors.append(f"PDF gagal dibuat ({exc.__class__.__name__}).")
    try:
        files["xlsx"] = (f"{data.file_stem}.xlsx", build_excel_report(data))
    except Exception as exc:
        log.exception("Excel gagal")
        errors.append(f"Excel gagal dibuat ({exc.__class__.__name__}).")
    st.session_state.report_files = files
    st.session_state.report_errors = errors


def main() -> None:
    state.init_state()
    components.inject_css()
    render_sidebar()
    state.show_flash()
    ss = st.session_state

    st.title("Dashboard")
    results = ss.results
    if not results:
        components.empty_state("Belum ada data. Cari rekomendasi di Beranda dulu.")
        return

    avg = sum(float(s.get("score", 0)) for s in results) / len(results)
    c = st.columns(5)
    c[0].metric("Rekomendasi", len(results))
    c[1].metric("Rata-rata skor", f"{avg * 100:.1f}%")
    c[2].metric("Skor tertinggi", f"{float(results[0].get('score', 0)) * 100:.1f}%")
    c[3].metric("Tag unik", len(collect_tags(results)))
    c[4].metric("Di playlist", len(ss.playlist))

    st.subheader("Skor 10 teratas")
    components.plotly(charts.top_scores_bar(results, 10))
    v2, v3 = st.columns(2)
    with v2:
        st.subheader("Tag yang paling sering")
        components.plotly(charts.tag_distribution_donut(results, 8))
    with v3:
        st.subheader("Popularitas vs skor")
        components.plotly(charts.listeners_vs_score_scatter(results))

    st.subheader("Profil selera")
    st.markdown(_summary())
    if ss.providers.status().get("gemini") != "api":
        st.caption("Dibuat tanpa Gemini (mode cadangan).")
    components.show_notices(ss.providers.drain_notices())

    st.subheader("Laporan")
    st.button("Buat laporan PDF dan Excel", key="btn_build_report", on_click=_build_reports, type="primary")
    files = ss.get("report_files") or {}
    for error in ss.get("report_errors", []):
        st.error(error)
    if files:
        d1, d2 = st.columns(2)
        if "pdf" in files:
            name, data = files["pdf"]
            d1.download_button("Unduh PDF", data=data, file_name=name, mime="application/pdf")
        if "xlsx" in files:
            name, data = files["xlsx"]
            d2.download_button("Unduh Excel", data=data, file_name=name,
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


components.run_page(main)
