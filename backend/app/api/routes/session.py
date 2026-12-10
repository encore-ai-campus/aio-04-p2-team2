from fastapi import APIRouter, Request, Response

from ...db.auth_store import delete_session, supabase_session
from ...services import supabase_auth
from ..session import AUTH_COOKIE, current_user

router = APIRouter()


@router.get("/api/session")
def session_get(request: Request):
    return {"user": current_user(request)}


@router.delete("/api/session", status_code=204)
def session_end(request: Request, response: Response):
    token = request.cookies.get(AUTH_COOKIE, "")
    session = supabase_session(token)
    if session:
        supabase_auth.sign_out(session["access"])
    delete_session(token)
    response.delete_cookie(AUTH_COOKIE, path="/")
