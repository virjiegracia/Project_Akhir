"""Sidebar  -  OCEAN (branch feature/ui-laporan): status sumber data + tombol reset sesi."""
from __future__ import annotations

import streamlit as st

from core.config import APP_NAME, APP_TAGLINE
from ui import state


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown(f"### {APP_NAME}")
        st.caption(APP_TAGLINE)
        st.markdown("**Sumber data**")
        for name, status in st.session_state.providers.status.items():
            st.caption(f"{name}: {status}")
        st.button("Reset sesi", key="btn_reset", on_click=state.reset_session,
                  help="Hapus favorit, hasil, dan cache, lalu baca ulang .env.")
