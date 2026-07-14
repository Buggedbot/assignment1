# assignment1

A video streaming web app built with FastAPI.

## Features

- **User accounts** — register/login/logout with PBKDF2-hashed passwords,
  signed session cookies, and login throttling (5 failed attempts → 5-minute lockout)
- **Upload videos** (MP4, WebM, OGG, MOV) — login required, 500MB limit,
  file contents verified against the declared format (magic bytes), optional
  title and description
- **Auto-generated thumbnails & durations** — a frame is extracted with the
  bundled ffmpeg on upload; duration badges appear on every card
- **On-demand playback** with HTTP range-request support (seek/scrub works)
- **View counts, likes, and comments** on every video
- **Search** by title from the navbar
- **Channel pages** (`/channel/{username}`) with per-user videos and total views
- **"Up next" related videos** on the watch page
- **Owner-only delete** for uploaded videos
- **Popular Movies & Popular Anime** browse sections backed by the database
- **Open data** — schema.org JSON-LD + Open Graph tags on watch pages,
  JSON API at `/api/videos` and `/api/titles`, interactive OpenAPI docs at `/docs`
- **Security headers** — CSP, `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`; SameSite=Lax cookies as CSRF mitigation
- **Modern dark UI** — YouTube-style thumbnail grid, sticky navbar with search,
  responsive watch layout with sidebar

## Running locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open http://localhost:8000 in your browser.

Set `SECRET_KEY` in the environment for production; otherwise a key is
generated and stored in `.secret_key` (gitignored). Behind TLS, set
`https_only=True` for the session middleware in `app/main.py`.

## Routes

| Route | Description |
|---|---|
| `/` | Video catalog (`?q=` to search) |
| `/upload` | Upload a video (login required) |
| `/watch/{id}` | Player page with likes, comments, related videos |
| `/stream/{id}` | Video bytes (supports `Range`) |
| `/thumbs/{id}` | Video thumbnail (JPEG) |
| `/channel/{username}` | A user's channel page |
| `/videos/{id}/like`, `/videos/{id}/comment`, `/videos/{id}/delete` | Engagement actions (POST) |
| `/movies`, `/anime` | Popular movies / anime |
| `/login`, `/register`, `/logout` | Auth |
| `/api/videos`, `/api/titles` | JSON API |
| `/docs` | OpenAPI docs |
