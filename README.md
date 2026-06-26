# assignment1

A simple video streaming web app built with FastAPI.

## Features
- Upload videos (MP4, WebM, OGG, MOV)
- Catalog page listing uploaded videos
- On-demand playback with HTTP range-request support (seek/scrub works)

## Running locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open http://localhost:8000 in your browser.
