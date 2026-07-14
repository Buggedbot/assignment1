# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project

A video streaming web app: users register/login, upload videos (thumbnails
and durations auto-generated via ffmpeg), and stream them with seek support.
Videos have view counts, likes, and comments; users have channel pages; the
navbar has title search. Includes curated "Popular Movies" and "Popular
Anime" browse sections backed by the database.

Stack: **FastAPI + SQLAlchemy (SQLite) + Jinja2 templates**, no frontend
framework. Videos are stored on the local filesystem under `uploads/`,
thumbnails under `uploads/thumbs/`. ffmpeg comes from the `imageio-ffmpeg`
wheel — no system install; both helpers in `app/media.py` fail soft, so
videos work without thumbnails/durations if ffmpeg is unavailable.

## Commands

```bash
# Setup
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Run the dev server (http://localhost:8000)
uvicorn app.main:app --reload

# Interactive API docs (OpenAPI)
# http://localhost:8000/docs
```

There is no test suite yet; verify changes manually with `curl` or a browser.

## Architecture

- `app/main.py` — app factory: lifespan (DB init + catalog seeding),
  `SessionMiddleware` (signed cookies, SameSite=Lax), security-headers
  middleware (CSP, nosniff, frame deny), router registration.
- `app/database.py` — engine, `SessionLocal`, `get_db` dependency, paths
  (`UPLOAD_DIR`, `DB_PATH`).
- `app/models.py` — `User`, `Video` (owned by a user; has description,
  views, duration, thumbnail), `Comment`, `Like` (unique per user+video),
  `CatalogTitle` (kind = `movie` | `anime`).
- `app/media.py` — thumbnail extraction + duration probing via
  imageio-ffmpeg; `format_duration` is exposed as the `duration` Jinja
  filter (`views` filter lives in `app/templating.py`).
- `app/security.py` — PBKDF2 password hashing, login throttling
  (5 failures → 5-minute lockout), `get_current_user`, magic-byte
  validation of uploads (`sniff_video_signature`).
- `app/seed_data.py` — curated movie/anime rows, inserted only when
  `catalog_titles` is empty.
- `app/routers/auth.py` — register/login/logout.
- `app/routers/videos.py` — home/search, channel pages, upload (login
  required, 500MB cap, content sniffing, thumbnail/duration generation),
  watch page (view counting, likes, comments, related videos, Open Graph +
  schema.org JSON-LD), `/thumbs/{id}`, range-request streaming
  (`/stream/{id}`), like/comment/delete POST actions.
- `app/routers/catalog.py` — `/movies`, `/anime` pages and the JSON API
  (`/api/videos`, `/api/titles?kind=movie|anime`).
- `app/templates/`, `app/static/` — Jinja2 pages extending `base.html`;
  `_cards.html` holds the shared `video_card`/`related_card` macros; single
  dark-theme stylesheet using CSS custom properties.

## Conventions & gotchas

- Auth is session-cookie based; `request.session["user_id"]` is the only
  session key. Routes fetch the user via `get_current_user(request, db)` and
  redirect to `/login` (pages) or raise 401 (mutations) when it is `None`.
- Uploaded files get server-generated UUID filenames — never trust or store
  client filenames on disk. `/stream` still verifies path containment.
- The streaming endpoint must keep supporting HTTP Range requests
  (`206`/`Content-Range`); browsers rely on it for seeking.
- The JSON-LD block in `watch.html` is rendered with `| safe`; it must stay
  escaped via the `.replace("<", "\\u003c")` in `routers/videos.py`.
- CSP is strict (`script-src 'self'`, no inline styles/scripts). Put JS/CSS
  in `app/static/`, not inline, or the browser will block it.
- Secret key: `SECRET_KEY` env var, else auto-generated into `.secret_key`
  (gitignored). `app.db` and `uploads/*` are gitignored too.
- Schema changes: there are no migrations; `Base.metadata.create_all` only
  creates missing tables. Delete `app.db` locally after model changes.
