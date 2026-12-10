"""FastAPI entry point and SPA static files."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import analysis, analysis_result, bang, cases, chart_candidate, materials, session, sharing, supabase_login
from .api.session import case_access_guard
from .db.auth_store import AuthUnavailable
from .services import supabase_auth

app = FastAPI(title="DMA 대시보드")
supabase_auth.warm_up()  # provider switches for the login screen, fetched in the background
app.middleware("http")(case_access_guard)


@app.exception_handler(AuthUnavailable)
async def auth_unavailable(_request, error):
    # Supabase Auth is briefly unreachable: keep the session, fail only this request.
    return JSONResponse({"detail": str(error)}, status_code=503)


for module in (supabase_login, session, cases, analysis, analysis_result, chart_candidate, materials, sharing, bang):
    app.include_router(module.router)

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        return FileResponse(DIST / "index.html")
