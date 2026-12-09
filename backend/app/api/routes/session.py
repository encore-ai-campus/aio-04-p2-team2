from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from ...data.dev_accounts import ACCOUNTS_BY_ID, DEV_ACCOUNTS
from ..session import COOKIE, current_user

router = APIRouter()


class SessionReq(BaseModel):
    account_id: str


@router.get("/api/dev/accounts")
def dev_accounts():
    return {"accounts": DEV_ACCOUNTS}


@router.get("/api/session")
def session_get(request: Request):
    return {"user": current_user(request)}


@router.put("/api/session")
def session_start(body: SessionReq, response: Response):
    account = ACCOUNTS_BY_ID.get(body.account_id)
    if not account:
        raise HTTPException(400, "없는 개발 계정입니다")
    response.set_cookie(COOKIE, account["id"], httponly=True, samesite="lax", path="/")
    return {"user": account}


@router.delete("/api/session", status_code=204)
def session_end(response: Response):
    response.delete_cookie(COOKIE, path="/")
