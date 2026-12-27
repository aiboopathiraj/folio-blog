"""SQLite persistence, Markdown frontmatter upload parsing, revision history, and deload exporters."""

from __future__ import annotations

import html
import importlib
import io
import json
import math
import os
import re
import sqlite3
import uuid
import zipfile
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
VALID_STATUSES = ("published", "draft", "archived")
TOPICS = ("Engineering", "AI & Systems", "Design", "Product", "Essays", "Culture")

SEED_POSTS: list[dict[str, Any]] = [
    {
        "title": "Why Warm Paper Beats Pure White in Long-Form Reading",
        "subtitle": "Designing calm editorial typography and terracotta accents for focused reading sessions.",
        "author_name": "Elena Rostova",
        "author_role": "Staff Design Engineer",
        "topic": "Design",
        "tags": ["typography", "editorial-ux", "claude-light"],
        "status": "published",
        "featured": True,
        "claps": 428,
        "bookmarked": True,
        "content_md": (
            "Great reading interfaces get out of the way. When you stare at `#FFFFFF` at full brightness "
            "for twenty minutes, eye strain creeps in before the third section header.\n\n"
            "### Warmth Without Noise\n\n"
            "Shifting the page canvas just a hair toward warm alabaster (`#FAF9F5`) while keeping "
            "cards crisp (`#FFFFFF`) creates effortless spatial hierarchy without drop-shadow clutter.\n\n"
            "1. **Serif headings** establish an editorial cadence reminiscent of print journals.\n"
            "2. **Restrained terracotta accents** (`#D97757`) guide attention to primary actions.\n"
            "3. **Generous line height** gives dense technical prose room to breathe.\n\n"
            "> Typography is what language looks like when you care whether the reader finishes the paragraph.\n\n"
            "Try clicking **Edit / Modify** or **Deload (.md)** on any story here to see the full publishing lifecycle."
        ),
    },
    {
        "title": "Building Hybrid Search Pipelines That Stay Fast Under Load",
        "subtitle": "Combining dense semantic vectors with incremental BM25 and reciprocal rank fusion.",
        "author_name": "Marcus Vance",
        "author_role": "Principal Systems Architect",
        "topic": "AI & Systems",
        "tags": ["search", "rag", "bm25", "architecture"],
        "status": "published",
        "featured": False,
        "claps": 312,
        "bookmarked": False,
        "content_md": (
            "Pure vector search excels at paraphrased intent, yet struggles on exact error codes, "
            "identifiers, and deployment tags like `v2.4.1` or `ERR_POOL_EXHAUSTED`.\n\n"
            "### Reciprocal Rank Fusion in Practice\n\n"
            "```python\n"
            "def rrf_score(dense_rank: int | None, sparse_rank: int | None, k: int = 60) -> float:\n"
            "    score = 0.0\n"
            "    if dense_rank is not None:\n"
            "        score += 1.0 / (k + dense_rank)\n"
            "    if sparse_rank is not None:\n"
            "        score += 1.0 / (k + sparse_rank)\n"
            "    return score\n"
            "```\n\n"
            "Pre-filtering metadata before scoring prevents high-volume background noise from drowning "
            "out the exact deployment window where a regression began."
        ),
    },
    {
        "title": "Zero-Friction Publishing: Markdown Frontmatter as a Source of Truth",
        "subtitle": "How portable `.md` files make uploading, modifying, and deloading essays effortless.",
        "author_name": "Priya Nair",
        "author_role": "Developer Experience Lead",
        "topic": "Engineering",
        "tags": ["markdown", "cms", "portability", "workflow"],
        "status": "published",
        "featured": False,
        "claps": 195,
        "bookmarked": True,
        "content_md": (
            "Writers should never feel locked inside a proprietary database. Every story in Folio "
            "can be **uploaded** from local `.md` files with YAML frontmatter, **modified** inline "
            "with automatic revision snapshots, and **deloaded** back to clean Markdown or HTML.\n\n"
            "| Action | Format | Benefit |\n"
            "| --- | --- | --- |\n"
            "| Upload | `.md`, `.txt`, `.json` | Instant metadata parsing |\n"
            "| Modify | Live Editor + Revisions | Safe rollback anytime |\n"
            "| Deload | `.md`, `.html`, `.zip` | Zero vendor lock-in |\n\n"
            "Keep your drafts portable and your publishing flow calm."
        ),
    },
    {
        "title": "Notes on Craft: Why Small Teams Ship Cleaner Products",
        "subtitle": "Working notes on cutting scope, tightening feedback loops, and editing ruthlessly.",
        "author_name": "Elena Rostova",
        "author_role": "Staff Design Engineer",
        "topic": "Product",
        "tags": ["craft", "product", "draft-notes"],
        "status": "draft",
        "featured": False,
        "claps": 14,
        "bookmarked": False,
        "content_md": (
            "Most product bloat starts as a polite compromise. When three stakeholders each ask for "
            "one small toggle, the interface quietly loses its point of view.\n\n"
            "### Draft Checklist\n\n"
            "- [x] Tighten the opening hook\n"
            "- [ ] Add a concrete case study from last quarter's launch\n"
            "- [ ] Publish once reviewed in the editor\n"
        ),
    },
]


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def get_data_dir() -> Path:
    env_dir = os.environ.get("BLOG_DATA_DIR")
    base = Path(env_dir) if env_dir else ROOT_DIR / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_db_path() -> Path:
    env_db = os.environ.get("BLOG_DB_PATH")
    if env_db:
        path = Path(env_db)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return get_data_dir() / "blogs.db"


def get_covers_dir() -> Path:
    covers = get_db_path().parent / "covers"
    covers.mkdir(parents=True, exist_ok=True)
    return covers


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned[:72] or f"story-{uuid.uuid4().hex[:6]}"


def estimate_reading_stats(content_md: str) -> tuple[int, int]:
    words = re.findall(r"\S+", content_md or "")
    word_count = len(words)
    minutes = max(1, math.ceil(word_count / 220)) if word_count else 1
    return word_count, minutes


def extract_excerpt(content_md: str, limit: int = 165) -> str:
    for raw_line in (content_md or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ">", "```", "|", "- ", "* ", "1.")):
            continue
        plain = re.sub(r"`([^`]+)`", r"\1", line)
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
        plain = re.sub(r"[*_~]", "", plain).strip()
        if plain:
            if len(plain) <= limit:
                return plain
            return plain[: limit - 1].rstrip() + "…"
    return ""


def format_display_date(iso_ts: str | None) -> str:
    if not iso_ts:
        return "Unpublished"
    try:
        dt = datetime.fromisoformat(str(iso_ts))
        return dt.strftime("%b %d, %Y")
    except ValueError:
        return str(iso_ts)[:10]


def format_short_timestamp(iso_ts: str | None) -> str:
    if not iso_ts:
        return "—"
    try:
        dt = datetime.fromisoformat(str(iso_ts))
        return dt.strftime("%b %d, %Y · %H:%M")
    except ValueError:
        return str(iso_ts)[:16]


def parse_tags(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set)):
        items = [str(x).strip() for x in raw]
    else:
        text = str(raw).strip()
        if text.startswith("[") and text.endswith("]"):
            text = text[1:-1]
        items = [part.strip().strip("\"'") for part in text.split(",")]
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        norm = item.lower().lstrip("#")
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result[:8]


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse lightweight YAML frontmatter (`--- ... ---`) without external YAML deps."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text

    meta: dict[str, Any] = {}
    current_list_key: str | None = None
    for raw_line in lines[1:end_idx]:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key:
            existing = meta.setdefault(current_list_key, [])
            if isinstance(existing, list):
                existing.append(stripped[2:].strip().strip("\"'"))
            continue
        if ":" in raw_line:
            key, val = raw_line.split(":", 1)
            k = key.strip().lower()
            v = val.strip()
            current_list_key = None
            if not v:
                meta[k] = []
                current_list_key = k
            elif v.startswith("[") and v.endswith("]"):
                meta[k] = parse_tags(v)
            elif v.lower() in ("true", "false"):
                meta[k] = v.lower() == "true"
            else:
                meta[k] = v.strip("\"'")

    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    return meta, body


def parse_uploaded_blog(filename: str, raw_bytes: bytes) -> list[dict[str, Any]]:
    """Parse uploaded `.md`, `.markdown`, `.txt`, or `.json` file into normalized post payloads."""
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        raise ValueError(f"'{filename}' is empty.")

    ext = Path(filename).suffix.lower()
    if ext == ".json":
        payload = json.loads(text)
        if isinstance(payload, dict) and isinstance(payload.get("posts"), list):
            raw_items = payload["posts"]
        elif isinstance(payload, list):
            raw_items = payload
        elif isinstance(payload, dict):
            raw_items = [payload]
        else:
            raise ValueError(f"'{filename}': expected a JSON object or list of blog posts.")

        parsed: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_items):
            if not isinstance(item, dict):
                raise TypeError(f"'{filename}' item {idx + 1}: expected a JSON object.")
            title = str(item.get("title") or "").strip()
            body = str(item.get("content_md") or item.get("body") or item.get("content") or "").strip()
            if not title and not body:
                raise ValueError(f"'{filename}' item {idx + 1}: missing title and content.")
            status = str(item.get("status") or "published").lower()
            if status not in VALID_STATUSES:
                status = "published"
            topic = str(item.get("topic") or "Essays").strip() or "Essays"
            parsed.append(
                {
                    "title": title or f"Imported Story {idx + 1}",
                    "subtitle": str(item.get("subtitle") or "").strip() or extract_excerpt(body, 120),
                    "author_name": str(item.get("author_name") or item.get("author") or "Guest Writer").strip(),
                    "author_role": str(item.get("author_role") or "Contributor").strip(),
                    "topic": topic,
                    "tags": parse_tags(item.get("tags")),
                    "cover_image": str(item.get("cover_image") or "").strip(),
                    "content_md": body,
                    "status": status,
                    "featured": bool(item.get("featured", False)),
                }
            )
        return parsed

    meta, body = _parse_frontmatter(text)
    title = str(meta.get("title") or "").strip()

    if not title:
        body_lines = body.splitlines()
        for idx, line in enumerate(body_lines):
            stripped = line.strip()
            if stripped.startswith("# "):
                title = stripped[2:].strip()
                remaining = body_lines[:idx] + body_lines[idx + 1 :]
                body = "\n".join(remaining).lstrip("\n")
                break
    if not title:
        stem = Path(filename).stem.replace("-", " ").replace("_", " ").strip()
        title = stem.title() if stem else "Untitled Story"

    subtitle = str(meta.get("subtitle") or meta.get("description") or "").strip()
    if not subtitle:
        subtitle = extract_excerpt(body, 120)

    status = str(meta.get("status") or "published").lower()
    if status not in VALID_STATUSES:
        status = "published"

    topic = str(meta.get("topic") or meta.get("category") or "Essays").strip() or "Essays"

    return [
        {
            "title": title,
            "subtitle": subtitle,
            "author_name": str(meta.get("author") or meta.get("author_name") or "Guest Writer").strip(),
            "author_role": str(meta.get("author_role") or "Contributor").strip(),
            "topic": topic,
            "tags": parse_tags(meta.get("tags")),
            "cover_image": str(meta.get("cover_image") or meta.get("cover") or "").strip(),
            "content_md": body.strip(),
            "status": status,
            "featured": bool(meta.get("featured", False)),
        }
    ]


def save_cover_image(uploaded_name: str, raw_bytes: bytes) -> str:
    """Persist an uploaded cover image into the local covers directory and return its path."""
    ext = Path(uploaded_name).suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        ext = ".png"
    target = get_covers_dir() / f"cover-{uuid.uuid4().hex[:10]}{ext}"
    target.write_bytes(raw_bytes)
    return str(target)


def _remove_local_cover_if_orphaned(cover_path: str | None, conn: sqlite3.Connection) -> None:
    if not cover_path:
        return
    try:
        path = Path(cover_path)
        covers_root = get_covers_dir().resolve()
        if path.is_file() and covers_root in path.resolve().parents:
            count = conn.execute(
                "SELECT COUNT(*) FROM posts WHERE cover_image = ?",
                (cover_path,),
            ).fetchone()[0]
            if count == 0:
                path.unlink(missing_ok=True)
    except OSError:
        pass


def export_post_markdown(post: dict[str, Any]) -> str:
    """Serialize a post to portable Markdown with YAML frontmatter for deloading."""
    tags_yaml = ", ".join(post.get("tags") or [])
    safe_title = str(post.get("title", "")).replace('"', '\\"')
    safe_sub = str(post.get("subtitle", "")).replace('"', '\\"')
    lines = [
        "---",
        f'title: "{safe_title}"',
        f'subtitle: "{safe_sub}"',
        f'author: "{post.get("author_name", "Writer")}"',
        f'author_role: "{post.get("author_role", "Contributor")}"',
        f'topic: "{post.get("topic", "Essays")}"',
        f"tags: [{tags_yaml}]",
        f'status: "{post.get("status", "published")}"',
        f'slug: "{post.get("slug", "")}"',
        f'revision: {int(post.get("revision", 1))}',
        f'published_at: "{post.get("published_at") or ""}"',
        f'updated_at: "{post.get("updated_at") or ""}"',
        "---",
        "",
        str(post.get("content_md") or "").rstrip(),
        "",
    ]
    return "\n".join(lines)


def _inline_md(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    escaped = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', escaped)
    return escaped


def _render_markdown_html(md_text: str) -> str:
    """Render Markdown safely to HTML, using python-markdown if installed or built-in parser."""
    try:
        md_mod = importlib.import_module("markdown")
        return str(md_mod.markdown(md_text, extensions=["fenced_code", "tables", "sane_lists"]))
    except ImportError:
        pass

    blocks: list[str] = []
    lines = md_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```"):
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(html.escape(lines[i]))
                i += 1
            i += 1
            blocks.append(f"<pre><code>{chr(10).join(code_lines)}</code></pre>")
            continue
        if stripped.startswith(("# ", "## ", "### ", "#### ")):
            level = len(stripped.split(" ", 1)[0])
            blocks.append(f"<h{level}>{_inline_md(stripped[level + 1:].strip())}</h{level}>")
            i += 1
            continue
        if stripped.startswith("> "):
            quote_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                quote_lines.append(_inline_md(lines[i].strip()[2:]))
                i += 1
            blocks.append(f"<blockquote><p>{'<br/>'.join(quote_lines)}</p></blockquote>")
            continue
        if stripped.startswith(("- ", "* ")):
            items: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(("- ", "* ")):
                items.append(f"<li>{_inline_md(lines[i].strip()[2:])}</li>")
                i += 1
            blocks.append(f"<ul>{''.join(items)}</ul>")
            continue
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{_inline_md(item_text)}</li>")
                i += 1
            blocks.append(f"<ol>{''.join(items)}</ol>")
            continue
        para_lines: list[str] = []
        while i < len(lines) and lines[i].strip() and not lines[i].strip().startswith(("#", ">", "```", "- ", "* ")):
            para_lines.append(_inline_md(lines[i].strip()))
            i += 1
        blocks.append(f"<p>{' '.join(para_lines)}</p>")
    return "\n".join(blocks)


def export_post_html(post: dict[str, Any]) -> str:
    """Render a standalone Claude-Light editorial HTML document for deloading/sharing."""
    title = html.escape(str(post.get("title", "")))
    subtitle = html.escape(str(post.get("subtitle", "")))
    author = html.escape(str(post.get("author_name", "")))
    role = html.escape(str(post.get("author_role", "")))
    topic = html.escape(str(post.get("topic", "")))
    pub_date = html.escape(format_display_date(post.get("published_at") or post.get("updated_at")))
    read_mins = int(post.get("reading_minutes", 1))
    md_text = str(post.get("content_md") or "")
    body_html = _render_markdown_html(md_text)

    tags_html = " ".join(
        f'<span class="tag">#{html.escape(str(t))}</span>' for t in (post.get("tags") or [])
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title}</title>
<style>
  body {{
    background: #FAF9F5;
    color: #1A1915;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.75;
    margin: 0;
    padding: 3rem 1.25rem;
  }}
  article {{
    max-width: 700px;
    margin: 0 auto;
    background: #FFFFFF;
    border: 1px solid #E5E0D5;
    border-radius: 12px;
    padding: 2.5rem;
  }}
  .topic {{
    display: inline-block;
    font-size: 0.78rem;
    font-weight: 600;
    color: #D97757;
    background: #FAF9F5;
    border: 1px solid #E5E0D5;
    border-radius: 999px;
    padding: 0.2rem 0.65rem;
    margin-bottom: 1rem;
  }}
  h1, h2, h3 {{
    font-family: "Iowan Old Style", Georgia, "Palatino Linotype", serif;
    letter-spacing: -0.015em;
    color: #1A1915;
  }}
  h1 {{ font-size: 2.2rem; line-height: 1.2; margin: 0 0 0.75rem; }}
  .subtitle {{ font-size: 1.15rem; color: #6E6A60; margin: 0 0 1.5rem; }}
  .meta {{
    font-size: 0.9rem;
    color: #6E6A60;
    border-top: 1px solid #E5E0D5;
    border-bottom: 1px solid #E5E0D5;
    padding: 0.8rem 0;
    margin-bottom: 2rem;
  }}
  pre {{
    background: #FAF9F5;
    border: 1px solid #E5E0D5;
    border-radius: 8px;
    padding: 1rem;
    overflow-x: auto;
  }}
  blockquote {{
    border-left: 3px solid #D97757;
    margin: 1.5rem 0;
    padding-left: 1rem;
    color: #4A473E;
    font-style: italic;
  }}
  table {{ border-collapse: collapse; width: 100%; margin: 1.25rem 0; }}
  th, td {{ border: 1px solid #E5E0D5; padding: 0.5rem 0.75rem; text-align: left; }}
  .tags {{ margin-top: 2rem; display: flex; gap: 0.5rem; flex-wrap: wrap; }}
  .tag {{
    font-size: 0.82rem;
    background: #ECE8DF;
    color: #1A1915;
    border-radius: 999px;
    padding: 0.2rem 0.65rem;
  }}
</style>
</head>
<body>
  <article>
    <span class="topic">{topic}</span>
    <h1>{title}</h1>
    <p class="subtitle">{subtitle}</p>
    <div class="meta"><strong>{author}</strong> · {role} · {pub_date} · {read_mins} min read</div>
    {body_html}
    <div class="tags">{tags_html}</div>
  </article>
</body>
</html>
"""


def export_posts_json(posts: Iterable[dict[str, Any]]) -> str:
    serializable = []
    for post in posts:
        item = dict(post)
        item.pop("id", None)
        serializable.append(item)
    return json.dumps({"exported_at": _utc_now(), "posts": serializable}, indent=2)


def export_posts_zip(posts: Iterable[dict[str, Any]]) -> bytes:
    """Create an in-memory ZIP bundle containing `.md` files + `manifest.json`."""
    post_list = list(posts)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for post in post_list:
            slug = post.get("slug") or f"story-{post.get('id', 'item')}"
            zf.writestr(f"{slug}.md", export_post_markdown(post))
        zf.writestr("manifest.json", export_posts_json(post_list))
    return buf.getvalue()


@contextmanager
def _connect() -> Generator[sqlite3.Connection, None, None]:
    db_path = get_db_path()
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row_to_post(row: sqlite3.Row) -> dict[str, Any]:
    tags_raw = row["tags_json"]
    try:
        tags = json.loads(tags_raw) if tags_raw else []
    except json.JSONDecodeError:
        tags = []
    return {
        "id": int(row["id"]),
        "slug": row["slug"],
        "title": row["title"],
        "subtitle": row["subtitle"] or "",
        "author_name": row["author_name"] or "Guest Writer",
        "author_role": row["author_role"] or "Contributor",
        "topic": row["topic"] or "Essays",
        "tags": tags,
        "cover_image": row["cover_image"] or "",
        "content_md": row["content_md"] or "",
        "status": row["status"],
        "featured": bool(row["featured"]),
        "reading_minutes": int(row["reading_minutes"]),
        "word_count": int(row["word_count"]),
        "claps": int(row["claps"]),
        "bookmarked": bool(row["bookmarked"]),
        "revision": int(row["revision"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "published_at": row["published_at"],
    }


def _unique_slug(conn: sqlite3.Connection, title: str, exclude_id: int | None = None) -> str:
    base = slugify(title)
    candidate = base
    suffix = 2
    while True:
        if exclude_id is None:
            row = conn.execute("SELECT id FROM posts WHERE slug = ?", (candidate,)).fetchone()
        else:
            row = conn.execute(
                "SELECT id FROM posts WHERE slug = ? AND id != ?",
                (candidate, exclude_id),
            ).fetchone()
        if row is None:
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1


def _record_revision(
    conn: sqlite3.Connection,
    post_id: int,
    revision: int,
    title: str,
    subtitle: str,
    content_md: str,
    summary: str,
    edited_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO revisions (post_id, revision, title, subtitle, content_md, summary, edited_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (post_id, revision, title, subtitle, content_md, summary, edited_at),
    )


def init_db(*, seed_if_fresh: bool = True) -> None:
    """Create tables if needed and seed editorial sample stories on very first boot."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                subtitle TEXT NOT NULL DEFAULT '',
                author_name TEXT NOT NULL DEFAULT 'Guest Writer',
                author_role TEXT NOT NULL DEFAULT 'Contributor',
                topic TEXT NOT NULL DEFAULT 'Essays',
                tags_json TEXT NOT NULL DEFAULT '[]',
                cover_image TEXT NOT NULL DEFAULT '',
                content_md TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'published',
                featured INTEGER NOT NULL DEFAULT 0,
                reading_minutes INTEGER NOT NULL DEFAULT 1,
                word_count INTEGER NOT NULL DEFAULT 0,
                claps INTEGER NOT NULL DEFAULT 0,
                bookmarked INTEGER NOT NULL DEFAULT 0,
                revision INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                published_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS revisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                title TEXT NOT NULL,
                subtitle TEXT NOT NULL DEFAULT '',
                content_md TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '',
                edited_at TEXT NOT NULL,
                FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
            )
            """
        )

        seeded = conn.execute("SELECT value FROM meta WHERE key = 'seeded'").fetchone()
        count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        if seed_if_fresh and seeded is None and count == 0:
            for item in SEED_POSTS:
                _insert_post_conn(
                    conn,
                    title=item["title"],
                    subtitle=item["subtitle"],
                    author_name=item["author_name"],
                    author_role=item["author_role"],
                    topic=item["topic"],
                    tags=item["tags"],
                    cover_image="",
                    content_md=item["content_md"],
                    status=item["status"],
                    featured=item["featured"],
                    claps=item["claps"],
                    bookmarked=item["bookmarked"],
                    revision_note="Initial seed story",
                )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('seeded', '1')"
            )


def _insert_post_conn(
    conn: sqlite3.Connection,
    *,
    title: str,
    subtitle: str,
    author_name: str,
    author_role: str,
    topic: str,
    tags: Iterable[str],
    cover_image: str,
    content_md: str,
    status: str,
    featured: bool,
    claps: int = 0,
    bookmarked: bool = False,
    revision_note: str = "Created story",
) -> int:
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Story title cannot be empty.")
    norm_status = status if status in VALID_STATUSES else "published"
    now = _utc_now()
    published_at = now if norm_status == "published" else None
    word_count, read_mins = estimate_reading_stats(content_md)
    norm_tags = parse_tags(list(tags))
    slug = _unique_slug(conn, clean_title)

    if featured:
        conn.execute("UPDATE posts SET featured = 0")

    cur = conn.execute(
        """
        INSERT INTO posts (
            slug, title, subtitle, author_name, author_role, topic, tags_json,
            cover_image, content_md, status, featured, reading_minutes, word_count,
            claps, bookmarked, revision, created_at, updated_at, published_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
        """,
        (
            slug,
            clean_title,
            subtitle.strip(),
            author_name.strip() or "Guest Writer",
            author_role.strip() or "Contributor",
            topic.strip() or "Essays",
            json.dumps(norm_tags),
            cover_image.strip(),
            content_md.strip(),
            norm_status,
            1 if featured else 0,
            read_mins,
            word_count,
            max(0, int(claps)),
            1 if bookmarked else 0,
            now,
            now,
            published_at,
        ),
    )
    if cur.lastrowid is None:  # pragma: no cover
        raise RuntimeError("SQLite insert did not return a row ID.")
    post_id = int(cur.lastrowid)
    _record_revision(
        conn,
        post_id,
        1,
        clean_title,
        subtitle.strip(),
        content_md.strip(),
        revision_note,
        now,
    )
    return post_id


def create_post(
    *,
    title: str,
    subtitle: str = "",
    author_name: str = "Guest Writer",
    author_role: str = "Contributor",
    topic: str = "Essays",
    tags: Iterable[str] = (),
    cover_image: str = "",
    content_md: str = "",
    status: str = "published",
    featured: bool = False,
    revision_note: str = "Created story",
) -> dict[str, Any]:
    init_db()
    with _connect() as conn:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('seeded', '1')")
        post_id = _insert_post_conn(
            conn,
            title=title,
            subtitle=subtitle or extract_excerpt(content_md, 120),
            author_name=author_name,
            author_role=author_role,
            topic=topic,
            tags=tags,
            cover_image=cover_image,
            content_md=content_md,
            status=status,
            featured=featured,
            revision_note=revision_note,
        )
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(row)


def update_post(
    post_id: int,
    *,
    title: str,
    subtitle: str = "",
    author_name: str = "Guest Writer",
    author_role: str = "Contributor",
    topic: str = "Essays",
    tags: Iterable[str] = (),
    cover_image: str | None = None,
    content_md: str = "",
    status: str = "published",
    featured: bool | None = None,
    revision_note: str = "Modified story",
) -> dict[str, Any]:
    init_db()
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Story title cannot be empty.")

    with _connect() as conn:
        existing = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        if existing is None:
            raise KeyError(f"Story #{post_id} not found.")

        old_cover = existing["cover_image"]
        next_cover = old_cover if cover_image is None else cover_image.strip()
        norm_status = status if status in VALID_STATUSES else existing["status"]
        now = _utc_now()
        published_at = existing["published_at"]
        if norm_status == "published" and not published_at:
            published_at = now

        next_featured = bool(existing["featured"]) if featured is None else bool(featured)
        if next_featured:
            conn.execute("UPDATE posts SET featured = 0 WHERE id != ?", (post_id,))

        next_rev = int(existing["revision"]) + 1
        word_count, read_mins = estimate_reading_stats(content_md)
        norm_tags = parse_tags(list(tags))
        slug = _unique_slug(conn, clean_title, exclude_id=post_id)

        conn.execute(
            """
            UPDATE posts
            SET slug = ?, title = ?, subtitle = ?, author_name = ?, author_role = ?,
                topic = ?, tags_json = ?, cover_image = ?, content_md = ?, status = ?,
                featured = ?, reading_minutes = ?, word_count = ?, revision = ?,
                updated_at = ?, published_at = ?
            WHERE id = ?
            """,
            (
                slug,
                clean_title,
                subtitle.strip(),
                author_name.strip() or "Guest Writer",
                author_role.strip() or "Contributor",
                topic.strip() or "Essays",
                json.dumps(norm_tags),
                next_cover,
                content_md.strip(),
                norm_status,
                1 if next_featured else 0,
                read_mins,
                word_count,
                next_rev,
                now,
                published_at,
                post_id,
            ),
        )
        _record_revision(
            conn,
            post_id,
            next_rev,
            clean_title,
            subtitle.strip(),
            content_md.strip(),
            revision_note,
            now,
        )
        if old_cover and old_cover != next_cover:
            _remove_local_cover_if_orphaned(old_cover, conn)
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(row)


def set_post_status(post_id: int, status: str) -> dict[str, Any]:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status: {status}")
    init_db()
    with _connect() as conn:
        existing = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        if existing is None:
            raise KeyError(f"Story #{post_id} not found.")
        now = _utc_now()
        published_at = existing["published_at"]
        if status == "published" and not published_at:
            published_at = now
        conn.execute(
            "UPDATE posts SET status = ?, updated_at = ?, published_at = ? WHERE id = ?",
            (status, now, published_at, post_id),
        )
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(row)


def delete_post(post_id: int) -> bool:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT cover_image FROM posts WHERE id = ?", (post_id,)).fetchone()
        if row is None:
            return False
        cover = row["cover_image"]
        conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
        _remove_local_cover_if_orphaned(cover, conn)
        return True


def delete_posts(post_ids: Iterable[int]) -> int:
    deleted = 0
    for pid in post_ids:
        if delete_post(int(pid)):
            deleted += 1
    return deleted


def clap_post(post_id: int, amount: int = 1) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE posts SET claps = claps + ? WHERE id = ?",
            (max(1, int(amount)), post_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(row)


def toggle_bookmark(post_id: int) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT bookmarked FROM posts WHERE id = ?", (post_id,)).fetchone()
        if row is None:
            return None
        next_val = 0 if row["bookmarked"] else 1
        conn.execute("UPDATE posts SET bookmarked = ? WHERE id = ?", (next_val, post_id))
        updated = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(updated)


def get_post(post_id: int) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(row) if row else None


def list_posts(
    *,
    status: str | None = None,
    topic: str | None = None,
    search: str = "",
    author: str | None = None,
    bookmarked_only: bool = False,
    sort_by: str = "latest",
) -> list[dict[str, Any]]:
    init_db()
    clauses: list[str] = []
    params: list[Any] = []

    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)
    if topic and topic != "all":
        clauses.append("topic = ?")
        params.append(topic)
    if author and author != "all":
        clauses.append("author_name = ?")
        params.append(author)
    if bookmarked_only:
        clauses.append("bookmarked = 1")
    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append(
            "(title LIKE ? OR subtitle LIKE ? OR content_md LIKE ? OR tags_json LIKE ? OR author_name LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_map = {
        "latest": "featured DESC, COALESCE(published_at, updated_at) DESC, id DESC",
        "claps": "claps DESC, updated_at DESC",
        "shortest": "reading_minutes ASC, updated_at DESC",
        "longest": "reading_minutes DESC, updated_at DESC",
        "updated": "updated_at DESC, id DESC",
    }
    order = order_map.get(sort_by, order_map["latest"])

    with _connect() as conn:
        rows = conn.execute(f"SELECT * FROM posts {where} ORDER BY {order}", params).fetchall()
    return [_row_to_post(r) for r in rows]


def list_revisions(post_id: int) -> list[dict[str, Any]]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, post_id, revision, title, subtitle, content_md, summary, edited_at
            FROM revisions
            WHERE post_id = ?
            ORDER BY revision DESC
            """,
            (post_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def restore_revision(post_id: int, revision_num: int) -> dict[str, Any]:
    init_db()
    with _connect() as conn:
        rev = conn.execute(
            "SELECT * FROM revisions WHERE post_id = ? AND revision = ?",
            (post_id, revision_num),
        ).fetchone()
        existing = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if rev is None or existing is None:
        raise KeyError(f"Revision v{revision_num} for story #{post_id} not found.")

    return update_post(
        post_id,
        title=rev["title"],
        subtitle=rev["subtitle"],
        author_name=existing["author_name"],
        author_role=existing["author_role"],
        topic=existing["topic"],
        tags=json.loads(existing["tags_json"] or "[]"),
        content_md=rev["content_md"],
        status=existing["status"],
        revision_note=f"Restored from v{revision_num}",
    )


def get_library_stats() -> dict[str, Any]:
    posts = list_posts(status="all")
    published = [p for p in posts if p["status"] == "published"]
    drafts = [p for p in posts if p["status"] == "draft"]
    archived = [p for p in posts if p["status"] == "archived"]
    topics_present = sorted({p["topic"] for p in posts if p["topic"]})
    authors_present = sorted({p["author_name"] for p in posts if p["author_name"]})
    return {
        "total": len(posts),
        "published": len(published),
        "drafts": len(drafts),
        "archived": len(archived),
        "total_claps": sum(p["claps"] for p in posts),
        "total_words": sum(p["word_count"] for p in posts),
        "bookmarked": sum(1 for p in posts if p["bookmarked"]),
        "topics": topics_present,
        "authors": authors_present,
    }
