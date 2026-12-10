"""Login session and case ownership guard. Every case API needs a Supabase Auth email login."""

import re

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from ..db.auth_store import AuthUnavailable, get_session_user
from ..db.store import get_created_case

AUTH_COOKIE = "dma_session"
_CASE_PATH = re.compile(r"^/api/cases/([^/]+)")
# A case's owner never changes, so one lookup per case is enough.
_owners = {}
_UNSET = object()


def current_user(request: Request):
    """The logged-in user, looked up once per request (the guard and the route share it)."""
    user = request.scope.get("dma_user", _UNSET)
    if user is _UNSET:
        user = get_session_user(request.cookies.get(AUTH_COOKIE, ""))
        request.scope["dma_user"] = user
    return user


def remember_owner(case_id: str, owner_id):
    _owners[case_id] = owner_id


async def _owner(case_id: str):
    """The case owner's ID, or None when the case does not exist (the route then answers 404)."""
    if case_id not in _owners:
        record = await run_in_threadpool(get_created_case, case_id)
        if not record:
            return None
        _owners[case_id] = record.get("owner_id") or ""
    return _owners[case_id]


async def case_access_guard(request: Request, call_next):
    path = request.scope["path"]
    if path == "/api/cases" or path.startswith("/api/cases/"):
        try:
            user = await run_in_threadpool(current_user, request)
        except AuthUnavailable as error:
            return JSONResponse({"detail": str(error)}, status_code=503)
        if not user:
            return JSONResponse({"detail": "로그인이 필요합니다"}, status_code=401)
        if not user.get("nickname"):
            return JSONResponse({"detail": "닉네임을 먼저 설정해 주세요"}, status_code=403)
        match = _CASE_PATH.match(path)
        if match:
            owner = await _owner(match.group(1))
            if owner is not None and owner != user["id"]:
                return JSONResponse({"detail": "다른 계정의 사건입니다"}, status_code=403)
    return await call_next(request)
