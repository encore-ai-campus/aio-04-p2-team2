from fastapi import APIRouter, Request, Response

from ...db.auth_store import delete_session, stored_access
from ...services import supabase_auth
from ..session import AUTH_COOKIE, current_user

router = APIRouter()


@router.get("/api/session")
def session_get(request: Request):
    return {"user": current_user(request)}


@router.delete("/api/session", status_code=204)
def session_end(request: Request, response: Response):
    token = request.cookies.get(AUTH_COOKIE, "")
    access = stored_access(token)
    if access:
        supabase_auth.sign_out(access)  # never raises: logout works even while Supabase is down
    delete_session(token)
    response.delete_cookie(AUTH_COOKIE, path="/")
