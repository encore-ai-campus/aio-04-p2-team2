"""Email OTP login and optional OAuth identities through Supabase Auth."""

import base64
import binascii
import hmac
import math
import os
import re
import secrets
import time
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from cryptography.exceptions import InvalidTag
from pydantic import BaseModel

from ...db import auth_store
from ...db.email_crypto import decrypt, encrypt
from ...services import supabase_auth
from ..session import AUTH_COOKIE

router = APIRouter()
STATE_COOKIE = "dma_link_state"
LOGIN_STATE_COOKIE = "dma_social_state"
UNLINK_COOKIE = "dma_pending_unlink"
UNLINK_REQUEST_SECONDS = 3600
EMAIL_REQUEST_COOKIE = "dma_email_request_until"
EMAIL_REQUEST_INTERVAL = 30
PROVIDERS = {"google": "Google"}
AUTH_PROVIDER = {"google": "google"}


def _base_url():
    # AUTH_BASE_URL이 있으면 그대로, 없으면 Render가 넣어 주는 서비스 주소, 그것도 없으면 로컬 기본값.
    # 덕분에 같은 소스가 Render에서는 배포 주소로, 로컬에서는 localhost로 동작한다.
    value = (os.getenv("AUTH_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL")
             or "http://localhost:8000").strip().rstrip("/")
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
        raise RuntimeError("AUTH_BASE_URL은 사이트 주소여야 합니다")
    if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1"):
        raise RuntimeError("운영 콜백에는 HTTPS 주소가 필요합니다")
    return value


def _secure():
    return _base_url().startswith("https://")


def _providers():
    configured = {item.strip().lower() for item in os.getenv("SUPABASE_AUTH_PROVIDERS", "").split(",")}
    return {name: name in configured for name in PROVIDERS}


def _provider_status():
    configured = _providers()
    try:
        enabled = supabase_auth.enabled_providers()
    except supabase_auth.AuthError:
        return ({name: False for name in PROVIDERS},
                {name: "status_unavailable" for name in PROVIDERS})
    available = {name: configured[name] and enabled.get(AUTH_PROVIDER[name], False)
                 for name in PROVIDERS}
    reasons = {name: "" if available[name] else
               "supabase_disabled" if configured[name] else "not_configured"
               for name in PROVIDERS}
    return available, reasons


def _session(request):
    session = auth_store.supabase_session(request.cookies.get(AUTH_COOKIE, ""))
    if not session:
        raise HTTPException(401, "이메일 로그인이 필요합니다")
    return session


def _social(identity):
    return [item for item in identity.get("identities", []) if item.get("provider") != "email"]


def _check_email(email):
    value = (email or "").strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value) or len(value) > 254:
        raise HTTPException(400, "올바른 이메일을 입력해 주세요")
    return value


def _auth_error(error):
    raise HTTPException(getattr(error, "status_code", 503), str(error)) from error


class EmailRequest(BaseModel):
    email: str


class CodeRequest(BaseModel):
    email: str
    code: str


class LinkRequest(BaseModel):
    token_hash: str


class NicknameRequest(BaseModel):
    nickname: str


class ProviderRequest(BaseModel):
    provider: str


class SocialSessionRequest(BaseModel):
    provider: str
    state: str
    access_token: str
    refresh_token: str
    expires_in: int = 3600


@router.get("/api/auth/providers")
def available_providers():
    providers, reasons = _provider_status()
    return {"providers": providers, "provider_reasons": reasons,
            "email_ready": supabase_auth.configured()}


def _email_request_wait(request):
    value = request.cookies.get(EMAIL_REQUEST_COOKIE, "")
    if not value:
        return 0
    try:
        until = float(decrypt(base64.urlsafe_b64decode(value)))
    except (ValueError, TypeError, binascii.Error, InvalidTag):
        return 0
    return max(0, math.ceil(until - time.time()))


@router.post("/api/auth/email/start")
def email_start(body: EmailRequest, request: Request, response: Response):
    if not supabase_auth.configured():
        raise HTTPException(503, "Supabase Auth 설정이 필요합니다")
    email = _check_email(body.email)
    wait = _email_request_wait(request)
    if wait:
        raise HTTPException(429, f"로그인 메일은 {wait}초 후 다시 요청할 수 있습니다",
                            headers={"Retry-After": str(wait)})
    try:
        supabase_auth.send_otp(email, create_user=True)
    except supabase_auth.AuthError as error:
        _auth_error(error)
    until = str(time.time() + EMAIL_REQUEST_INTERVAL)
    response.set_cookie(EMAIL_REQUEST_COOKIE, base64.urlsafe_b64encode(encrypt(until)).decode(),
                        max_age=EMAIL_REQUEST_INTERVAL, httponly=True, secure=_secure(),
                        samesite="lax", path="/api/auth/email")
    return {"sent": True, "retry_after": EMAIL_REQUEST_INTERVAL}


@router.post("/api/auth/email/verify")
def email_verify(body: CodeRequest, response: Response):
    if not re.fullmatch(r"\d{6}", body.code):
        raise HTTPException(400, "6자리 인증번호를 입력해 주세요")
    try:
        credentials = supabase_auth.verify_otp(_check_email(body.email), body.code)
        identity = supabase_auth.user(credentials["access_token"])
        if identity.get("email", "").lower() != _check_email(body.email):
            raise HTTPException(400, "인증한 이메일이 일치하지 않습니다")
        token = auth_store.create_supabase_session(identity, credentials)
    except (supabase_auth.AuthError, KeyError) as error:
        _auth_error(error)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    response.set_cookie(AUTH_COOKIE, token, max_age=auth_store.SESSION_DAYS * 86400,
                        httponly=True, secure=_secure(), samesite="lax", path="/")
    return {"user": auth_store.get_session_user(token)}


@router.get("/api/auth/email/confirm", response_class=HTMLResponse)
def email_confirm_page():
    """A scanner may fetch GET links; only browser JavaScript consumes the token via POST.
    This page only hands the token to the app in the URL fragment (never sent to a server), so the
    person sees one waiting screen, the app's, while it signs in and loads the first page."""
    page = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="referrer" content="no-referrer"><title>이메일 확인 · DMA</title>
<style>/* 앱의 상단 바와 같은 높이·제목을 그려, 앱으로 넘어갈 때 화면 위쪽이 움직이지 않게 한다. */
*{box-sizing:border-box}html{scrollbar-gutter:stable}body{margin:0;min-height:100vh;font-family:'Noto Sans KR',system-ui,sans-serif;line-height:1.5;background:linear-gradient(125deg,#edf4fb 0%,#f7f9fc 58%,#fff4e7 100%)}
header{background:#ffffffd9;border-bottom:1px solid #e3e8ef;box-shadow:0 1px 10px #1e4a7a0a}
.in{max-width:1180px;height:56px;margin:0 auto;padding:0 24px;display:flex;align-items:center}
.brand{display:flex;align-items:baseline;gap:10px;color:#1E4A7A;white-space:nowrap}.brand strong{font-size:21px;letter-spacing:-.04em}.brand span{font-size:12.5px;font-weight:700;color:#4B5563}
@media (max-width:640px){.in{padding:0 14px}.brand span{display:none}}</style></head>
<body><header><div class="in"><div class="brand"><strong>DMA</strong><span>교통사고 자료 정리 도우미</span></div></div></header>
<noscript>이메일 확인에는 JavaScript가 필요합니다.</noscript><script>
const token_hash = new URLSearchParams(location.search).get('token_hash');
history.replaceState(null, '', '/api/auth/email/confirm');
location.replace(token_hash ? '/#email_confirm=' + encodeURIComponent(token_hash) : '/?auth_error=email_link');
</script></body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/api/auth/email/confirm")
def email_confirm(body: LinkRequest, request: Request, response: Response):
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,256}", body.token_hash):
        raise HTTPException(400, "이메일 확인 링크가 올바르지 않습니다")
    pending = request.cookies.get(UNLINK_COOKIE, "")
    if pending:
        try:
            provider, expected_id = decrypt(base64.urlsafe_b64decode(pending)).split(":", 1)
        except (ValueError, TypeError, binascii.Error, InvalidTag):
            raise HTTPException(400, "연결 해제 요청이 올바르지 않습니다")
        if provider not in AUTH_PROVIDER:
            raise HTTPException(400, "연결 해제 요청이 올바르지 않습니다")
    try:
        credentials = supabase_auth.verify_link(body.token_hash)
        identity = supabase_auth.user(credentials["access_token"])
    except (supabase_auth.AuthError, KeyError) as error:
        _auth_error(error)
    if pending:
        if identity.get("id") != expected_id or not auth_store.has_supabase_user(expected_id):
            raise HTTPException(403, "다른 계정으로 인증되었습니다")
        selected = next((item for item in _social(identity)
                         if item.get("provider") == AUTH_PROVIDER.get(provider)), None)
        if not selected or not selected.get("identity_id"):
            raise HTTPException(409, "연결된 간편로그인이 없습니다")
        try:
            supabase_auth.unlink(credentials["access_token"], selected["identity_id"])
            updated = supabase_auth.user(credentials["access_token"])
        except supabase_auth.AuthError as error:
            _auth_error(error)
        if updated.get("id") != expected_id or any(
                item.get("provider") == AUTH_PROVIDER[provider] for item in _social(updated)):
            raise HTTPException(502, "간편로그인 연결 해제를 확인하지 못했습니다. 다시 시도해 주세요")
        auth_store.forget_link(expected_id, provider)
        try:
            token = auth_store.create_supabase_session(updated, credentials)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        response.set_cookie(AUTH_COOKIE, token, max_age=auth_store.SESSION_DAYS * 86400,
                            httponly=True, secure=_secure(), samesite="lax", path="/")
        action = "unlinked"
    else:
        try:
            token = auth_store.create_supabase_session(identity, credentials)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        response.set_cookie(AUTH_COOKIE, token, max_age=auth_store.SESSION_DAYS * 86400,
                            httponly=True, secure=_secure(), samesite="lax", path="/")
        action = "email_verified"
    response.delete_cookie(UNLINK_COOKIE, path="/api/auth/email")
    return {"action": action}


@router.get("/api/auth/nickname/check")
def nickname_check(request: Request, nickname: str):
    _session(request)
    try:
        return {"available": auth_store.nickname_available(nickname)}
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/api/auth/nickname")
def nickname_set(request: Request, body: NicknameRequest):
    session = _session(request)
    try:
        return {"user": auth_store.set_nickname(session["user"]["id"], body.nickname)}
    except ValueError as error:
        raise HTTPException(409 if "이미 사용" in str(error) or "변경" in str(error) else 400, str(error)) from error


@router.get("/api/auth/identity")
def linked_identity(request: Request):
    session = _session(request)
    actual = {name for name, auth_name in AUTH_PROVIDER.items()
              if any(item.get("provider") == auth_name for item in _social(session["identity"]))}
    linked = auth_store.linked_providers(session["user"]["id"])
    providers, reasons = _provider_status()
    return {"linked": sorted(actual & linked), "providers": providers,
            "provider_reasons": reasons}


@router.get("/api/auth/social/{provider}/start")
def social_start(provider: str, response: Response):
    try:
        if not _providers().get(provider):
            raise HTTPException(400, "사용할 수 없는 간편로그인입니다")
        state = secrets.token_urlsafe(24)
        redirect_to = f"{_base_url()}/?auth_state={quote(state)}&provider={provider}"
        url = supabase_auth.login_url(AUTH_PROVIDER[provider], redirect_to)
    except (supabase_auth.AuthError, HTTPException):
        return RedirectResponse(f"{_base_url()}/?auth_error=social_start", status_code=303)
    redirect = RedirectResponse(url, status_code=302)
    redirect.set_cookie(LOGIN_STATE_COOKIE, state, max_age=600, httponly=True,
                        secure=_secure(), samesite="lax", path="/api/auth/social")
    return redirect


@router.post("/api/auth/social/session")
def social_session(body: SocialSessionRequest, request: Request, response: Response):
    stored = request.cookies.get(LOGIN_STATE_COOKIE, "")
    if not body.state or not hmac.compare_digest(body.state, stored) or not _providers().get(body.provider):
        raise HTTPException(400, "간편로그인 요청을 확인하지 못했습니다")
    try:
        identity = supabase_auth.user(body.access_token)
        if not auth_store.has_supabase_user(identity.get("id")):
            raise HTTPException(403, "먼저 이메일로 가입한 뒤 간편로그인을 연결해 주세요")
        if body.provider not in auth_store.linked_providers(identity["id"]) or AUTH_PROVIDER[body.provider] not in [item.get("provider") for item in _social(identity)]:
            raise HTTPException(403, "이 계정에 연결되지 않은 간편로그인입니다")
        token = auth_store.create_supabase_session(identity, body.model_dump())
    except supabase_auth.AuthError as error:
        _auth_error(error)
    response.delete_cookie(LOGIN_STATE_COOKIE, path="/api/auth/social")
    response.set_cookie(AUTH_COOKIE, token, max_age=auth_store.SESSION_DAYS * 86400,
                        httponly=True, secure=_secure(), samesite="lax", path="/")
    return {"user": auth_store.get_session_user(token)}


def _link(request, provider):
    if not _providers().get(provider):
        raise HTTPException(400, "사용할 수 없는 간편로그인입니다")
    session = _session(request)
    if provider in auth_store.linked_providers(session["user"]["id"]):
        raise HTTPException(409, "이미 연결된 간편로그인입니다")
    state = secrets.token_urlsafe(24)
    redirect_to = f"{_base_url()}/api/auth/link/callback?state={quote(state)}&provider={provider}"
    try:
        url = supabase_auth.link_url(session["access"], AUTH_PROVIDER[provider], redirect_to)
    except supabase_auth.AuthError as error:
        _auth_error(error)
    return state, url


@router.post("/api/auth/link/{provider}/start")
def link_start(provider: str, request: Request, response: Response):
    state, url = _link(request, provider)
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True,
                        secure=_secure(), samesite="lax", path="/api/auth/link")
    return {"url": url}


@router.get("/api/auth/link/{provider}/start")
def link_redirect(provider: str, request: Request):
    try:
        state, url = _link(request, provider)
    except HTTPException as error:
        reason = "login_required" if error.status_code == 401 else \
            "manual_linking" if error.status_code == 404 else "link_unavailable"
        return RedirectResponse(f"{_base_url()}/?auth_notice=link_failed&reason={reason}", status_code=303)
    except supabase_auth.AuthError as error:
        reason = "manual_linking" if error.status_code == 404 else "link_unavailable"
        return RedirectResponse(f"{_base_url()}/?auth_notice=link_failed&reason={reason}", status_code=303)
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True,
                        secure=_secure(), samesite="lax", path="/api/auth/link")
    return response


@router.get("/api/auth/link/callback")
def link_callback(request: Request, state: str = "", provider: str = "", error: str = "",
                  error_code: str = "", error_description: str = ""):
    stored = request.cookies.get(STATE_COOKIE, "")
    valid = bool(state and hmac.compare_digest(state, stored) and provider in PROVIDERS)
    if valid and not error:
        try:
            session = _session(request)
            linked = next((item for item in _social(session["identity"])
                           if item.get("provider") == AUTH_PROVIDER[provider]), None)
            valid = bool(linked and linked.get("identity_id"))
            if valid:
                auth_store.record_link(session["user"]["id"], provider, linked["identity_id"])
        except HTTPException:
            valid = False
    notice = "linked" if valid and not error else "link_failed"
    reason = ""
    if notice == "link_failed" and (error_code == "identity_already_exists" or
                                    "already linked to another user" in error_description.lower()):
        reason = "&reason=identity_in_use"
    response = RedirectResponse(f"{_base_url()}/?auth_notice={notice}{reason}", status_code=303)
    response.delete_cookie(STATE_COOKIE, path="/api/auth/link")
    return response


@router.post("/api/auth/unlink/start")
def unlink_start(body: ProviderRequest, request: Request, response: Response):
    session = _session(request)
    if not any(item.get("provider") == AUTH_PROVIDER.get(body.provider) for item in _social(session["identity"])):
        raise HTTPException(409, "연결된 간편로그인이 없습니다")
    try:
        supabase_auth.send_otp(session["user"]["email"], create_user=False)
    except supabase_auth.AuthError as error:
        _auth_error(error)
    payload = f"{body.provider}:{session['user']['id']}"
    response.set_cookie(UNLINK_COOKIE, base64.urlsafe_b64encode(encrypt(payload)).decode(),
                        max_age=UNLINK_REQUEST_SECONDS, httponly=True, secure=_secure(), samesite="lax",
                        path="/api/auth/email")
    return {"sent": True}
