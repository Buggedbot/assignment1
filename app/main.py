import re
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile, Form
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import UPLOAD_DIR, get_db, init_db
from app.models import Video

ALLOWED_CONTENT_TYPES = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/ogg": ".ogv",
    "video/quicktime": ".mov",
}
CHUNK_SIZE = 1024 * 1024  # 1MB

app = FastAPI(title="Video Streaming App")

BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def safe_title(filename: str) -> str:
    name = Path(filename).stem
    return re.sub(r"\s+", " ", name).strip()[:200] or "Untitled"


@app.get("/")
def index(request: Request, db: Session = Depends(get_db)):
    videos = db.query(Video).order_by(Video.uploaded_at.desc()).all()
    return templates.TemplateResponse("index.html", {"request": request, "videos": videos})


@app.get("/upload")
def upload_page(request: Request):
    return templates.TemplateResponse("upload.html", {"request": request})


@app.post("/upload")
async def upload_video(
    file: UploadFile,
    title: str = Form(None),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported video format")

    ext = ALLOWED_CONTENT_TYPES[file.content_type]
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    dest_path = UPLOAD_DIR / stored_filename

    size = 0
    with open(dest_path, "wb") as out_file:
        while chunk := await file.read(CHUNK_SIZE):
            size += len(chunk)
            out_file.write(chunk)

    video = Video(
        title=(title or safe_title(file.filename or "Untitled")),
        filename=stored_filename,
        content_type=file.content_type,
        size=size,
    )
    db.add(video)
    db.commit()

    return RedirectResponse(url="/", status_code=303)


@app.get("/watch/{video_id}")
def watch(video_id: int, request: Request, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return templates.TemplateResponse("watch.html", {"request": request, "video": video})


@app.get("/stream/{video_id}")
def stream_video(video_id: int, request: Request, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")

    file_path = UPLOAD_DIR / video.filename
    if not file_path.is_file():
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

    match = re.match(r"bytes=(\d+)-(\d*)", range_header)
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
