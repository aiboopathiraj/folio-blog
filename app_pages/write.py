"""Page 3: Write & upload — compose new stories, modify existing blogs with live preview, or upload files."""

from __future__ import annotations

import json
from typing import Any

import streamlit as st
import stx

from blog_store import (
    TOPICS,
    VALID_STATUSES,
    create_post,
    estimate_reading_stats,
    extract_excerpt,
    get_post,
    list_posts,
    parse_tags,
    parse_uploaded_blog,
    save_cover_image,
    update_post,
)
from ui_shared import (
    PAGE_READ,
    init_session_defaults,
    open_post_for_editing,
    open_post_for_reading,
    render_cover_image,
    render_flash_toast,
    set_flash_toast,
)

init_session_defaults()
st.session_state.setdefault("write_active_tab", "editor")
st.session_state.setdefault("write_view_mode", "split")
render_flash_toast()

SAMPLE_TEMPLATE_MD = """---
title: "Designing Calm Developer Tools"
subtitle: "Notes on warm light palettes, clean hierarchy, and instant keyboard flows."
author: "Ada Lovelace"
author_role: "Editorial Contributor"
topic: "Design"
tags: [design, tools, claude-light]
status: "published"
---

Great tools respect the user's visual attention. Instead of competing with bright neon borders,
a warm paper canvas lets content take center stage.

### Key Principles

- Keep actions predictable and reversible.
- Make Markdown portable with clean frontmatter.
- Let typography carry hierarchy.
"""

st.title("Editorial Studio", anchor=False)
st.caption("Write a new Medium-style story, modify any existing post, or upload Markdown/JSON files.")

active_tab = stx.tabs(
    [
        {"label": "Write & modify story", "value": "editor", "icon": "pen-square"},
        {"label": "Upload blog files", "value": "upload", "icon": "upload"},
    ],
    value=st.session_state["write_active_tab"],
    label="Studio mode",
    key="write_studio_tabs",
)
st.session_state["write_active_tab"] = active_tab

if active_tab == "editor":
    all_posts = list_posts(status="all", sort_by="updated")
    editing_id = st.session_state.get("editing_post_id")
    editing_post = get_post(int(editing_id)) if editing_id is not None else None
    if editing_id is not None and editing_post is None:
        st.session_state["editing_post_id"] = None
        editing_id = None

    # Target selector (Create new vs Modify existing)
    sel_col, mode_col, new_col = st.columns([2.4, 1.8, 0.9], vertical_alignment="bottom")
    with sel_col:
        target_options = [("Create a new story", "new")] + [
            (f"Modify: {p['title']} (v{p['revision']} · {p['status']})", str(p["id"]))
            for p in all_posts
        ]
        current_target_val = str(editing_post["id"]) if editing_post else "new"
        chosen_target = stx.select(
            "Story target",
            options=target_options,
            value=current_target_val,
            key="write_target_select",
        )
        if chosen_target != current_target_val:
            open_post_for_editing(None if chosen_target == "new" else int(chosen_target))

    with mode_col:
        view_mode = stx.toggle_group(
            "Workspace view",
            [("Split", "split"), ("Write only", "write"), ("Preview", "preview")],
            value=st.session_state["write_view_mode"],
            key="write_view_toggle",
        )
        st.session_state["write_view_mode"] = view_mode or "split"

    with new_col:
        if editing_post is not None and stx.button(
            "New blank",
            icon="plus",
            variant="outline",
            key="write_btn_reset_new",
            width="stretch",
        ):
            open_post_for_editing(None)

    scope = f"{editing_post['id'] if editing_post else 'new'}_{st.session_state['editor_nonce']}"

    init_title = editing_post["title"] if editing_post else ""
    init_subtitle = editing_post["subtitle"] if editing_post else ""
    init_author = editing_post["author_name"] if editing_post else st.session_state["writer_name"]
    init_role = editing_post["author_role"] if editing_post else st.session_state["writer_role"]
    init_topic = editing_post["topic"] if editing_post and editing_post["topic"] in TOPICS else TOPICS[0]
    init_tags = ", ".join(editing_post["tags"]) if editing_post else ""
    init_status = editing_post["status"] if editing_post else "published"
    init_featured = bool(editing_post["featured"]) if editing_post else False
    init_cover = editing_post["cover_image"] if editing_post else ""
    init_body = editing_post["content_md"] if editing_post else ""

    if editing_post:
        stx.alert(
            f"Modifying story #{editing_post['id']} (currently v{editing_post['revision']} · {editing_post['status']})",
            description="Every save creates a new version snapshot so you can roll back anytime in Manage & deload.",
            variant="info",
            key=f"ed_banner_{scope}",
        )

    def _render_editor_inputs() -> dict[str, Any]:
        title_val = stx.input(
            "Story title",
            value=init_title,
            placeholder="Write a compelling headline…",
            required=True,
            key=f"ed_title_{scope}",
        )
        subtitle_val = stx.input(
            "Subtitle / standfirst",
            value=init_subtitle,
            placeholder="One crisp sentence framing why this story matters…",
            key=f"ed_sub_{scope}",
        )

        m1, m2, m3 = st.columns([1.2, 1.2, 1])
        with m1:
            author_val = stx.input("Author", value=init_author, key=f"ed_author_{scope}")
        with m2:
            role_val = stx.input("Author role", value=init_role, key=f"ed_role_{scope}")
        with m3:
            topic_val = stx.select("Topic", options=list(TOPICS), value=init_topic, key=f"ed_topic_{scope}")

        t1, t2, t3 = st.columns([1.6, 1.4, 1], vertical_alignment="bottom")
        with t1:
            tags_val = stx.input(
                "Tags (comma-separated)",
                value=init_tags,
                placeholder="ai, design, architecture",
                key=f"ed_tags_{scope}",
            )
        with t2:
            status_val = stx.toggle_group(
                "Publication status",
                [(s.title(), s) for s in VALID_STATUSES],
                value=init_status,
                key=f"ed_status_{scope}",
            )
        with t3:
            feat_val = stx.switch(
                "Featured spotlight",
                value=init_featured,
                key=f"ed_feat_{scope}",
            )

        body_val = stx.textarea(
            "Story content (Markdown)",
            value=init_body,
            rows=16,
            placeholder="Tell your story in Markdown… (# headings, > quotes, ```code```, lists, tables)",
            helper="Supports GitHub-flavored Markdown, code blocks, tables, and blockquotes.",
            key=f"ed_body_{scope}",
        )
        wc, mins = estimate_reading_stats(body_val)
        st.caption(f"Live metrics: **{wc:,} words** · ~**{mins} min read**")

        with st.expander("Cover image & revision notes", icon=":material/image:", expanded=False):
            cover_url_val = stx.input(
                "Cover image URL or stored path",
                value=init_cover,
                placeholder="https://… or upload an image file below",
                key=f"ed_cover_url_{scope}",
            )
            uploaded_cover = st.file_uploader(
                "Upload cover image (.png, .jpg, .webp)",
                type=["png", "jpg", "jpeg", "webp"],
                key=f"ed_cover_file_{scope}",
            )
            clear_cover = False
            if init_cover:
                clear_cover = stx.checkbox(
                    "Remove existing cover image",
                    value=False,
                    key=f"ed_clear_cover_{scope}",
                )
            rev_note_val = stx.input(
                "Revision note",
                value="Updated draft" if editing_post else "Initial publish",
                placeholder="Briefly describe what changed…",
                key=f"ed_rev_note_{scope}",
            )

        return {
            "title": title_val,
            "subtitle": subtitle_val,
            "author_name": author_val,
            "author_role": role_val,
            "topic": topic_val or TOPICS[0],
            "tags": parse_tags(tags_val),
            "status": status_val or "published",
            "featured": bool(feat_val),
            "content_md": body_val,
            "cover_url": cover_url_val,
            "uploaded_cover": uploaded_cover,
            "clear_cover": clear_cover,
            "revision_note": rev_note_val,
        }

    def _render_preview_pane(draft: dict[str, Any]) -> None:
        with st.container(border=True):
            st.caption("LIVE MEDIUM READER PREVIEW")
            with st.container(horizontal=True):
                stx.badge(str(draft["topic"]), variant="secondary", key=f"prev_top_{scope}")
                stx.badge(str(draft["status"]).title(), variant="outline", key=f"prev_st_{scope}")
            preview_title = str(draft["title"]).strip() or "Untitled story"
            st.header(preview_title, anchor=False)
            if str(draft["subtitle"]).strip():
                st.markdown(f"*{draft['subtitle']}*")
            wc, mins = estimate_reading_stats(str(draft["content_md"]))
            stx.avatar(
                str(draft["author_name"] or "Writer"),
                subtitle=f"{draft['author_role']} · {mins} min read · {wc:,} words",
                size="sm",
                key=f"prev_av_{scope}",
            )
            stx.separator(key=f"prev_sep_{scope}")
            up_cover = form_data["uploaded_cover"]
            if up_cover is not None:
                st.image(
                    up_cover.getvalue(),
                    alt=f"Cover preview for {preview_title}",
                    width="stretch",
                )
            elif not draft["clear_cover"] and str(draft["cover_url"]).strip():
                render_cover_image(str(draft["cover_url"]), preview_title)
            body_text = str(draft["content_md"]).strip()
            if body_text:
                st.markdown(body_text)
            else:
                st.caption("Start typing Markdown on the left to preview your Medium layout live.")

    if st.session_state["write_view_mode"] == "split":
        col_edit, col_prev = st.columns([1.15, 1], gap="large")
        with col_edit:
            form_data = _render_editor_inputs()
        with col_prev:
            _render_preview_pane(form_data)
    elif st.session_state["write_view_mode"] == "write":
        form_data = _render_editor_inputs()
    else:
        # Render inputs inside an expander or hidden? Keep values synced by reading inputs first,
        # or render preview above compact inputs so user can still edit!
        form_data = _render_editor_inputs()
        st.space("small")
        _render_preview_pane(form_data)

    # Save / Publish / Draft Action Row
    stx.separator(key=f"ed_sep_save_{scope}")
    with st.container(horizontal=True, vertical_alignment="center"):
        primary_label = "Save modifications" if editing_post else "Publish / save story"
        save_primary = stx.button(
            primary_label,
            icon="check",
            key=f"ed_btn_save_{scope}",
            width="content",
        )
        save_draft = stx.button(
            "Save as draft",
            icon="save",
            variant="outline",
            key=f"ed_btn_draft_{scope}",
            width="content",
        )
        if editing_post is not None and stx.button(
            "View in reader",
            icon="book-open",
            variant="ghost",
            key=f"ed_btn_view_{scope}",
            width="content",
        ):
            open_post_for_reading(editing_post["id"])

    if save_primary or save_draft:
        target_status = "draft" if save_draft else str(form_data["status"])
        title_clean = str(form_data["title"]).strip()
        body_clean = str(form_data["content_md"]).strip()
        if not title_clean:
            stx.alert("Title required", description="Please enter a headline before saving.", variant="warning", key="ed_err_title")
        elif not body_clean:
            stx.alert("Body required", description="Please write some Markdown content before saving.", variant="warning", key="ed_err_body")
        else:
            cover_to_save = ""
            up_cover = form_data["uploaded_cover"]
            if up_cover is not None:
                cover_to_save = save_cover_image(up_cover.name, up_cover.getvalue())
            elif not form_data["clear_cover"]:
                cover_to_save = str(form_data["cover_url"]).strip()

            tags_list: list[str] = list(form_data["tags"])
            if editing_post is not None:
                saved = update_post(
                    editing_post["id"],
                    title=title_clean,
                    subtitle=str(form_data["subtitle"]),
                    author_name=str(form_data["author_name"]),
                    author_role=str(form_data["author_role"]),
                    topic=str(form_data["topic"]),
                    tags=tags_list,
                    cover_image=cover_to_save,
                    content_md=body_clean,
                    status=target_status,
                    featured=bool(form_data["featured"]),
                    revision_note=str(form_data["revision_note"] or "Modified in studio"),
                )
                set_flash_toast(
                    "Story modified",
                    f"Saved “{saved['title']}” (v{saved['revision']} · {saved['status']}).",
                )
            else:
                saved = create_post(
                    title=title_clean,
                    subtitle=str(form_data["subtitle"]),
                    author_name=str(form_data["author_name"]),
                    author_role=str(form_data["author_role"]),
                    topic=str(form_data["topic"]),
                    tags=tags_list,
                    cover_image=cover_to_save,
                    content_md=body_clean,
                    status=target_status,
                    featured=bool(form_data["featured"]),
                    revision_note=str(form_data["revision_note"] or "Initial story"),
                )
                set_flash_toast(
                    "Story saved",
                    f"Created “{saved['title']}” ({saved['status']}).",
                )
            st.session_state["selected_post_id"] = saved["id"]
            st.session_state["editing_post_id"] = saved["id"]
            st.session_state["editor_nonce"] = int(st.session_state.get("editor_nonce", 0)) + 1
            st.switch_page(PAGE_READ)

else:
    # Tab 2: Upload blog files (.md, .markdown, .txt, .json) or paste raw Markdown
    up_left, up_right = st.columns([1.8, 1], gap="large")

    with up_left:
        uploaded_files = st.file_uploader(
            "Upload blog files (.md, .markdown, .txt, .json)",
            type=["md", "markdown", "txt", "json"],
            accept_multiple_files=True,
            key="upload_blog_files",
        )

        status_override = stx.toggle_group(
            "Import status handling",
            [
                ("Use file status", "keep"),
                ("Publish all", "published"),
                ("Import as drafts", "draft"),
            ],
            value="keep",
            key="upload_status_override",
        )

        parsed_candidates: list[dict] = []
        parse_errors: list[str] = []
        if uploaded_files:
            for uf in uploaded_files:
                try:
                    items = parse_uploaded_blog(uf.name, uf.getvalue())
                    for item in items:
                        if status_override in ("published", "draft"):
                            item["status"] = status_override
                        item["_source_file"] = uf.name
                        parsed_candidates.append(item)
                except (ValueError, json.JSONDecodeError, OSError) as exc:
                    parse_errors.append(f"{uf.name}: {exc}")

        if parse_errors:
            stx.alert(
                "Some files could not be parsed",
                description="\n".join(parse_errors),
                variant="destructive",
                key="upload_parse_err",
            )

        if parsed_candidates:
            st.subheader(f"Ready to import ({len(parsed_candidates)} stories)", anchor=False)
            preview_rows = [
                {
                    "file": item["_source_file"],
                    "title": item["title"],
                    "author": item["author_name"],
                    "topic": item["topic"],
                    "status": item["status"],
                    "excerpt": extract_excerpt(item["content_md"], 65),
                }
                for item in parsed_candidates
            ]
            stx.data_grid(
                preview_rows,
                [
                    {"key": "file", "label": "Source"},
                    {"key": "title", "label": "Title"},
                    {"key": "author", "label": "Author"},
                    {"key": "topic", "label": "Topic"},
                    {"key": "status", "label": "Status"},
                ],
                paginated=False,
                key="upload_preview_grid",
            )
            if stx.button(
                f"Upload {len(parsed_candidates)} blog(s) to Folio",
                icon="upload",
                key="upload_btn_commit",
                width="content",
            ):
                created_ids: list[int] = []
                for item in parsed_candidates:
                    created = create_post(
                        title=item["title"],
                        subtitle=item["subtitle"],
                        author_name=item["author_name"],
                        author_role=item["author_role"],
                        topic=item["topic"],
                        tags=item["tags"],
                        cover_image=item["cover_image"],
                        content_md=item["content_md"],
                        status=item["status"],
                        featured=item["featured"],
                        revision_note=f"Uploaded from {item['_source_file']}",
                    )
                    created_ids.append(created["id"])
                set_flash_toast(
                    "Upload complete",
                    f"Imported {len(created_ids)} story(ies) into Folio.",
                )
                if len(created_ids) == 1:
                    open_post_for_reading(created_ids[0])
                else:
                    st.rerun()

        stx.separator(label="Or paste Markdown with optional frontmatter", key="upload_sep_paste")
        pasted_md = stx.textarea(
            "Paste raw Markdown",
            value="",
            rows=8,
            placeholder="---\ntitle: My Essay\ntopic: Essays\ntags: [writing, craft]\n---\n\nWrite here…",
            key="upload_paste_md",
        )
        if stx.button("Upload pasted Markdown", icon="file-plus", variant="outline", key="upload_btn_paste", width="content"):
            if not pasted_md.strip():
                stx.alert("Nothing to upload", description="Paste Markdown content above first.", variant="warning", key="upload_paste_empty")
            else:
                parsed = parse_uploaded_blog("pasted-story.md", pasted_md.encode("utf-8"))
                item = parsed[0]
                if status_override in ("published", "draft"):
                    item["status"] = status_override
                created = create_post(
                    title=item["title"],
                    subtitle=item["subtitle"],
                    author_name=item["author_name"],
                    author_role=item["author_role"],
                    topic=item["topic"],
                    tags=item["tags"],
                    cover_image=item["cover_image"],
                    content_md=item["content_md"],
                    status=item["status"],
                    featured=item["featured"],
                    revision_note="Uploaded via pasted Markdown",
                )
                set_flash_toast("Story uploaded", f"Published “{created['title']}” from pasted Markdown.")
                open_post_for_reading(created["id"])

    with up_right:
        stx.card(
            "Supported upload formats",
            subtitle="Zero-lock-in Markdown & JSON imports",
            body=(
                "Drop one or multiple `.md`, `.markdown`, `.txt`, or Folio `.json` files. "
                "YAML frontmatter (`title`, `subtitle`, `author`, `topic`, `tags`, `status`) is parsed automatically; "
                "plain files infer the title from the first `# Heading`."
            ),
            items=[
                {"label": "Markdown", "value": ".md / .markdown"},
                {"label": "Plain text", "value": ".txt"},
                {"label": "Bundles", "value": ".json (single or array)"},
            ],
            badge="Batch Ready",
            badge_variant="success",
            icon="upload",
            key="upload_help_card",
        )
        st.download_button(
            "Download sample .md template",
            data=SAMPLE_TEMPLATE_MD,
            file_name="sample-folio-story.md",
            mime="text/markdown",
            icon=":material/download:",
            key="upload_dl_template",
            width="stretch",
        )
