"""Page 1: Discover — Medium-inspired editorial feed, topic filtering, claps, bookmarks, and quick actions."""

from __future__ import annotations

import streamlit as st
import stx

from blog_store import (
    TOPICS,
    clap_post,
    export_post_markdown,
    extract_excerpt,
    format_display_date,
    get_library_stats,
    list_posts,
    toggle_bookmark,
)
from ui_shared import (
    PAGE_MANAGE,
    PAGE_WRITE,
    STATUS_BADGE_VARIANT,
    init_session_defaults,
    open_post_for_editing,
    open_post_for_reading,
    render_cover_image,
    render_flash_toast,
    set_flash_toast,
)

init_session_defaults()
render_flash_toast()

stats = get_library_stats()

# Editorial masthead
head_col, act_col = st.columns([3, 1.4], vertical_alignment="bottom")
with head_col:
    st.title("Folio", anchor=False)
    st.caption(
        "Essays, engineering notes, and craft journals — upload, modify, read, and deload stories in Claude Light."
    )
with act_col, st.container(horizontal=True, horizontal_alignment="right"):
    if stx.button("New story", icon="pen-square", key="disc_btn_new", width="content"):
        open_post_for_editing(None)
    if stx.button(
        "Upload .md",
        icon="upload",
        variant="outline",
        key="disc_btn_upload",
        width="content",
    ):
        st.session_state["write_active_tab"] = "upload"
        st.switch_page(PAGE_WRITE)

# Topic chips strip
topic_chips = [{"label": "All stories", "value": "All", "icon": "sparkles"}] + [
    {"label": topic, "value": topic} for topic in TOPICS
]
picked_topic = stx.prompt_chips(
    topic_chips,
    label="Explore topics",
    key="disc_topic_chips",
)
if picked_topic:
    st.session_state["discover_topic"] = picked_topic

active_topic = st.session_state.get("discover_topic", "All")

# Apply-once filter bar
author_options = stats.get("authors", [])
filter_fields = [
    {
        "name": "query",
        "label": "Search",
        "type": "text",
        "placeholder": "Title, tag, phrase, or author…",
        "span": 2,
    },
    {
        "name": "author",
        "label": "Author",
        "type": "select",
        "options": author_options,
        "include_all": True,
        "all_label": "All writers",
    },
    {
        "name": "sort",
        "label": "Sort by",
        "type": "select",
        "include_all": False,
        "options": [
            ("Latest", "latest"),
            ("Most clapped", "claps"),
            ("Recently modified", "updated"),
            ("Quickest read", "shortest"),
        ],
        "default": "latest",
    },
    {
        "name": "status",
        "label": "Feed scope",
        "type": "select",
        "include_all": False,
        "options": [
            ("Published", "published"),
            ("Include drafts", "all"),
            ("Drafts only", "draft"),
        ],
        "default": "published",
    },
    {
        "name": "bookmarked_only",
        "label": "Saved only",
        "type": "toggle",
        "default": False,
    },
]

applied_filters = stx.filter_bar(
    filter_fields,
    value=st.session_state["discover_filters"],
    title=f"Editorial feed · Topic: {active_topic}",
    apply_label="Apply filters",
    reset_label="Reset",
    key="disc_filter_bar",
)
st.session_state["discover_filters"] = applied_filters

posts = list_posts(
    status=str(applied_filters.get("status") or "published"),
    topic=None if active_topic == "All" else active_topic,
    search=str(applied_filters.get("query") or ""),
    author=str(applied_filters.get("author") or "all"),
    bookmarked_only=bool(applied_filters.get("bookmarked_only")),
    sort_by=str(applied_filters.get("sort") or "latest"),
)

if not posts:
    st.space("small")
    action_clicked = stx.empty_state(
        "No matching stories yet",
        description="Try resetting your topic or search filters, write a fresh essay, or upload a Markdown file.",
        icon="book-open",
        action_label="Write a story",
        action_icon="pen-square",
        key="disc_empty_state",
    )
    if action_clicked:
        open_post_for_editing(None)
    st.stop()

# Featured Hero Story (if first post is featured or published spotlight)
featured_post = posts[0] if posts[0].get("featured") else None
feed_posts = posts[1:] if featured_post is not None else posts

if featured_post is not None:
    stx.separator(label="Featured story", key="disc_sep_featured")
    with st.container(border=True):
        hero_left, hero_right = st.columns([2.2, 1], gap="large")
        with hero_left:
            with st.container(horizontal=True, vertical_alignment="center"):
                stx.badge("Featured", variant="default", icon="sparkles", key=f"feat_b_{featured_post['id']}")
                stx.badge(featured_post["topic"], variant="secondary", key=f"feat_t_{featured_post['id']}")
                if featured_post["status"] != "published":
                    stx.badge(
                        featured_post["status"].title(),
                        variant=STATUS_BADGE_VARIANT.get(featured_post["status"], "secondary"),
                        key=f"feat_s_{featured_post['id']}",
                    )

            st.subheader(featured_post["title"], anchor=False)
            if featured_post["subtitle"]:
                st.markdown(f"*{featured_post['subtitle']}*")
            excerpt = extract_excerpt(featured_post["content_md"], 210)
            if excerpt:
                st.write(excerpt)

            stx.avatar(
                featured_post["author_name"],
                subtitle=(
                    f"{featured_post['author_role']} · "
                    f"{format_display_date(featured_post.get('published_at') or featured_post.get('updated_at'))} · "
                    f"{featured_post['reading_minutes']} min read"
                ),
                size="sm",
                key=f"feat_av_{featured_post['id']}",
            )

            with st.container(horizontal=True, vertical_alignment="center"):
                if stx.button(
                    "Read story",
                    icon="book-open",
                    key=f"feat_read_{featured_post['id']}",
                    width="content",
                ):
                    open_post_for_reading(featured_post["id"])
                if stx.button(
                    f"Clap ({featured_post['claps']})",
                    icon="heart",
                    variant="outline",
                    key=f"feat_clap_{featured_post['id']}",
                    width="content",
                ):
                    clap_post(featured_post["id"])
                    set_flash_toast("Applauded", f"Added a clap to “{featured_post['title']}”.")
                    st.rerun()
                if stx.button(
                    "Saved" if featured_post["bookmarked"] else "Save",
                    icon="bookmark",
                    variant="secondary" if featured_post["bookmarked"] else "outline",
                    key=f"feat_bm_{featured_post['id']}",
                    width="content",
                ):
                    updated = toggle_bookmark(featured_post["id"])
                    msg = "Saved to reading list." if updated and updated["bookmarked"] else "Removed from saved."
                    set_flash_toast("Bookmark updated", msg, variant="info")
                    st.rerun()
                if stx.button(
                    "Modify",
                    icon="edit-3",
                    variant="ghost",
                    key=f"feat_edit_{featured_post['id']}",
                    width="content",
                ):
                    open_post_for_editing(featured_post["id"])
                st.download_button(
                    "Deload .md",
                    data=export_post_markdown(featured_post),
                    file_name=f"{featured_post['slug']}.md",
                    mime="text/markdown",
                    icon=":material/download:",
                    key=f"feat_dl_{featured_post['id']}",
                    width="content",
                )

        with hero_right:
            if featured_post.get("cover_image"):
                render_cover_image(featured_post["cover_image"], featured_post["title"])
            else:
                stx.card(
                    "Edition snapshot",
                    subtitle=f"Revision v{featured_post['revision']}",
                    items=[
                        {"label": "Words", "value": f"{featured_post['word_count']:,}"},
                        {"label": "Read time", "value": f"{featured_post['reading_minutes']} min"},
                        {"label": "Claps", "value": featured_post["claps"]},
                        {"label": "Tags", "value": ", ".join(featured_post["tags"][:3]) or "—"},
                    ],
                    footer="Ready to read, edit, or deload",
                    icon="file-text",
                    key=f"feat_card_{featured_post['id']}",
                )

# Editorial Feed Cards
if feed_posts:
    stx.separator(label=f"Latest stories ({len(feed_posts)})", key="disc_sep_feed")

for post in feed_posts:
    with st.container(border=True):
        meta_col, media_col = st.columns([3.2, 1], gap="medium")
        with meta_col:
            with st.container(horizontal=True, vertical_alignment="center"):
                stx.avatar(
                    post["author_name"],
                    subtitle=f"{format_display_date(post.get('published_at') or post.get('updated_at'))} · {post['reading_minutes']} min read",
                    size="sm",
                    key=f"feed_av_{post['id']}",
                )
                stx.badge(post["topic"], variant="secondary", key=f"feed_topic_{post['id']}")
                if post["status"] != "published":
                    stx.badge(
                        post["status"].title(),
                        variant=STATUS_BADGE_VARIANT.get(post["status"], "secondary"),
                        key=f"feed_status_{post['id']}",
                    )

            st.subheader(post["title"], anchor=False)
            if post["subtitle"]:
                st.caption(post["subtitle"])
            excerpt = extract_excerpt(post["content_md"], 180)
            if excerpt:
                st.write(excerpt)

            if post["tags"]:
                with st.container(horizontal=True):
                    for idx, tag in enumerate(post["tags"][:4]):
                        stx.badge(f"#{tag}", variant="outline", key=f"feed_tag_{post['id']}_{idx}")

            with st.container(horizontal=True, vertical_alignment="center"):
                if stx.button(
                    "Read story",
                    icon="book-open",
                    key=f"feed_read_{post['id']}",
                    width="content",
                ):
                    open_post_for_reading(post["id"])
                if stx.button(
                    f"Clap ({post['claps']})",
                    icon="heart",
                    variant="outline",
                    key=f"feed_clap_{post['id']}",
                    width="content",
                ):
                    clap_post(post["id"])
                    set_flash_toast("Applauded", f"Clapped for “{post['title']}”.")
                    st.rerun()
                if stx.button(
                    "Saved" if post["bookmarked"] else "Save",
                    icon="bookmark",
                    variant="secondary" if post["bookmarked"] else "outline",
                    key=f"feed_bm_{post['id']}",
                    width="content",
                ):
                    toggle_bookmark(post["id"])
                    st.rerun()
                if stx.button(
                    "Modify",
                    icon="edit-3",
                    variant="ghost",
                    key=f"feed_edit_{post['id']}",
                    width="content",
                ):
                    open_post_for_editing(post["id"])
                st.download_button(
                    "Deload .md",
                    data=export_post_markdown(post),
                    file_name=f"{post['slug']}.md",
                    mime="text/markdown",
                    icon=":material/download:",
                    key=f"feed_dl_{post['id']}",
                    width="content",
                )

        with media_col:
            if post.get("cover_image"):
                render_cover_image(post["cover_image"], post["title"])
            else:
                stx.metric_card(
                    "Story stats",
                    f"{post['reading_minutes']} min",
                    description=f"{post['word_count']:,} words · v{post['revision']}",
                    icon="book-open",
                    key=f"feed_metric_{post['id']}",
                )

st.space("small")
with st.container(horizontal=True, horizontal_alignment="right"):
    if stx.button(
        "Open library & bulk deload",
        icon="layers",
        variant="outline",
        key="disc_btn_manage",
        width="content",
    ):
        st.switch_page(PAGE_MANAGE)
