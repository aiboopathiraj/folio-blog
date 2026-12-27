"""Shared Claude Light theme initialization, navigation helpers, flash toasts, and sidebar chrome."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st
import stx

from blog_store import (
    export_post_html,
    export_post_markdown,
    format_display_date,
    get_library_stats,
    get_post,
    list_posts,
)

PAGE_DISCOVER = "app_pages/discover.py"
PAGE_READ = "app_pages/read.py"
PAGE_WRITE = "app_pages/write.py"
PAGE_MANAGE = "app_pages/manage.py"

STATUS_BADGE_VARIANT = {
    "published": "success",
    "draft": "warning",
    "archived": "secondary",
}


def init_session_defaults() -> None:
    """Initialize shared session state keys once per session."""
    defaults: dict[str, Any] = {
        "selected_post_id": None,
        "editing_post_id": None,
        "editor_nonce": 0,
        "writer_name": "Elena Rostova",
        "writer_role": "Staff Design Engineer",
        "discover_topic": "All",
        "discover_filters": {
            "query": "",
            "author": "all",
            "sort": "latest",
            "bookmarked_only": False,
        },
        "flash_toast": None,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def apply_claude_light_theme() -> None:
    """Lock streamlit-stx to the built-in Claude light theme (matches .streamlit/config.toml)."""
    stx.setup(theme="claude", force=True)


def set_flash_toast(title: str, description: str, *, variant: str = "success") -> None:
    st.session_state["flash_toast"] = {
        "title": title,
        "description": description,
        "variant": variant,
    }


def render_flash_toast() -> None:
    payload = st.session_state.get("flash_toast")
    if isinstance(payload, dict) and payload.get("description"):
        stx.toast(
            payload["description"],
            title=payload.get("title"),
            variant=payload.get("variant", "success"),
            duration=4.5,
            key="global_flash_toast",
        )
        st.session_state["flash_toast"] = None


def open_post_for_reading(post_id: int) -> None:
    st.session_state["selected_post_id"] = int(post_id)
    st.switch_page(PAGE_READ)


def open_post_for_editing(post_id: int | None) -> None:
    st.session_state["editing_post_id"] = int(post_id) if post_id is not None else None
    st.session_state["editor_nonce"] = int(st.session_state.get("editor_nonce", 0)) + 1
    st.switch_page(PAGE_WRITE)


def render_cover_image(cover_image: str, title: str) -> None:
    """Render a local or remote cover image safely when present."""
    src = (cover_image or "").strip()
    if not src:
        return
    if src.startswith(("http://", "https://")):
        st.image(src, alt=f"Cover image for {title}", width="stretch")
        return
    path = Path(src)
    if path.is_file():
        st.image(str(path), alt=f"Cover image for {title}", width="stretch")


def render_deload_downloads(post: dict[str, Any], *, key_prefix: str) -> None:
    """Render single-click deload (export) buttons for Markdown, HTML, and single-story JSON."""
    slug = post.get("slug") or f"story-{post['id']}"
    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "Deload .md",
            data=export_post_markdown(post),
            file_name=f"{slug}.md",
            mime="text/markdown",
            icon=":material/download:",
            key=f"{key_prefix}_dl_md_{post['id']}",
            width="stretch",
        )
    with c2:
        st.download_button(
            "Deload .html",
            data=export_post_html(post),
            file_name=f"{slug}.html",
            mime="text/html",
            icon=":material/code:",
            key=f"{key_prefix}_dl_html_{post['id']}",
            width="stretch",
        )


def render_sidebar_chrome() -> None:
    """Render calm editorial sidebar with writer identity, Cmd+K palette, and quick stats."""
    init_session_defaults()
    stats = get_library_stats()
    all_posts = list_posts(status="all", sort_by="updated")

    with st.sidebar:
        st.caption("FOLIO · CLAUDE LIGHT EDITION")
        stx.avatar(
            st.session_state["writer_name"],
            subtitle=st.session_state["writer_role"],
            size="md",
            status="online",
            key="sb_writer_avatar",
        )
        stx.badge(
            "Claude Light Theme",
            variant="secondary",
            icon="sun",
            dot=True,
            key="sb_theme_badge",
        )

        st.space("small")

        if stx.button(
            "Write a story",
            icon="pen-square",
            variant="default",
            key="sb_new_story",
            width="stretch",
        ):
            open_post_for_editing(None)

        # Quick jump command palette across all stories
        if all_posts:
            palette_items = [
                {
                    "label": post["title"],
                    "value": f"read:{post['id']}",
                    "description": f"{post['topic']} · {post['status']} · {post['reading_minutes']} min",
                    "icon": "file-text",
                }
                for post in all_posts[:25]
            ]
            chosen = stx.command_palette(
                [
                    {"heading": "Jump to story", "items": palette_items},
                    {
                        "heading": "Workspace actions",
                        "items": [
                            {"label": "New story in editor", "value": "action:new", "icon": "plus"},
                            {"label": "Upload Markdown / JSON files", "value": "action:upload", "icon": "upload"},
                            {"label": "Manage & deload library", "value": "action:manage", "icon": "layers"},
                        ],
                    },
                ],
                trigger_label="Search stories…",
                placeholder="Type title, topic, or action…",
                shortcut_key="k",
                key="sb_cmd_palette",
                width="stretch",
            )
            if chosen:
                if chosen.startswith("read:"):
                    open_post_for_reading(int(chosen.split(":", 1)[1]))
                elif chosen == "action:new":
                    open_post_for_editing(None)
                elif chosen == "action:upload":
                    st.switch_page(PAGE_WRITE)
                elif chosen == "action:manage":
                    st.switch_page(PAGE_MANAGE)

        stx.separator(label="Publication pulse", key="sb_sep_pulse")
        st.caption(
            f"**{stats['published']}** published · **{stats['drafts']}** drafts · "
            f"**{stats['archived']}** archived  \n"
            f"**{stats['total_claps']:,}** total claps · **{stats['bookmarked']}** saved"
        )

        with st.expander("Author profile", icon=":material/person:", expanded=False):
            new_name = stx.input(
                "Display name",
                value=st.session_state["writer_name"],
                key="sb_author_name",
            )
            new_role = stx.input(
                "Byline role",
                value=st.session_state["writer_role"],
                key="sb_author_role",
            )
            if new_name != st.session_state["writer_name"] or new_role != st.session_state["writer_role"]:
                st.session_state["writer_name"] = new_name.strip() or "Guest Writer"
                st.session_state["writer_role"] = new_role.strip() or "Contributor"

        recent = [p for p in all_posts if p["status"] == "published"][:3]
        if recent:
            stx.separator(label="Recently published", key="sb_sep_recent")
            for post in recent:
                if st.button(
                    f"{post['title'][:34]}{'…' if len(post['title']) > 34 else ''}",
                    icon=":material/article:",
                    key=f"sb_rec_{post['id']}",
                    width="stretch",
                ):
                    open_post_for_reading(post["id"])


def resolve_active_post() -> dict[str, Any] | None:
    """Return the currently selected story or default to the latest published story."""
    pid = st.session_state.get("selected_post_id")
    if pid is not None:
        found = get_post(int(pid))
        if found is not None:
            return found
    published = list_posts(status="published", sort_by="latest")
    if published:
        st.session_state["selected_post_id"] = published[0]["id"]
        return published[0]
    any_posts = list_posts(status="all", sort_by="updated")
    if any_posts:
        st.session_state["selected_post_id"] = any_posts[0]["id"]
        return any_posts[0]
    return None


def story_byline(post: dict[str, Any]) -> str:
    date_label = format_display_date(post.get("published_at") or post.get("updated_at"))
    return (
        f"{post['author_name']} · {date_label} · "
        f"{post['reading_minutes']} min read · v{post['revision']}"
    )
