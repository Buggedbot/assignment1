from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CatalogTitle, Video
from app.security import get_current_user
from app.templating import templates

router = APIRouter(tags=["catalog"])

KIND_LABELS = {"movie": "Popular Movies", "anime": "Popular Anime"}


def _browse(kind: str, request: Request, db: Session):
    titles = (
        db.query(CatalogTitle)
        .filter(CatalogTitle.kind == kind)
        .order_by(CatalogTitle.rating.desc())
        .all()
    )
    return templates.TemplateResponse(
        "browse.html",
        {
            "request": request,
            "user": get_current_user(request, db),
            "heading": KIND_LABELS[kind],
            "titles": titles,
        },
    )


@router.get("/movies")
def movies(request: Request, db: Session = Depends(get_db)):
    return _browse("movie", request, db)


@router.get("/anime")
def anime(request: Request, db: Session = Depends(get_db)):
    return _browse("anime", request, db)


# --- JSON API (open data access; interactive docs at /docs) ---


@router.get("/api/videos")
def api_videos(db: Session = Depends(get_db)):
    videos = db.query(Video).order_by(Video.uploaded_at.desc()).all()
    return [
        {
            "id": v.id,
            "title": v.title,
            "description": v.description,
            "content_type": v.content_type,
            "size": v.size,
            "views": v.views,
            "duration_seconds": v.duration_seconds,
            "uploaded_at": v.uploaded_at.isoformat(),
            "uploader": v.uploader.username if v.uploader else None,
            "stream_url": f"/stream/{v.id}",
            "thumbnail_url": f"/thumbs/{v.id}" if v.thumbnail else None,
        }
        for v in videos
    ]


@router.get("/api/titles")
def api_titles(kind: str | None = None, db: Session = Depends(get_db)):
    if kind is not None and kind not in KIND_LABELS:
        raise HTTPException(status_code=400, detail="kind must be 'movie' or 'anime'")
    query = db.query(CatalogTitle)
    if kind:
        query = query.filter(CatalogTitle.kind == kind)
    return [
        {
            "id": t.id,
            "kind": t.kind,
            "title": t.title,
            "year": t.year,
            "rating": t.rating,
            "genres": [g.strip() for g in t.genres.split(",")],
            "synopsis": t.synopsis,
        }
        for t in query.order_by(CatalogTitle.rating.desc()).all()
    ]
