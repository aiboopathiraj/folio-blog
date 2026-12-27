"""Page 2: Read story — focused Medium editorial reader with claps, modify jump, revisions, and deload."""

from __future__ import annotations

import streamlit as st
import stx

from blog_store import (
    clap_post,
    delete_post,
    export_post_html,
    export_post_markdown,
    export_posts_json,
    format_display_date,
    format_short_timestamp,
    list_posts,
    list_revisions,
    set_post_status,
    toggle_bookmark,
)
from ui_shared import (
    PAGE_DISCOVER,
    PAGE_MANAGE,
    STATUS_BADGE_VARIANT,
    init_session_defaults,
    open_post_for_editing,
    render_cover_image,
    render_flash_toast,
    resolve_active_post,
    set_flash_toast,
)

init_session_defaults()
render_flash_toast()

all_posts = list_posts(status="all", sort_by="latest")
if not all_posts:
    action = stx.empty_state(
        "Your publication is empty",
        description="Write a story from scratch or upload Markdown files to start reading.",
        icon="book-open",
        action_label="Create first story",
        action_icon="pen-square",
        key="read_empty",
    )
    if action:
        open_post_for_editing(None)
    st.stop()

active = resolve_active_post()
assert active is not None

# Top editorial navigation & quick switcher bar
nav_left, nav_mid, nav_right = st.columns([1.2, 2.8, 1.5], vertical_alignment="bottom")
with nav_left:
    if stx.button("Back to feed", icon="arrow-left", variant="outline", key="read_back", width="content"):
        st.switch_page(PAGE_DISCOVER)

with nav_mid:
    story_options = [(f"{p['title']} ({p['status']})", str(p["id"])) for p in all_posts]
    picked_id = stx.combobox(
        "Jump to story",
        options=story_options,
        value=str(active["id"]),
        search_placeholder="Search story title…",
        key="read_story_combobox",
    )
    if picked_id and int(picked_id) != active["id"]:
        st.session_state["selected_post_id"] = int(picked_id)
        st.rerun()

with nav_right, st.container(horizontal=True, horizontal_alignment="right"):
    if stx.button("Modify story", icon="edit-3", key="read_top_modify", width="content"):
        open_post_for_editing(active["id"])

st.space("small")

# Centered Medium-style reading column
_, article_col, _ = st.columns([0.8, 3.4, 0.8])
with article_col:
    with st.container(horizontal=True, vertical_alignment="center"):
        stx.badge(active["topic"], variant="secondary", key=f"rd_topic_{active['id']}")
        stx.badge(
            active["status"].title(),
            variant=STATUS_BADGE_VARIANT.get(active["status"], "secondary"),
            dot=True,
            key=f"rd_status_{active['id']}",
        )
        if active.get("featured"):
            stx.badge("Featured", variant="default", icon="sparkles", key=f"rd_feat_{active['id']}")
        stx.badge(f"v{active['revision']}", variant="outline", key=f"rd_rev_{active['id']}")

    st.title(active["title"], anchor=False)
    if active["subtitle"]:
        st.markdown(f"*{active['subtitle']}*")

    st.space("small")
    by_left, by_right = st.columns([2.2, 1], vertical_alignment="center")
    with by_left:
        pub_label = format_display_date(active.get("published_at") or active.get("updated_at"))
        stx.avatar(
            active["author_name"],
            subtitle=f"{active['author_role']} · {pub_label} · {active['reading_minutes']} min read",
            size="md",
            key=f"rd_avatar_{active['id']}",
        )
    with by_right:
        st.caption(
            f"{active['word_count']:,} words · Updated {format_short_timestamp(active['updated_at'])}",
            text_alignment="right",
        )

    stx.separator(key=f"rd_sep_top_{active['id']}")

    if active.get("cover_image"):
        render_cover_image(active["cover_image"], active["title"])
        st.space("small")

    st.markdown(active["content_md"])

    if active["tags"]:
        st.space("small")
        with st.container(horizontal=True):
            for idx, tag in enumerate(active["tags"]):
                stx.badge(f"#{tag}", variant="outline", key=f"rd_tag_{active['id']}_{idx}")

    stx.separator(label="Reader & story actions", key=f"rd_sep_actions_{active['id']}")

    # Interactive Engagement + Modify + Deload Action Strip
    with st.container(horizontal=True, vertical_alignment="center"):
        if stx.button(
            f"Clap ({active['claps']})",
            icon="heart",
            key=f"rd_clap_{active['id']}",
            width="content",
        ):
            clap_post(active["id"])
            set_flash_toast("Applauded", f"Clapped for “{active['title']}”.")
            st.rerun()

        if stx.button(
            "Saved" if active["bookmarked"] else "Save story",
            icon="bookmark",
            variant="secondary" if active["bookmarked"] else "outline",
            key=f"rd_bm_{active['id']}",
            width="content",
        ):
            updated = toggle_bookmark(active["id"])
            set_flash_toast(
                "Bookmark updated",
                "Saved to your reading list." if updated and updated["bookmarked"] else "Removed from saved.",
                variant="info",
            )
            st.rerun()

        if stx.button(
            "Edit / modify",
            icon="edit-3",
            variant="outline",
            key=f"rd_edit_{active['id']}",
            width="content",
        ):
            open_post_for_editing(active["id"])

        if active["status"] == "published":
            if stx.button(
                "Unpublish to draft",
                icon="archive",
                variant="outline",
                key=f"rd_unpub_{active['id']}",
                width="content",
            ):
                set_post_status(active["id"], "draft")
                set_flash_toast("Deloaded from public feed", "Story moved back to drafts.", variant="info")
                st.rerun()
        else:
            if stx.button(
                "Publish now",
                icon="send",
                variant="outline",
                key=f"rd_pub_{active['id']}",
                width="content",
            ):
                set_post_status(active["id"], "published")
                set_flash_toast("Published", "Story is now live on the Discover feed.")
                st.rerun()

    # Deload (Export) & Delete Panel
    with st.container(border=True):
        st.subheader("Deload & export story", anchor=False)
        st.caption(
            "Download a portable copy in Markdown (with YAML frontmatter), standalone Claude Light HTML, or JSON, "
            "or remove this story permanently."
        )
        d1, d2, d3, d4 = st.columns(4, vertical_alignment="center")
        slug = active["slug"]
        with d1:
            st.download_button(
                "Deload .md",
                data=export_post_markdown(active),
                file_name=f"{slug}.md",
                mime="text/markdown",
                icon=":material/download:",
                key=f"rd_dl_md_{active['id']}",
                width="stretch",
            )
        with d2:
            st.download_button(
                "Deload .html",
                data=export_post_html(active),
                file_name=f"{slug}.html",
                mime="text/html",
                icon=":material/code:",
                key=f"rd_dl_html_{active['id']}",
                width="stretch",
            )
        with d3:
            st.download_button(
                "Deload .json",
                data=export_posts_json([active]),
                file_name=f"{slug}.json",
                mime="application/json",
                icon=":material/description:",
                key=f"rd_dl_json_{active['id']}",
                width="stretch",
            )
        with d4:
            confirm_del = stx.alert_dialog(
                "Delete story",
                title="Permanently delete this story?",
                description=f"“{active['title']}” and its {active['revision']} revision(s) will be permanently removed.",
                confirm_label="Delete permanently",
                cancel_label="Keep story",
                destructive=True,
                trigger_variant="destructive",
                trigger_icon="trash-2",
                key=f"rd_del_dialog_{active['id']}",
                width="stretch",
            )
            if confirm_del == "confirm":
                title_deleted = active["title"]
                delete_post(active["id"])
                st.session_state["selected_post_id"] = None
                set_flash_toast("Story deleted", f"Removed “{title_deleted}”.", variant="warning")
                st.switch_page(PAGE_DISCOVER)

    # Revision history accordion
    revisions = list_revisions(active["id"])
    if revisions:
        st.space("small")
        rev_items = [
            {
                "value": f"rev-{rev['revision']}",
                "title": f"v{rev['revision']} · {rev['summary'] or 'Revision'} ({format_short_timestamp(rev['edited_at'])})",
                "content": f"Title: {rev['title']}\n\nSubtitle: {rev['subtitle'] or '—'}\n\n{rev['content_md'][:600]}{'…' if len(rev['content_md']) > 600 else ''}",
                "icon": "history",
            }
            for rev in revisions
        ]
        stx.accordion(rev_items, collapsible=True, key=f"rd_rev_acc_{active['id']}")
        if stx.button(
            "Manage or restore revisions",
            icon="layers",
            variant="ghost",
            key=f"rd_go_manage_{active['id']}",
            width="content",
        ):
            st.session_state["manage_selected_post_id"] = active["id"]
            st.switch_page(PAGE_MANAGE)
