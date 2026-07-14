"""Thumbnail generation and duration probing via the bundled ffmpeg.

imageio-ffmpeg ships a static ffmpeg binary, so no system install is
needed. Both helpers fail soft (None/False) — a video without a
thumbnail or duration still works everywhere in the app.
"""

import re
import subprocess
from pathlib import Path

from app.database import UPLOAD_DIR

THUMB_DIR = UPLOAD_DIR / "thumbs"

_DURATION_RE = re.compile(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)")


def _ffmpeg_exe() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def probe_duration(video_path: Path) -> int | None:
    """Return the duration in whole seconds, or None if unknown."""
    exe = _ffmpeg_exe()
    if exe is None:
        return None
    try:
        result = subprocess.run(
            [exe, "-hide_banner", "-i", str(video_path)],
            capture_output=True, text=True, timeout=30,
        )
        match = _DURATION_RE.search(result.stderr)
        if match:
            hours, minutes, seconds = match.groups()
            return int(hours) * 3600 + int(minutes) * 60 + int(float(seconds))
    except Exception:
        pass
    return None


def generate_thumbnail(video_path: Path, stem: str) -> str | None:
    """Extract a frame as uploads/thumbs/<stem>.jpg; return the filename."""
    exe = _ffmpeg_exe()
    if exe is None:
        return None
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    thumb_name = f"{stem}.jpg"
    thumb_path = THUMB_DIR / thumb_name
    # Try a frame at 1s in; very short clips fall back to the first frame.
    for seek in ("1", "0"):
        try:
            result = subprocess.run(
                [exe, "-y", "-ss", seek, "-i", str(video_path),
                 "-frames:v", "1", "-vf", "scale=480:-2", str(thumb_path)],
                capture_output=True, timeout=60,
            )
            if result.returncode == 0 and thumb_path.is_file() and thumb_path.stat().st_size > 0:
                return thumb_name
        except Exception:
            pass
    thumb_path.unlink(missing_ok=True)
    return None


def format_duration(total_seconds: int | None) -> str:
    if total_seconds is None:
        return ""
    minutes, seconds = divmod(int(total_seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"
