"""Visualisasi Plotly untuk Dashboard & laporan.

Fungsi ``*_data`` murni (tanpa Plotly) sehingga bisa diuji dan dipakai ulang oleh PDF
saat kaleido tidak tersedia. Warna mengikuti palet kategorikal tervalidasi (urutan tetap).
"""
from __future__ import annotations

import logging

from core.algorithms import count_frequencies, merge_sort
from core.models import normalize_tags

log = logging.getLogger("tunematch")

SERIES_COLOR = "#257de0"
CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER_COLOR = "#a3a3a3"
FONT = dict(family="Inter, Segoe UI, sans-serif", size=13)


def _short(text: str, n: int = 34) -> str:
    text = str(text or "")
    return text if len(text) <= n else text[: n - 3] + "..."


# ------------------------------------------------------------------ data --- #
def top_scores_data(results: list[dict], n: int = 10) -> tuple[list[str], list[float]]:
    """Label "Judul - Artis" dan skor (%) untuk n lagu teratas, urut skor menurun."""
    ranked = merge_sort(results or [], key="score", reverse=True)[:n]
    labels = [f"{_short(s.get('title'), 28)} - {_short(s.get('artist'), 18)}" for s in ranked]
    return labels, [round(float(s.get("score", 0)) * 100, 1) for s in ranked]


def tag_distribution_data(results: list[dict], top: int = 8) -> tuple[list[str], list[int]]:
    """Frekuensi tag: ``top`` tag teratas + "lainnya"."""
    tags: list[str] = []
    for song in results or []:
        tags.extend(normalize_tags(song.get("tags", []))[:5])
    freq = count_frequencies(tags)
    labels = [t for t, _ in freq[:top]]
    values = [c for _, c in freq[:top]]
    rest = sum(c for _, c in freq[top:])
    if rest:
        labels.append("lainnya")
        values.append(rest)
    return labels, values


def scatter_data(results: list[dict]) -> list[dict]:
    return [{
        "title": s.get("title", ""), "artist": s.get("artist", ""),
        "listeners": max(1, int(s.get("listeners", 0) or 0)),
        "score": round(float(s.get("score", 0)) * 100, 1),
        "s_tag": float(s.get("s_tag", 0) or 0),
    } for s in results or []]


# --------------------------------------------------------------- figures --- #
def _layout(fig, title: str, height: int = 420):
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=16)), font=FONT, height=height,
                      margin=dict(l=10, r=20, t=56, b=10), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)")
    return fig


def top_scores_bar(results: list[dict], n: int = 10):
    """Visualisasi 1 - bar horizontal skor Top-10."""
    import plotly.graph_objects as go

    labels, values = top_scores_data(results, n)
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h", marker=dict(color=SERIES_COLOR, cornerradius=4),
        text=[f"{v:.0f}%" for v in values], textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>Skor: %{x:.1f}%<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(title="Skor kecocokan (%)", range=[0, max(values + [1]) * 1.15],
                     gridcolor="rgba(128,128,128,0.18)", zeroline=False)
    fig.update_layout(bargap=0.35)
    return _layout(fig, f"Skor {len(values)} rekomendasi teratas", height=max(320, 42 * len(values) + 90))


def tag_distribution_donut(results: list[dict], top: int = 8):
    """Visualisasi 2 - donat distribusi tag (top 8 + lainnya)."""
    import plotly.graph_objects as go

    labels, values = tag_distribution_data(results, top)
    colors = [CATEGORICAL[i] if label != "lainnya" else OTHER_COLOR for i, label in enumerate(labels)]
    fig = go.Figure(go.Pie(
        labels=labels, values=values, hole=0.55, sort=False, direction="clockwise",
        marker=dict(colors=colors, line=dict(color="rgba(255,255,255,0.9)", width=2)),
        textinfo="label+percent", textposition="outside",
        hovertemplate="<b>%{label}</b><br>%{value} kemunculan (%{percent})<extra></extra>",
    ))
    fig.update_layout(showlegend=True, legend=dict(orientation="v", x=1.02, y=0.5))
    return _layout(fig, "Distribusi tag pada hasil rekomendasi", height=440)


def listeners_vs_score_scatter(results: list[dict]):
    """Visualisasi 3 - scatter listeners (log) vs skor; ukuran titik = S_tag."""
    import plotly.graph_objects as go

    points = scatter_data(results)
    sizes = [10 + 26 * p["s_tag"] for p in points]
    fig = go.Figure(go.Scatter(
        x=[p["listeners"] for p in points], y=[p["score"] for p in points], mode="markers",
        marker=dict(size=sizes, color=SERIES_COLOR, opacity=0.8, line=dict(color="white", width=2)),
        customdata=[[p["title"], p["artist"], round(p["s_tag"] * 100)] for p in points],
        hovertemplate=("<b>%{customdata[0]}</b><br>%{customdata[1]}<br>Listeners: %{x:,}<br>"
                       "Skor: %{y:.1f}%<br>Kecocokan tag: %{customdata[2]}%<extra></extra>"),
    ))
    fig.update_xaxes(type="log", title="Listeners Last.fm (skala log)", gridcolor="rgba(128,128,128,0.18)")
    fig.update_yaxes(title="Skor kecocokan (%)", gridcolor="rgba(128,128,128,0.18)", zeroline=False)
    return _layout(fig, "Popularitas vs skor (ukuran titik = kecocokan tag)", height=440)


def fig_to_png(fig, width: int = 900, height: int | None = None) -> bytes | None:
    """Render figur ke PNG via kaleido. Gagal (kaleido/Chrome tidak ada) -> None."""
    try:
        kwargs = {"format": "png", "width": width, "scale": 2}
        if height:
            kwargs["height"] = height
        fig = fig.update_layout(paper_bgcolor="white", plot_bgcolor="white")
        return fig.to_image(**kwargs)
    except Exception as exc:  # kaleido tidak terpasang / Chrome tidak ditemukan
        log.warning("Ekspor PNG grafik gagal: %s", exc)
        return None
