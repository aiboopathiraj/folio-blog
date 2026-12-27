"""Page 4: Manage & deload — bulk export (.zip/.json/.md/.html), status management, revision rollback, and delete."""

from __future__ import annotations

import streamlit as st
import stx

from blog_store import (
    delete_post,
    delete_posts,
    export_post_html,
    export_post_markdown,
    export_posts_json,
    export_posts_zip,
    format_short_timestamp,
    get_library_stats,
    get_post,
    list_posts,
    list_revisions,
    restore_revision,
    set_post_status,
)
from ui_shared import (
    STATUS_BADGE_VARIANT,
    init_session_defaults,
    open_post_for_editing,
    open_post_for_reading,
    render_flash_toast,
    set_flash_toast,
)

init_session_defaults()
st.session_state.setdefault("manage_selected_post_id", None)
render_flash_toast()

stats = get_library_stats()
all_posts = list_posts(status="all", sort_by="updated")

st.title("Library, Modify & Deload", anchor=False)
st.caption(
    "Inspect every story, export (deload) individual posts or full ZIP/JSON archives, "
    "unpublish or archive drafts, and restore past revisions."
)

stx.bento_grid(
    [
        {
            "title": "Published",
            "value": stats["published"],
            "description": "Live on Discover feed",
            "tag": "Live",
            "icon": "globe",
            "accent": "success",
        },
        {
            "title": "Drafts & archived",
            "value": stats["drafts"] + stats["archived"],
            "description": f"{stats['drafts']} drafts · {stats['archived']} archived",
            "icon": "file-text",
            "accent": "primary",
        },
        {
            "title": "Total claps",
            "value": f"{stats['total_claps']:,}",
            "description": f"{stats['bookmarked']} saved to reading list",
            "icon": "heart",
            "accent": "accent",
        },
        {
            "title": "Library volume",
            "value": f"{stats['total_words']:,} words",
            "description": f"Across {stats['total']} stories",
            "icon": "book-open",
            "accent": "primary",
        },
    ],
    columns=4,
    key="manage_kpi_bento",
)

if not all_posts:
    action = stx.empty_state(
        "No stories in your library",
        description="Write a story or upload Markdown files in the Studio to populate your library.",
        icon="library",
        action_label="Open Studio",
        action_icon="pen-square",
        key="manage_empty",
    )
    if action:
        open_post_for_editing(None)
    st.stop()

# Data Grid of all blogs
grid_rows = [
    {
        "id": post["id"],
        "title": post["title"],
        "author": post["author_name"],
        "topic": post["topic"],
        "status": post["status"],
        "rev": f"v{post['revision']}",
        "claps": post["claps"],
        "read": f"{post['reading_minutes']}m",
        "updated": format_short_timestamp(post["updated_at"]),
    }
    for post in all_posts
]

grid_res = stx.data_grid(
    grid_rows,
    [
        {"key": "id", "label": "ID", "format": "number", "align": "right"},
        {"key": "title", "label": "Title"},
        {"key": "author", "label": "Author"},
        {"key": "topic", "label": "Topic"},
        {"key": "status", "label": "Status"},
        {"key": "rev", "label": "Rev"},
        {"key": "claps", "label": "Claps", "format": "number", "align": "right"},
        {"key": "read", "label": "Read"},
        {"key": "updated", "label": "Modified"},
    ],
    title="All stories (click a row to inspect, modify, or deload; select rows for bulk actions)",
    page_size=8,
    filterable=True,
    selectable=True,
    selection_label="Apply bulk selection",
    row_click=True,
    key="manage_posts_grid",
)

if grid_res.get("clicked_row"):
    clicked_id = grid_res["clicked_row"]["row"].get("id")
    if clicked_id is not None:
        st.session_state["manage_selected_post_id"] = int(clicked_id)

selected_rows = grid_res.get("selected_rows") or []
selected_ids = [int(r["id"]) for r in selected_rows if r.get("id") is not None]

# Bulk Deload & Batch Status Center
with st.container(border=True):
    st.subheader("Bulk deload & batch status", anchor=False)
    b1, b2, b3, b4 = st.columns([1.4, 1, 1, 1], vertical_alignment="bottom")
    with b1:
        scope_options = [
            ("All stories", "all"),
            ("Published stories", "published"),
            ("Draft stories", "draft"),
            ("Archived stories", "archived"),
        ]
        if selected_ids:
            scope_options.insert(0, (f"Checked rows ({len(selected_ids)})", "selected"))
        export_scope = stx.select(
            "Deload scope",
            options=scope_options,
            value="selected" if selected_ids else "all",
            key="manage_export_scope",
        )

    if export_scope == "selected" and selected_ids:
        target_posts = [p for p in all_posts if p["id"] in set(selected_ids)]
    elif export_scope in ("published", "draft", "archived"):
        target_posts = [p for p in all_posts if p["status"] == export_scope]
    else:
        target_posts = all_posts

    with b2:
        st.download_button(
            f"Deload .zip ({len(target_posts)})",
            data=export_posts_zip(target_posts),
            file_name=f"folio-{export_scope}-stories.zip",
            mime="application/zip",
            icon=":material/folder_zip:",
            disabled=not target_posts,
            key="manage_bulk_zip",
            width="stretch",
        )
    with b3:
        st.download_button(
            f"Deload .json ({len(target_posts)})",
            data=export_posts_json(target_posts),
            file_name=f"folio-{export_scope}-bundle.json",
            mime="application/json",
            icon=":material/download:",
            disabled=not target_posts,
            key="manage_bulk_json",
            width="stretch",
        )
    with b4:
        if selected_ids:
            bulk_del = stx.alert_dialog(
                f"Delete {len(selected_ids)} selected",
                title=f"Delete {len(selected_ids)} selected story(ies)?",
                description="This permanently deletes the checked stories and their revision history.",
                confirm_label="Delete selected",
                cancel_label="Cancel",
                destructive=True,
                trigger_variant="destructive",
                trigger_icon="trash-2",
                key="manage_bulk_del_dialog",
                width="stretch",
            )
            if bulk_del == "confirm":
                count = delete_posts(selected_ids)
                if st.session_state.get("manage_selected_post_id") in selected_ids:
                    st.session_state["manage_selected_post_id"] = None
                set_flash_toast("Deleted stories", f"Permanently removed {count} story(ies).", variant="warning")
                st.rerun()
        else:
            st.caption("Check rows in the table to enable bulk delete.")

# Selected Story Workbench
stx.separator(label="Story workbench (modify, deload & revisions)", key="manage_sep_bench")

target_id = st.session_state.get("manage_selected_post_id")
target_post = get_post(int(target_id)) if target_id is not None else all_posts[0]
if target_post is None:
    target_post = all_posts[0]
st.session_state["manage_selected_post_id"] = target_post["id"]

picked_wb = stx.combobox(
    "Selected story",
    options=[(f"#{p['id']} · {p['title']} ({p['status']})", str(p["id"])) for p in all_posts],
    value=str(target_post["id"]),
    key="manage_wb_combobox",
)
if picked_wb and int(picked_wb) != target_post["id"]:
    st.session_state["manage_selected_post_id"] = int(picked_wb)
    st.rerun()

wb_left, wb_right = st.columns([1.4, 1], gap="large")
with wb_left:
    stx.card(
        target_post["title"],
        subtitle=target_post["subtitle"] or "No subtitle",
        items=[
            {"label": "Author", "value": target_post["author_name"]},
            {"label": "Topic", "value": target_post["topic"]},
            {"label": "Status", "value": target_post["status"]},
            {"label": "Revision", "value": f"v{target_post['revision']}"},
            {"label": "Reading stats", "value": f"{target_post['word_count']:,} words · {target_post['reading_minutes']} min"},
            {"label": "Updated", "value": format_short_timestamp(target_post["updated_at"])},
        ],
        badge=target_post["status"].title(),
        badge_variant=STATUS_BADGE_VARIANT.get(target_post["status"], "secondary"),
        icon="file-text",
        key=f"manage_card_{target_post['id']}",
    )

    with st.container(horizontal=True, vertical_alignment="center"):
        if stx.button("Read story", icon="book-open", key=f"mg_read_{target_post['id']}", width="content"):
            open_post_for_reading(target_post["id"])
        if stx.button("Modify in studio", icon="edit-3", variant="outline", key=f"mg_edit_{target_post['id']}", width="content"):
            open_post_for_editing(target_post["id"])
        if target_post["status"] != "published" and stx.button(
            "Publish", icon="send", variant="outline", key=f"mg_pub_{target_post['id']}", width="content"
        ):
            set_post_status(target_post["id"], "published")
            set_flash_toast("Published", f"“{target_post['title']}” is now live.")
            st.rerun()
        if target_post["status"] != "draft" and stx.button(
            "Unpublish (draft)",
            icon="file-text",
            variant="outline",
            key=f"mg_draft_{target_post['id']}",
            width="content",
        ):
            set_post_status(target_post["id"], "draft")
            set_flash_toast("Moved to drafts", f"Deloaded “{target_post['title']}” from public feed.", variant="info")
            st.rerun()
        if target_post["status"] != "archived" and stx.button(
            "Archive", icon="archive", variant="ghost", key=f"mg_arch_{target_post['id']}", width="content"
        ):
            set_post_status(target_post["id"], "archived")
            set_flash_toast("Archived", f"Archived “{target_post['title']}”.", variant="info")
            st.rerun()

with wb_right, st.container(border=True):
        st.subheader("Single-story deload", anchor=False)
        slug = target_post["slug"]
        st.download_button(
            "Download Markdown (.md)",
            data=export_post_markdown(target_post),
            file_name=f"{slug}.md",
            mime="text/markdown",
            icon=":material/download:",
            key=f"mg_dl_md_{target_post['id']}",
            width="stretch",
        )
        st.download_button(
            "Download Reader HTML (.html)",
            data=export_post_html(target_post),
            file_name=f"{slug}.html",
            mime="text/html",
            icon=":material/code:",
            key=f"mg_dl_html_{target_post['id']}",
            width="stretch",
        )
        st.download_button(
            "Download JSON (.json)",
            data=export_posts_json([target_post]),
            file_name=f"{slug}.json",
            mime="application/json",
            icon=":material/description:",
            key=f"mg_dl_json_{target_post['id']}",
            width="stretch",
        )
        confirm_single = stx.alert_dialog(
            "Delete permanently",
            title=f"Delete “{target_post['title']}”?",
            description="This removes the story, cover image, and revision history permanently.",
            confirm_label="Delete permanently",
            cancel_label="Cancel",
            destructive=True,
            trigger_variant="destructive",
            trigger_icon="trash-2",
            key=f"mg_del_{target_post['id']}",
            width="stretch",
        )
        if confirm_single == "confirm":
            deleted_title = target_post["title"]
            delete_post(target_post["id"])
            st.session_state["manage_selected_post_id"] = None
            set_flash_toast("Deleted", f"Removed “{deleted_title}”.", variant="warning")
            st.rerun()

# Revision History & Restore
revisions = list_revisions(target_post["id"])
if revisions:
    with st.container(border=True):
        st.subheader(f"Revision history ({len(revisions)})", anchor=False)
        rev_options = [
            (
                f"v{r['revision']} · {r['summary'] or 'Revision'} · {format_short_timestamp(r['edited_at'])}",
                str(r["revision"]),
            )
            for r in revisions
        ]
        r1, r2 = st.columns([2.5, 1], vertical_alignment="bottom")
        with r1:
            picked_rev = stx.select(
                "Inspect revision",
                options=rev_options,
                value=str(revisions[0]["revision"]),
                key=f"mg_rev_sel_{target_post['id']}",
            )
        rev_num = int(picked_rev or revisions[0]["revision"])
        selected_rev = next((r for r in revisions if r["revision"] == rev_num), revisions[0])
        with r2:
            can_restore = selected_rev["revision"] != target_post["revision"]
            if stx.button(
                f"Restore v{selected_rev['revision']}",
                icon="rotate-ccw",
                variant="outline",
                disabled=not can_restore,
                key=f"mg_rev_restore_{target_post['id']}_{selected_rev['revision']}",
                width="stretch",
            ):
                restored = restore_revision(target_post["id"], selected_rev["revision"])
                set_flash_toast(
                    "Revision restored",
                    f"Restored “{restored['title']}” to v{selected_rev['revision']} (saved as v{restored['revision']}).",
                )
                st.rerun()
        st.caption(f"Snapshot title: **{selected_rev['title']}**")
        st.code(selected_rev["content_md"][:800], language="markdown")
