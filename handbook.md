# Folio — Developer Handbook

Welcome to **Folio**, a Medium-inspired editorial blog platform built with **Streamlit** (`base = "light"`) and **`streamlit-stx`** (`theme = "claude"`). This handbook gives developers everything needed to understand the architecture, run and test locally, extend features, and deploy cleanly.

---

## 1. Quick Start

### Prerequisites
- Python **3.11+** (tested on Python 3.13.5 with Streamlit `1.67.0`, `streamlit-stx` `1.1.2`, and FastAPI `0.142.2`)
- Dependencies listed in [`requirements.txt`](requirements.txt):
  - `streamlit>=1.60,<1.70`
  - `streamlit-stx[app]>=1.1.3`
  - `fastapi>=0.115`

### Install & Run Locally

```bash
pip install -r requirements.txt
streamlit run app.py
# or run the ASGI app directly:
python app.py
# or:
uvicorn app:app --host 0.0.0.0 --port 8501
```

Endpoints on the single server port (`8501`):
- `/` — Folio Streamlit + `streamlit-stx` editorial UI
- `/api/health` — FastAPI health JSON (`status`, `service`, `theme`, story counts)
- `/healthz` — Built-in `stx.App` liveness check
- `/docs` — FastAPI Swagger UI

### Dual-Mode Entrypoint (`app.py`)
`app.py` uses the **Streamlit-parent topology** (`app = st.App(...)` with FastAPI mounted into it via `app.mount("/", api)`), checking `_has_script_run_context()`:
- When Streamlit runs `app.py` as a UI script (including `AppTest`), `main()` executes `st.navigation(...)`.
- When imported as an ASGI module (`streamlit run app.py` ASGI discovery, `uvicorn app:app`, or `python app.py`), `app = st.App(APP, routes=stx.standard_routes(), middleware=stx.standard_middleware())` owns `/` and mounts FastAPI (`GET /api/health`, `/docs`) beside Streamlit's routes via `app.mount("/", api)`.

If using a specific Python/conda environment (e.g., `sf`):

```bash
/Users/boopathiraj/miniconda3/envs/sf/bin/streamlit run app.py
```

When Streamlit prints `Uvicorn server started on :::8501`, it has bound the dual-stack IPv6/IPv4 wildcard `::` on port `8501` so both `http://localhost:8501` (`::1`) and IPv4 LAN addresses work seamlessly. To bind IPv4 localhost only:

```bash
streamlit run app.py --server.address=127.0.0.1
```

---

## 2. Project Structure

```text
.
├── .streamlit/
│   └── config.toml          # Streamlit Light theme synced to stx "claude" palette
├── app.py                   # Entrypoint: page config, DB init, stx setup, st.navigation
├── ui_shared.py             # Shared state, Claude theme lock, sidebar, toast & export UI
├── blog_store.py            # SQLite schema, CRUD, frontmatter parser, revision & deload exporters
├── app_pages/
│   ├── discover.py          # Page 1: Editorial feed, topic chips, filter bar, claps/bookmarks
│   ├── read.py              # Page 2: Focused Medium reader, revisions, deload & delete dialog
│   ├── write.py             # Page 3: Split/focus/preview editor & batch file upload (.md/.txt/.json)
│   └── manage.py            # Page 4: KPI bento grid, data_grid, bulk ZIP/JSON deload & restore
├── tests/
│   └── test_blog_app.py     # Unit + AppTest UI smoke tests (isolated temp DB)
├── data/                    # Runtime SQLite DB (blogs.db) & uploaded cover images (gitignored)
├── pyproject.toml           # Project metadata + pytest testpaths = ["tests"]
├── requirements.txt         # Runtime dependencies
├── README.md                # User overview
└── handbook.md              # This developer handbook
```

---

## 3. Architecture & Data Flow

```text
Browser / Streamlit UI
   │
   ├─ app.py (st.navigation top bar + sidebar chrome)
   │     ├─ app_pages/discover.py  ──▶ list_posts / clap_post / toggle_bookmark
   │     ├─ app_pages/read.py      ──▶ get_post / set_post_status / delete_post / export_*
   │     ├─ app_pages/write.py     ──▶ create_post / update_post / parse_uploaded_blog / save_cover_image
   │     └─ app_pages/manage.py    ──▶ list_posts / export_posts_zip / restore_revision / delete_posts
   │
   └─ blog_store.py (SQLite WAL + local cover asset storage)
         ├─ posts table     (canonical article state, slug, stats, revision counter)
         ├─ revisions table (immutable edit snapshots with ON DELETE CASCADE)
         └─ meta table      (tracks seeded=1 so clearing all posts doesn't re-seed)
```

### Core Lifecycle Flows

1. **Upload (Ingest)**:
   - Manual authoring in [`app_pages/write.py`](app_pages/write.py) (`create_post()`).
   - Batch upload of `.md`, `.markdown`, `.txt`, or `.json` files (or pasted Markdown) via `parse_uploaded_blog()` in [`blog_store.py`](blog_store.py).
   - Supports YAML-like `---` frontmatter (`title`, `subtitle`, `author`, `author_role`, `topic`, `tags`, `status`, `cover_image`, `featured`), automatic `# Heading` title extraction when frontmatter is absent, and Folio JSON bundle re-imports.
2. **Modify (Edit & Version)**:
   - Any story can be opened for editing via `open_post_for_editing(post_id)` from Discover, Read, or Manage.
   - `update_post()` updates the row, recalculates `word_count` and `reading_minutes` (~220 wpm, min 1), generates a collision-free `slug`, bumps `revision`, and appends a snapshot to `revisions`.
   - `restore_revision(post_id, revision_num)` restores historical content and appends a new revision record (`Restored from vN`).
3. **Deload (Export & Unload)**:
   - **Portable Exports**: `export_post_markdown()` (with YAML frontmatter), `export_post_html()` (self-contained Claude Light HTML rendered via `markdown` if installed or built-in `_render_markdown_html()` fallback), `export_posts_json()`, and `export_posts_zip()` (Markdown files + `manifest.json`).
   - **Feed Unloading & Removal**: `set_post_status(post_id, "draft" | "archived")` deloads stories from the public Discover feed without losing revisions; `delete_post()` / `delete_posts()` permanently deletes stories and removes any orphaned cover files under `data/covers/`.

---

## 4. Database Schema & Configuration

### Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `BLOG_DATA_DIR` | `./data` | Base directory for SQLite DB and uploaded covers |
| `BLOG_DB_PATH` | `<BLOG_DATA_DIR>/blogs.db` | Explicit SQLite file path (used by test fixtures) |

### SQLite Tables (`blog_store.py`)

- **`meta`**: `key TEXT PRIMARY KEY, value TEXT` — stores `seeded = '1'` after initial boot so intentionally emptying the library will not resurrect sample posts.
- **`posts`**: `id`, `slug` (unique), `title`, `subtitle`, `author_name`, `author_role`, `topic`, `tags_json`, `cover_image`, `content_md`, `status` (`published` / `draft` / `archived`), `featured`, `reading_minutes`, `word_count`, `claps`, `bookmarked`, `revision`, `created_at`, `updated_at`, `published_at`.
- **`revisions`**: `id`, `post_id` (FK -> `posts.id` `ON DELETE CASCADE`), `revision`, `title`, `subtitle`, `content_md`, `summary`, `edited_at`.

All database writes use `_connect()` (`WAL` mode + `PRAGMA foreign_keys=ON`) with automatic commit/rollback.

---

## 5. Theming & UI Conventions

### Synchronized Light Theme

Both layers are locked to **Claude Light**:

1. **Streamlit Native Theme** ([`.streamlit/config.toml`](.streamlit/config.toml)):
   - `base = "light"`
   - `primaryColor = "#d97757"`
   - `backgroundColor = "#faf9f5"`
   - `secondaryBackgroundColor = "#ffffff"`
   - `textColor = "#1a1915"`
   - `headingFont = "'Iowan Old Style', Georgia, 'Palatino Linotype', 'Book Antiqua', Cambria, serif"`
   - `[theme.sidebar]` uses `#f2efe7` / `#ece8df` / `#e5e0d5`.
   - No `[theme.dark]` section is defined, keeping Streamlit locked in Light mode.
2. **`streamlit-stx` Theme** ([`ui_shared.py`](ui_shared.py)):
   - `apply_claude_light_theme()` calls `stx.setup(theme="claude", force=True)` on every run before page content renders.

### Important Development Patterns

- **Editor Widget Key Scoping (`editor_nonce`)**: `stx` caches component state in `st.session_state[mount_key]`. When switching between posts in [`app_pages/write.py`](app_pages/write.py), `open_post_for_editing()` increments `st.session_state["editor_nonce"]`, changing `scope = f"{post_id}_{nonce}"` on all editor keys (`ed_title_{scope}`, `ed_body_{scope}`, etc.) so new values populate cleanly without stale state.
- **Cross-Page Toasts**: `stx.toast()` only displays on the run where it is mounted. Use `set_flash_toast(title, description, variant=...)` before `st.rerun()` or `st.switch_page()`, and call `render_flash_toast()` at the top of every page.
- **Direct Page Scripts**: Keep files under `app_pages/` as top-level scripts (do not wrap page bodies in functions) for clean `st.navigation` and `AppTest` behavior.
- **Streamlit Layout & Accessibility**:
  - Always use `width="stretch"` or `width="content"` (never deprecated `use_container_width`).
  - Pass `alt=` on `st.image(...)`.
  - Use `:material/<name>:` for native Streamlit icons (`st.Page`, `st.download_button`, `st.expander`) and Lucide kebab-case names (`"book-open"`, `"edit-3"`, `"trash-2"`) for `stx.*` components.
  - Ensure all widget `key=` values inside loops include stable IDs (`f"feed_clap_{post['id']}"`).

---

## 6. Testing, Linting & Verification

### Automated Unit & AppTest Suite

Tests live in [`tests/test_blog_app.py`](tests/test_blog_app.py) and isolate state per test via the `isolated_db` fixture (`tmp_path` + `BLOG_DATA_DIR` / `BLOG_DB_PATH`).

```bash
pytest tests/test_blog_app.py -v
```

*(If running in a split conda environment where plugins live in another site-packages, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.)*

Test coverage includes:
- Claude Light theme token parity between `.streamlit/config.toml` and `stx.get_theme("claude")`
- Seeding idempotency, CRUD, revision creation, and revision rollback
- Frontmatter & plain-Markdown upload parsing, HTML/Markdown/JSON/ZIP deload round-trips, and orphaned cover image cleanup
- Headless `streamlit.testing.v1.AppTest` execution across `app.py` and all four `app_pages/*.py` routes

### Lint & Type Checking

```bash
ruff check blog_store.py ui_shared.py app.py app_pages/ tests/test_blog_app.py
ty check blog_store.py ui_shared.py app.py app_pages/
```

### Live App Verification (Agent API)

Start Streamlit with the agent API enabled to verify routes and component payloads programmatically without a browser:

```bash
streamlit run app.py --server.headless=true --server.address=127.0.0.1 --server.port=8766 --server.enableAgentApi=true
```

- Health check: `GET http://127.0.0.1:8766/_stcore/health`
- Interactive state inspection: `POST http://127.0.0.1:8766/_stcore/agent/interact` with `{}` then `{"session_id": "...", "page": "read" | "write" | "manage"}`.

---

## 7. Extending Folio

- **Add a new topic**: Append to `TOPICS` in [`blog_store.py`](blog_store.py); Discover topic chips and Studio topic selector update automatically.
- **Add a new export format**: Implement a serializer in [`blog_store.py`](blog_store.py) and expose a `st.download_button` in `render_deload_downloads()` in [`ui_shared.py`](ui_shared.py) and [`app_pages/manage.py`](app_pages/manage.py).
- **Add authentication or multi-user roles**: Gate `write.py` and `manage.py` edits behind Streamlit OIDC (`st.login` / `st.user`) or session auth, and pass `author_name` from the authenticated identity.
