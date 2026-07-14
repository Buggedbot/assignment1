from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.media import format_duration

templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")
templates.env.filters["duration"] = format_duration


def compact_views(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


templates.env.filters["views"] = compact_views
