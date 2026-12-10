"""FastAPI entry point and SPA static files."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import analysis, analysis_result, bang, cases, chart_candidate, materials, session, sharing, supabase_login
from .api.session import case_access_guard

app = FastAPI(title="DMA 대시보드")
app.middleware("http")(case_access_guard)
for module in (supabase_login, session, cases, analysis, analysis_result, chart_candidate, materials, sharing, bang):
    app.include_router(module.router)

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        return FileResponse(DIST / "index.html")
