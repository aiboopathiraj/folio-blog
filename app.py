"""Folio — Medium-inspired editorial blog website using Streamlit Light + streamlit-stx Claude Light."""

from __future__ import annotations

import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

import streamlit as st

from blog_store import init_db
from ui_shared import (
    PAGE_DISCOVER,
    PAGE_MANAGE,
    PAGE_READ,
    PAGE_WRITE,
    apply_claude_light_theme,
    init_session_defaults,
    render_sidebar_chrome,
)

st.set_page_config(
    page_title="Folio — Editorial Publishing",
    page_icon=":material/auto_stories:",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_db()
init_session_defaults()
apply_claude_light_theme()

pages = [
    st.Page(
        PAGE_DISCOVER,
        title="Discover",
        icon=":material/auto_stories:",
        url_path="discover",
        default=True,
        help="Browse published Medium-style stories, filter by topic, clap, bookmark, or open any article.",
    ),
    st.Page(
        PAGE_READ,
        title="Read story",
        icon=":material/menu_book:",
        url_path="read",
        help="Focused editorial reading view with claps, revisions, edit jump, and one-click deload exports.",
    ),
    st.Page(
        PAGE_WRITE,
        title="Write & upload",
        icon=":material/edit_note:",
        url_path="write",
        help="Compose new essays, modify existing stories with live preview, or upload Markdown and JSON files.",
    ),
    st.Page(
        PAGE_MANAGE,
        title="Manage & deload",
        icon=":material/library_books:",
        url_path="manage",
        help="Bulk export (deload) stories as Markdown, HTML, or ZIP, change publish status, or restore revisions.",
    ),
]

nav = st.navigation(pages, position="top")
render_sidebar_chrome()
nav.run()
