"""Unit and AppTest integration suite for Folio Medium-style Streamlit + streamlit-stx blog."""

from __future__ import annotations

import importlib
import io
import json
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import stx

import blog_store


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_blogs.db"
    monkeypatch.setenv("BLOG_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BLOG_DB_PATH", str(db_file))
    return db_file


def test_claude_light_theme_alignment() -> None:
    cfg_path = ROOT / ".streamlit" / "config.toml"
    assert cfg_path.is_file()
    cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    theme = cfg["theme"]
    claude = stx.get_theme("claude")
    assert claude["mode"] == "light"
    assert theme["base"] == "light"
    assert theme["primaryColor"].lower() == claude["preview"]["primary"].lower()
    assert theme["backgroundColor"].lower() == claude["preview"]["bg"].lower()
    assert theme["secondaryBackgroundColor"].lower() == claude["preview"]["card"].lower()
    assert theme["textColor"].lower() == claude["preview"]["fg"].lower()
    assert "dark" not in theme


def test_seed_create_modify_restore_and_delete(isolated_db: Path) -> None:
    blog_store.init_db()
    seeded = blog_store.list_posts(status="all")
    assert len(seeded) == 4

    # Create
    created = blog_store.create_post(
        title="Testing Local-First Publishing",
        subtitle="Fast SQLite + Markdown workflows",
        author_name="Test Writer",
        topic="Engineering",
        tags=["sqlite", "python"],
        content_md="First draft body with enough words to test stats.",
        status="draft",
        featured=False,
    )
    assert created["revision"] == 1
    assert created["status"] == "draft"
    assert created["published_at"] is None
    assert created["tags"] == ["sqlite", "python"]

    # Modify -> creates v2 and sets published_at when published
    modified = blog_store.update_post(
        created["id"],
        title="Testing Local-First Publishing (Updated)",
        subtitle="Now published!",
        author_name="Test Writer",
        topic="Engineering",
        tags=["sqlite", "python", "medium"],
        content_md="Updated body with **rich** Markdown content.",
        status="published",
        revision_note="Published with revised body",
    )
    assert modified["revision"] == 2
    assert modified["status"] == "published"
    assert modified["published_at"] is not None

    revisions = blog_store.list_revisions(created["id"])
    assert [r["revision"] for r in revisions] == [2, 1]

    # Restore v1 -> creates v3 with v1 text
    restored = blog_store.restore_revision(created["id"], 1)
    assert restored["revision"] == 3
    assert restored["title"] == "Testing Local-First Publishing"
    assert "First draft body" in restored["content_md"]

    # Clap + bookmark + status change (deload from public feed)
    clapped = blog_store.clap_post(created["id"], amount=5)
    assert clapped is not None and clapped["claps"] == 5
    bm = blog_store.toggle_bookmark(created["id"])
    assert bm is not None and bm["bookmarked"] is True
    drafted = blog_store.set_post_status(created["id"], "draft")
    assert drafted["status"] == "draft"

    # Delete
    assert blog_store.delete_post(created["id"]) is True
    assert blog_store.get_post(created["id"]) is None

    # Deleting all posts should not re-seed on subsequent init_db()
    remaining_ids = [p["id"] for p in blog_store.list_posts(status="all")]
    assert blog_store.delete_posts(remaining_ids) == len(remaining_ids)
    blog_store.init_db()
    assert blog_store.list_posts(status="all") == []


def test_upload_parsing_and_deload_roundtrip(isolated_db: Path, tmp_path: Path) -> None:
    md_with_frontmatter = (
        b"---\n"
        b'title: "Modular Markdown Essays"\n'
        b'subtitle: "Clean frontmatter extraction"\n'
        b'author: "Samira Khan"\n'
        b'topic: "Essays"\n'
        b"tags: [writing, markdown]\n"
        b'status: "published"\n'
        b"---\n\n"
        b"Body paragraph with `inline code` and details.\n"
    )
    parsed_fm = blog_store.parse_uploaded_blog("modular.md", md_with_frontmatter)
    assert len(parsed_fm) == 1
    assert parsed_fm[0]["title"] == "Modular Markdown Essays"
    assert parsed_fm[0]["author_name"] == "Samira Khan"
    assert parsed_fm[0]["tags"] == ["writing", "markdown"]

    plain_md = b"# Plain Heading Title\n\nFirst body paragraph explaining the concept."
    parsed_plain = blog_store.parse_uploaded_blog("plain.md", plain_md)
    assert parsed_plain[0]["title"] == "Plain Heading Title"
    assert "First body paragraph" in parsed_plain[0]["content_md"]

    post = blog_store.create_post(**parsed_fm[0])

    # Deload Markdown round-trip
    exported_md = blog_store.export_post_markdown(post)
    reparsed = blog_store.parse_uploaded_blog(f"{post['slug']}.md", exported_md.encode("utf-8"))
    assert reparsed[0]["title"] == post["title"]
    assert reparsed[0]["topic"] == post["topic"]
    assert reparsed[0]["tags"] == post["tags"]

    # Deload HTML check (XSS-safe + Claude Light palette)
    html_out = blog_store.export_post_html(post)
    assert "#FAF9F5" in html_out
    assert post["title"] in html_out

    # Deload ZIP + JSON bundle check
    zip_bytes = blog_store.export_posts_zip([post])
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = zf.namelist()
        assert f"{post['slug']}.md" in names
        assert "manifest.json" in names
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert len(manifest["posts"]) == 1

    # Cover image orphan cleanup on delete
    cover = blog_store.save_cover_image("hero.png", b"\x89PNG\r\n\x1a\nfake")
    assert Path(cover).is_file()
    updated = blog_store.update_post(
        post["id"],
        title=post["title"],
        cover_image=cover,
        content_md=post["content_md"],
    )
    assert Path(updated["cover_image"]).is_file()
    blog_store.delete_post(post["id"])
    assert not Path(cover).exists()


@pytest.mark.parametrize(
    "script_rel",
    [
        "app.py",
        "app_pages/discover.py",
        "app_pages/read.py",
        "app_pages/write.py",
        "app_pages/manage.py",
    ],
)
def test_apptest_pages_render_without_exception(isolated_db: Path, script_rel: str) -> None:
    blog_store.init_db()
    at = AppTest.from_file(str(ROOT / script_rel), default_timeout=15).run()
    assert not at.exception, f"{script_rel} raised: {at.exception}"


def test_fastapi_health_and_stx_mount(isolated_db: Path) -> None:
    import streamlit as st

    sys.modules.pop("app", None)
    app_mod = importlib.import_module("app")

    assert hasattr(app_mod, "app")
    assert hasattr(app_mod, "api")
    assert isinstance(app_mod.app, st.App)

    with TestClient(app_mod.app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["status"] == "ok"
        assert payload["service"] == "folio-blog"
        assert payload["theme"] == "claude-light"
        assert payload["posts"] == 4
        assert payload["published"] == 3
        assert payload["drafts"] == 1

        healthz = client.get("/healthz")
        assert healthz.status_code == 200
        assert healthz.json()["status"] == "ok"

        docs = client.get("/docs")
        assert docs.status_code == 200
