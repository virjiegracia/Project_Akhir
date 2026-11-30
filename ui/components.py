"""Komponen UI bersama  -  OCEAN (branch feature/ui-laporan). Tanpa logika bisnis."""
from __future__ import annotations

import html
import logging
from typing import Callable

import pandas as pd
import streamlit as st

log = logging.getLogger("tunematch.ui")

_CSS = """
<style>
.tm-cover {width: 88px; height: 88px; object-fit: cover; border-radius: 8px; display: block;}
.tm-score {font-size: 1.4rem; font-weight: 700; text-align: right; line-height: 1.1;}
.tm-score small {display: block; font-size: .75rem; font-weight: 400; opacity: .7;}
.tm-tags {opacity: .75; font-size: .85rem;}
</style>
"""

_PLACEHOLDER = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='88' height='88'>"
                "<rect width='88' height='88' rx='8' fill='%23888' fill-opacity='.25'/>"
                "<text x='44' y='56' font-size='36' text-anchor='middle' fill='%23888'>%E2%99%AA</text></svg>")


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def cover(url: str | None) -> None:
    """Sampul album; bila tidak ada, tampilkan placeholder."""
    src = html.escape(url, quote=True) if url else _PLACEHOLDER
    st.markdown(f'<img class="tm-cover" src="{src}" alt="sampul album">', unsafe_allow_html=True)


def show_notices(notices: list[str]) -> None:
    for message in notices:
        st.info(message)


def dataframe(rows: list[dict]) -> None:
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def run_page(main: Callable[[], None]) -> None:
    """Jalankan halaman; galat tak terduga ditampilkan ramah, bukan traceback mentah."""
    try:
        main()
    except Exception:  # RerunException/StopException milik Streamlit bukan turunan Exception, jadi tidak tertangkap
        log.exception("Halaman gagal dirender")
        st.error("Terjadi kesalahan pada halaman ini. Coba muat ulang, atau tekan 'Reset sesi' di sidebar.")
