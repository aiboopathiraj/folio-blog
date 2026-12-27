"""Folio — Medium-inspired editorial blog (Streamlit Light + streamlit-stx Claude Light + FastAPI)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, cast

APP = Path(__file__).resolve()
if str(APP.parent) not in sys.path:
    sys.path.insert(0, str(APP.parent))

import streamlit as st
import stx
from streamlit.runtime.scriptrunner import get_script_run_ctx

from blog_store import get_library_stats, init_db
from ui_shared import (
    PAGE_DISCOVER,
    PAGE_MANAGE,
    PAGE_READ,
    PAGE_WRITE,
    apply_claude_light_theme,
    init_session_defaults,
    render_sidebar_chrome,
)


def main() -> None:
    """Configure Folio editorial pages and run Streamlit navigation."""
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


def _has_script_run_context() -> bool:
    """True while Streamlit executes this file as a page script."""
    try:
        return get_script_run_ctx(suppress_warning=True) is not None
    except TypeError:  # pragma: no cover
        return get_script_run_ctx() is not None


if _has_script_run_context():
    main()
else:
    try:
        from fastapi import FastAPI
    except ImportError:  # pragma: no cover
        app = st.App(
            APP,
            routes=stx.standard_routes(),
            middleware=stx.standard_middleware(),
        )
        streamlit_app = app
    else:
        streamlit_app = cast(st.App, stx.App(APP))
        # Keep literal FastAPI(...) assignment so Streamlit's AST ASGI discovery finds `app:app`
        app = FastAPI(
            title="Folio Editorial Blog API",
            version="0.1.0",
            lifespan=streamlit_app.lifespan(),
        )

        @app.get("/api/health", tags=["Health"])
        def api_health() -> dict[str, Any]:
            """Health check endpoint for the mounted FastAPI + Streamlit app."""
            init_db()
            stats = get_library_stats()
            return {
                "status": "ok",
                "service": "folio-blog",
                "theme": "claude-light",
                "posts": stats["total"],
                "published": stats["published"],
                "drafts": stats["drafts"],
                "archived": stats["archived"],
            }

        app.mount("/", streamlit_app)

    if __name__ == "__main__":
        host = os.environ.get("HOST", "0.0.0.0")
        port = int(os.environ.get("PORT", "8501"))
        if isinstance(app, st.App):
            app.run(config={"server.port": port, "server.address": host})
        else:
            import uvicorn

            uvicorn.run(app, host=host, port=port)
