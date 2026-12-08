"""Tiga grafik Plotly untuk dashboard: batang skor, donat genre, dan sebar popularitas vs kemiripan."""

import plotly.graph_objects as go

from core.hasil import hitung_genre

MAKS_BATANG = 10
MAKS_IRISAN = 5  # irisan donat; sisanya digabung menjadi "lainnya"
KATEGORI = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
ABU = "#9a9a9a"
TEKS = "#262626"
GARIS = "#ebebeb"


def _tata(gambar, judul, tinggi):
    gambar.update_layout(
        title={"text": judul, "x": 0, "xanchor": "left", "font": {"size": 15, "color": TEKS}},
        height=tinggi,
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font={"color": TEKS},
        hoverlabel={"bgcolor": "#ffffff", "font": {"color": TEKS}},
    )
    # Streamlit tidak membawa template bawaan Plotly, jadi margin otomatis untuk label sumbu dinyalakan sendiri
    gambar.update_xaxes(gridcolor=GARIS, zeroline=False, automargin=True)
    gambar.update_yaxes(gridcolor=GARIS, zeroline=False, automargin=True)
    return gambar


def _pendek(teks, batas=28):
    return teks if len(teks) <= batas else teks[: batas - 3].rstrip() + "..."


def grafik_skor(daftar):
    teratas = daftar[:MAKS_BATANG]
    gambar = go.Figure(go.Bar(
        x=[int(lagu.get("kemiripan", 0)) for lagu in teratas],
        # nomor peringkat ikut di label supaya judul yang sama tidak digabung jadi satu batang
        y=[f"{i}. {_pendek(lagu['judul'])}" for i, lagu in enumerate(teratas, 1)],
        customdata=[f"{lagu['judul']} - {lagu['artis']}" for lagu in teratas],
        orientation="h",
        marker={"color": KATEGORI[0], "cornerradius": 4},
        text=[f"{int(lagu.get('kemiripan', 0))}%" for lagu in teratas],
        textposition="outside",
        hovertemplate="%{customdata}<br>Kemiripan %{x}%<extra></extra>",
    ))
    gambar.update_xaxes(range=[0, 110], title="Kemiripan (%)")
    gambar.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    gambar.update_layout(bargap=0.45)
    return _tata(gambar, f"Skor kemiripan {len(teratas)} lagu teratas", 120 + 32 * len(teratas))


def grafik_genre(daftar):
    hitungan = hitung_genre(daftar)
    irisan = hitungan[:MAKS_IRISAN]
    sisa = sum(n for _, n in hitungan[MAKS_IRISAN:])
    if sisa:
        irisan.append(("lainnya", sisa))
    gambar = go.Figure(go.Pie(
        labels=[g for g, _ in irisan],
        values=[n for _, n in irisan],
        hole=0.55,
        sort=False,
        marker={"colors": KATEGORI[: len(irisan) - bool(sisa)] + ([ABU] if sisa else []), "line": {"color": "#ffffff", "width": 2}},
        texttemplate="%{percent:.0%}",
        hovertemplate="%{label}: %{value} lagu (%{percent})<extra></extra>",
    ))
    return _tata(gambar, "Distribusi genre", 340)


def grafik_sebar(daftar):
    kelompok = [("Pilihan Gemini", [l for l in daftar if l.get("urutan_ai")], KATEGORI[0]),
                ("Lagu lain", [l for l in daftar if not l.get("urutan_ai")], KATEGORI[1])]
    kelompok = [k for k in kelompok if k[1]]
    gambar = go.Figure([
        go.Scatter(
            x=[round(l.get("nilai_pop", 0) * 100) for l in isi],
            y=[int(l.get("kemiripan", 0)) for l in isi],
            customdata=[f"{l['judul']} - {l['artis']}" for l in isi],
            mode="markers",
            name=nama,
            marker={"size": 11, "color": warna, "line": {"color": "#ffffff", "width": 2}},
            hovertemplate="%{customdata}<br>Popularitas %{x} | Kemiripan %{y}%<extra></extra>",
        )
        for nama, isi, warna in kelompok
    ])
    gambar.update_xaxes(title="Popularitas relatif di Deezer (0-100)", range=[-5, 105])
    gambar.update_yaxes(title="Kemiripan (%)")
    gambar.update_layout(showlegend=len(kelompok) > 1, legend={"orientation": "h", "y": -0.25})
    return _tata(gambar, "Popularitas vs kemiripan", 380)
