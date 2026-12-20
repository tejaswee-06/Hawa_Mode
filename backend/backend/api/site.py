"""The whole Hawa Mode website in one server.

    python -m uvicorn backend.api.site:app --host 127.0.0.1 --port 8000

- /api/...  the Hawa Mode API (the same app as backend.api.app, mounted under /api)
- /...      the built website (landing page + application) from frontend/dist, with
            single-page-app fallback so /app/routes etc. load index.html

The frontend folder is found at HAWA_FRONTEND_DIST, or ../frontend/dist next to this backend.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse

from ..config import PROJECT_ROOT, load_dotenv
from .app import app as api_app

load_dotenv()
DIST = Path(os.environ.get("HAWA_FRONTEND_DIST") or (PROJECT_ROOT.parent / "frontend" / "dist")).resolve()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Starlette does not run a mounted sub-app's lifespan, so run the API's here
    # (loads the road graph, starts background Open-Meteo ingestion).
    async with api_app.router.lifespan_context(api_app):
        yield


app = FastAPI(title="Hawa Mode website", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/api", api_app)

MISSING = """<!doctype html><meta charset=utf-8><title>Hawa Mode</title>
<body style="font-family:system-ui;background:#f3efe4;color:#282820;padding:48px;max-width:640px">
<h1>Hawa Mode API is running</h1><p>The website build was not found at <code>{dist}</code>.</p>
<p>Build it with <code>npm install</code> and <code>npm run build</code> inside the <code>frontend</code> folder,
or use the API directly at <a href="/api/docs">/api/docs</a>.</p></body>"""


@app.get("/{path:path}", include_in_schema=False)
def website(path: str):
    if not (DIST / "index.html").exists():
        return HTMLResponse(MISSING.format(dist=DIST), status_code=200)
    target = (DIST / path).resolve()
    if path and target.is_file() and DIST in target.parents:
        return FileResponse(target)
    return FileResponse(DIST / "index.html")
