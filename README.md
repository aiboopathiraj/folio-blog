# Folio — Medium-Style Editorial Blog Website

A Medium-inspired blog publishing platform built with **Streamlit** (`base = "light"`) and **`streamlit-stx`** (`theme = "claude"` light theme).

## Features

- **Claude Light Theme (Streamlit + `stx`)**: Warm alabaster paper (`#FAF9F5`), pure white cards (`#FFFFFF`), terracotta accents (`#D97757`), and editorial serif headings (`Iowan Old Style` / `Georgia`) configured in [`.streamlit/config.toml`](.streamlit/config.toml) and enforced in `stx` via `stx.setup(theme="claude", force=True)`.
- **Discover Feed (`app_pages/discover.py`)**: Featured story spotlight, topic filter chips (`stx.prompt_chips`), draft-locally search/author/sort `stx.filter_bar`, `stx.avatar` bylines, claps, bookmarks, quick edit, and one-click `.md` deload.
- **Focused Story Reader (`app_pages/read.py`)**: Centered Medium reading column with `stx.combobox` story jump, claps, bookmarking, publish/unpublish toggle, `.md` / `.html` / `.json` deload exports, revision history accordion, and `stx.alert_dialog` delete confirmation.
- **Editorial Studio (`app_pages/write.py`)**:
  - **Write & Modify**: Create new stories or modify any existing post in split/write/preview modes with live reading-time calculation, cover image upload, and automatic revision snapshots.
  - **Upload**: Drag-and-drop single or multiple `.md`, `.markdown`, `.txt`, or `.json` files (with YAML frontmatter parsing) or paste raw Markdown directly.
- **Manage & Deload Console (`app_pages/manage.py`)**: KPI `stx.bento_grid`, sortable/filterable/selectable `stx.data_grid`, bulk ZIP/JSON deload exports, single-click status updates, and historical revision restore.
- **Mounted FastAPI on Streamlit (`app.py`)**: Streamlit-parent topology (`app = st.App(APP, routes=stx.standard_routes(), middleware=stx.standard_middleware())` + `app.mount("/", api)`) serving `/api/health`, `/healthz`, and `/docs` alongside the Streamlit UI on a single port (Streamlit Community Cloud ready).

## Run Locally

```bash
pip install -r requirements.txt
streamlit run app.py
# or:
python app.py
# or:
uvicorn app:app --port 8501
```

- UI: `http://localhost:8501/`
- API Health: `GET http://localhost:8501/api/health` (or `/~/+/api/health` on Streamlit Community Cloud)
- STX Health: `GET http://localhost:8501/healthz`
- Swagger UI: `GET http://localhost:8501/docs`

## Run Tests

```bash
pytest
```
