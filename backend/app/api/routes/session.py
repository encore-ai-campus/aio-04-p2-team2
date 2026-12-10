import os

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from ...data.dev_accounts import ACCOUNTS_BY_ID, DEV_ACCOUNTS
from ...db.auth_store import delete_session, supabase_session
from ...services import supabase_auth
from ..session import AUTH_COOKIE, COOKIE, current_user

router = APIRouter()


class SessionReq(BaseModel):
    account_id: str


@router.get("/api/dev/accounts")
def dev_accounts():
    if os.getenv("AUTH_DEV_MODE") != "1":
        raise HTTPException(404, "개발용 계정이 비활성화됐습니다")
    return {"accounts": DEV_ACCOUNTS}


@router.get("/api/session")
def session_get(request: Request):
    return {"user": current_user(request)}


@router.put("/api/session")
def session_start(body: SessionReq, response: Response):
    if os.getenv("AUTH_DEV_MODE") != "1":
        raise HTTPException(404, "개발용 계정이 비활성화됐습니다")
    account = ACCOUNTS_BY_ID.get(body.account_id)
    if not account:
        raise HTTPException(400, "없는 개발 계정입니다")
    response.set_cookie(COOKIE, account["id"], httponly=True, samesite="lax", path="/")
    return {"user": {**account, "provider": "dev", "nickname": account["name"]}}


@router.delete("/api/session", status_code=204)
def session_end(request: Request, response: Response):
    session = supabase_session(request.cookies.get(AUTH_COOKIE, ""))
    if session:
        supabase_auth.sign_out(session["access"])
    delete_session(request.cookies.get(AUTH_COOKIE, ""))
    response.delete_cookie(AUTH_COOKIE, path="/")
    response.delete_cookie(COOKIE, path="/")
