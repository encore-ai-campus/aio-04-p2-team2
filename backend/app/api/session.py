"""Development session: the chosen dev account is kept in a cookie and guards case APIs.

Replace current_user() with real authentication when login is added; the guard stays the same.
"""

import re

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from ..data.dev_accounts import ACCOUNTS_BY_ID
from ..db.store import get_created_case

COOKIE = "dma_dev_user"
_CASE_PATH = re.compile(r"^/api/cases/([^/]+)")
# A case's owner never changes, so one lookup per case is enough.
_owners = {}


def current_user(request: Request):
    return ACCOUNTS_BY_ID.get(request.cookies.get(COOKIE, ""))


def remember_owner(case_id: str, owner_id):
    _owners[case_id] = owner_id


async def _owner(case_id: str):
    if case_id not in _owners:
        record = await run_in_threadpool(get_created_case, case_id)
        _owners[case_id] = record.get("owner_id") if record else None
    return _owners[case_id]


async def case_access_guard(request: Request, call_next):
    path = request.scope["path"]
    if path == "/api/cases" or path.startswith("/api/cases/"):
        user = current_user(request)
        if not user:
            return JSONResponse({"detail": "계정을 먼저 선택해 주세요"}, status_code=401)
        match = _CASE_PATH.match(path)
        if match:
            owner = await _owner(match.group(1))
            if owner and owner != user["id"]:
                return JSONResponse({"detail": "다른 계정의 사건입니다"}, status_code=403)
    return await call_next(request)
