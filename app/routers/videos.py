import json
import re
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database import UPLOAD_DIR, get_db
from app.media import THUMB_DIR, generate_thumbnail, probe_duration
from app.models import Comment, Like, User, Video
from app.security import get_current_user, sniff_video_signature
from app.templating import templates

router = APIRouter(tags=["videos"])

ALLOWED_CONTENT_TYPES = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/ogg": ".ogv",
    "video/quicktime": ".mov",
}
CHUNK_SIZE = 1024 * 1024  # 1MB
MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500MB
MAX_COMMENT_LENGTH = 2000


def safe_title(filename: str) -> str:
    name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    name = name.rsplit(".", 1)[0]
    return re.sub(r"\s+", " ", name).strip()[:200] or "Untitled"


def like_count(db: Session, video_id: int) -> int:
    return db.query(func.count(Like.id)).filter(Like.video_id == video_id).scalar()


@router.get("/")
def index(request: Request, q: str = "", db: Session = Depends(get_db)):
    query = db.query(Video)
    q = q.strip()
    if q:
        query = query.filter(Video.title.ilike(f"%{q}%"))
    videos = query.order_by(Video.uploaded_at.desc()).all()
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "videos": videos,
            "q": q,
            "user": get_current_user(request, db),
        },
    )


@router.get("/channel/{username}")
def channel(username: str, request: Request, db: Session = Depends(get_db)):
    owner = db.query(User).filter(User.username == username).first()
    if owner is None:
        raise HTTPException(status_code=404, detail="No such user")
    videos = (
        db.query(Video)
        .filter(Video.uploader_id == owner.id)
        .order_by(Video.uploaded_at.desc())
        .all()
    )
    total_views = sum(v.views for v in videos)
    return templates.TemplateResponse(
        "channel.html",
        {
            "request": request,
            "owner": owner,
            "videos": videos,
            "total_views": total_views,
            "user": get_current_user(request, db),
        },
    )


@router.get("/upload")
def upload_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse(
        "upload.html", {"request": request, "user": user}
    )


@router.post("/upload")
async def upload_video(
    request: Request,
    file: UploadFile,
    title: str = Form(None),
    description: str = Form(""),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Login required to upload")

    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported video format")

    head = await file.read(64)
    if not sniff_video_signature(head, file.content_type):
        raise HTTPException(
            status_code=400,
            detail="File contents do not match the declared video format",
        )

    ext = ALLOWED_CONTENT_TYPES[file.content_type]
    stem = uuid.uuid4().hex
    stored_filename = f"{stem}{ext}"
    dest_path = UPLOAD_DIR / stored_filename

    size = 0
    try:
        with open(dest_path, "wb") as out_file:
            out_file.write(head)
            size = len(head)
            while chunk := await file.read(CHUNK_SIZE):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="File exceeds the 500MB upload limit",
                    )
                out_file.write(chunk)
    except HTTPException:
        dest_path.unlink(missing_ok=True)
        raise

    video = Video(
        title=(title or "").strip()[:200] or safe_title(file.filename or "Untitled"),
        description=description.strip()[:5000],
        filename=stored_filename,
        content_type=file.content_type,
        size=size,
        uploader_id=user.id,
        duration_seconds=probe_duration(dest_path),
        thumbnail=generate_thumbnail(dest_path, stem),
    )
    db.add(video)
    db.commit()

    return RedirectResponse(url=f"/watch/{video.id}", status_code=303)


@router.get("/watch/{video_id}")
def watch(video_id: int, request: Request, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")

    video.views += 1
    db.commit()

    user = get_current_user(request, db)
    comments = (
        db.query(Comment)
        .filter(Comment.video_id == video.id)
        .order_by(Comment.created_at.desc())
        .all()
    )
    liked = bool(
        user
        and db.query(Like)
        .filter(Like.video_id == video.id, Like.user_id == user.id)
        .first()
    )
    related = (
        db.query(Video)
        .filter(Video.id != video.id)
        .order_by(Video.views.desc())
        .limit(8)
        .all()
    )
    # schema.org VideoObject (JSON-LD) so the page is machine-readable
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "VideoObject",
        "name": video.title,
        "description": video.description or video.title,
        "uploadDate": video.uploaded_at.isoformat(),
        "contentUrl": str(request.url_for("stream_video", video_id=video.id)),
        "encodingFormat": video.content_type,
        "interactionStatistic": {
            "@type": "InteractionCounter",
            "interactionType": {"@type": "WatchAction"},
            "userInteractionCount": video.views,
        },
    }).replace("<", "\\u003c")  # prevent </script> breakout inside the JSON-LD block
    return templates.TemplateResponse(
        "watch.html",
        {
            "request": request,
            "video": video,
            "user": user,
            "comments": comments,
            "liked": liked,
            "likes": like_count(db, video.id),
            "related": related,
            "json_ld": json_ld,
        },
    )


@router.post("/videos/{video_id}/like")
def toggle_like(video_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    if db.get(Video, video_id) is None:
        raise HTTPException(status_code=404, detail="Video not found")

    existing = (
        db.query(Like)
        .filter(Like.video_id == video_id, Like.user_id == user.id)
        .first()
    )
    if existing:
        db.delete(existing)
    else:
        db.add(Like(video_id=video_id, user_id=user.id))
    db.commit()
    return RedirectResponse(url=f"/watch/{video_id}", status_code=303)


@router.post("/videos/{video_id}/comment")
def add_comment(
    video_id: int,
    request: Request,
    body: str = Form(...),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    if db.get(Video, video_id) is None:
        raise HTTPException(status_code=404, detail="Video not found")

    body = body.strip()[:MAX_COMMENT_LENGTH]
    if body:
        db.add(Comment(video_id=video_id, user_id=user.id, body=body))
        db.commit()
    return RedirectResponse(url=f"/watch/{video_id}", status_code=303)


@router.post("/videos/{video_id}/delete")
def delete_video(video_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Login required")

    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    if video.uploader_id != user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own videos")

    (UPLOAD_DIR / video.filename).unlink(missing_ok=True)
    if video.thumbnail:
        (THUMB_DIR / video.thumbnail).unlink(missing_ok=True)
    db.delete(video)
    db.commit()
    return RedirectResponse(url="/", status_code=303)


@router.get("/thumbs/{video_id}")
def thumbnail(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None or not video.thumbnail:
        raise HTTPException(status_code=404, detail="No thumbnail")
    thumb_path = (THUMB_DIR / video.thumbnail).resolve()
    if not thumb_path.is_relative_to(THUMB_DIR.resolve()) or not thumb_path.is_file():
        raise HTTPException(status_code=404, detail="No thumbnail")
    return FileResponse(thumb_path, media_type="image/jpeg")


@router.get("/stream/{video_id}")
def stream_video(video_id: int, request: Request, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")

    # Filenames are server-generated UUIDs, but verify containment anyway.
    file_path = (UPLOAD_DIR / video.filename).resolve()
    if not file_path.is_relative_to(UPLOAD_DIR.resolve()) or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Video file missing")

    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")

    if range_header is None:
        def full_file_iterator():
            with open(file_path, "rb") as f:
                while chunk := f.read(CHUNK_SIZE):
                    yield chunk

        return StreamingResponse(
            full_file_iterator(),
            media_type=video.content_type,
            headers={
                "Content-Length": str(file_size),
                "Accept-Ranges": "bytes",
            },
        )

    match = re.match(r"bytes=(\d+)-(\d*)$", range_header)
    if not match:
        raise HTTPException(status_code=416, detail="Invalid range header")

    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else file_size - 1
    end = min(end, file_size - 1)

    if start > end or start >= file_size:
        raise HTTPException(status_code=416, detail="Requested range not satisfiable")

    content_length = end - start + 1

    def range_iterator():
        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = content_length
            while remaining > 0:
                chunk = f.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(
        range_iterator(),
        status_code=206,
        media_type=video.content_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(content_length),
        },
    )
