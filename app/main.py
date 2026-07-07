import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.database import BASE_DIR, SessionLocal, init_db
from app.routers import auth, catalog, videos
from app.seed_data import seed_catalog

SECRET_KEY_FILE = BASE_DIR / ".secret_key"


def load_secret_key() -> str:
    """SECRET_KEY env var wins; otherwise generate once and persist so
    session cookies survive restarts. The file is gitignored."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    if SECRET_KEY_FILE.exists():
        return SECRET_KEY_FILE.read_text().strip()
    key = secrets.token_hex(32)
    SECRET_KEY_FILE.write_text(key)
    SECRET_KEY_FILE.chmod(0o600)
    return key


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_catalog(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Video Streaming App",
    description="Upload and stream videos; browse popular movies and anime. "
    "Open data available at /api/videos and /api/titles.",
    lifespan=lifespan,
)

app.add_middleware(
    SessionMiddleware,
    secret_key=load_secret_key(),
    same_site="lax",  # blocks cross-site POSTs (CSRF mitigation)
    https_only=False,  # set True behind TLS in production
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    # Swagger UI on /docs and /redoc loads assets from a CDN and uses inline
    # scripts, so the strict policy only applies to the app's own pages.
    if request.url.path not in ("/docs", "/redoc"):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; media-src 'self'; img-src 'self' data:; "
            "script-src 'self'; style-src 'self'; frame-ancestors 'none'",
        )
    return response


app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).resolve().parent / "static"),
    name="static",
)

app.include_router(auth.router)
app.include_router(videos.router)
app.include_router(catalog.router)
