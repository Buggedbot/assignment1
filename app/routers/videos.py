import json
import re
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.database import UPLOAD_DIR, get_db
from app.models import Video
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


def safe_title(filename: str) -> str:
    name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    name = name.rsplit(".", 1)[0]
    return re.sub(r"\s+", " ", name).strip()[:200] or "Untitled"


@router.get("/")
def index(request: Request, db: Session = Depends(get_db)):
    videos = db.query(Video).order_by(Video.uploaded_at.desc()).all()
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "videos": videos, "user": get_current_user(request, db)},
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
    stored_filename = f"{uuid.uuid4().hex}{ext}"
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
        filename=stored_filename,
        content_type=file.content_type,
        size=size,
        uploader_id=user.id,
    )
    db.add(video)
    db.commit()

    return RedirectResponse(url="/", status_code=303)


@router.get("/watch/{video_id}")
def watch(video_id: int, request: Request, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")

    user = get_current_user(request, db)
    # schema.org VideoObject (JSON-LD) so the page is machine-readable
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "VideoObject",
        "name": video.title,
        "uploadDate": video.uploaded_at.isoformat(),
        "contentUrl": str(request.url_for("stream_video", video_id=video.id)),
        "encodingFormat": video.content_type,
    }).replace("<", "\\u003c")  # prevent </script> breakout inside the JSON-LD block
    return templates.TemplateResponse(
        "watch.html",
        {"request": request, "video": video, "user": user, "json_ld": json_ld},
    )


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
    db.delete(video)
    db.commit()
    return RedirectResponse(url="/", status_code=303)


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
