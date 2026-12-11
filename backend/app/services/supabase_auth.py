"""Small server-side client for Supabase Auth. The PostgreSQL URL is separate."""

import logging
import os
import threading
import time
from urllib.parse import urlsplit

import httpx

# Which social providers Supabase has switched on. They change only when someone edits the
# Supabase settings, so the answer is kept a while instead of costing ~1s on every login screen.
PROVIDER_STATUS_SECONDS = 60
PROVIDER_RETRY_SECONDS = 30
_providers = {"value": None, "at": 0.0}
_providers_refreshing = threading.Lock()
_log = logging.getLogger("uvicorn.error")


class AuthError(ValueError):
    def __init__(self, message, status_code=503):
        super().__init__(message)
        self.status_code = status_code


def configured():
    url = os.getenv("SUPABASE_AUTH_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_ANON_KEY", "").strip()
    return url.startswith("https://") and bool(key)


def _fetch_enabled_providers():
    """Public GoTrue settings report which social providers are actually enabled."""
    settings = _request("GET", "/settings").json()
    external = settings.get("external", {})
    value = {name: bool(enabled) for name, enabled in external.items()}
    _providers.update(value=value, at=time.monotonic())
    return value


def _refresh_providers_in_background():
    if not _providers_refreshing.acquire(blocking=False):
        return  # a refresh is already running

    def run():
        try:
            _fetch_enabled_providers()
        except Exception as error:  # network, bad JSON: never let a background refresh go silent
            # Keep the last answer and try again a little later.
            _log.warning("간편로그인 상태를 Supabase에서 갱신하지 못해 이전 상태를 씁니다: %s", error)
            _providers["at"] = time.monotonic() - PROVIDER_STATUS_SECONDS + PROVIDER_RETRY_SECONDS
        finally:
            _providers_refreshing.release()

    threading.Thread(target=run, daemon=True).start()


def enabled_providers():
    """Provider switches, kept for PROVIDER_STATUS_SECONDS. When the kept answer is old it is still
    returned at once and renewed in the background, so only the very first call waits for Supabase."""
    value = _providers["value"]
    if value is None:
        return _fetch_enabled_providers()
    if time.monotonic() - _providers["at"] >= PROVIDER_STATUS_SECONDS:
        _refresh_providers_in_background()
    return value


def warm_up():
    """Fetch the provider switches while the server starts, before the first login screen asks."""
    if configured() and _providers["value"] is None:
        _refresh_providers_in_background()


def _url(path):
    base = os.getenv("SUPABASE_AUTH_URL", "").strip().rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
        raise AuthError("SUPABASE_AUTH_URL은 Supabase 프로젝트의 HTTPS 주소여야 합니다")
    return f"{base}/auth/v1{path}"


def _request(method, path, *, access=None, json=None, params=None, follow_redirects=False):
    key = os.getenv("SUPABASE_ANON_KEY", "").strip()
    if not key:
        raise AuthError("SUPABASE_ANON_KEY 설정이 필요합니다")
    headers = {"apikey": key, "Authorization": f"Bearer {access or key}"}
    try:
        with httpx.Client(timeout=10, follow_redirects=follow_redirects) as client:
            response = client.request(method, _url(path), headers=headers, json=json, params=params)
    except httpx.HTTPError as error:
        raise AuthError("Supabase 인증 서버에 연결하지 못했습니다") from error
    if response.status_code >= 400:
        message = "인증 정보를 확인해 주세요" if response.status_code in (400, 401, 422) else \
            "잠시 후 다시 시도해 주세요" if response.status_code == 429 else "Supabase 인증을 완료하지 못했습니다"
        raise AuthError(message, response.status_code)
    return response


def send_otp(email, *, create_user):
    _request("POST", "/otp", json={"email": email, "create_user": create_user})


def verify_otp(email, code):
    return _request("POST", "/verify", json={"email": email, "token": code, "type": "email"}).json()


def verify_link(token_hash):
    return _request("POST", "/verify", json={"token_hash": token_hash, "type": "email"}).json()


def user(access):
    return _request("GET", "/user", access=access).json()


def refresh(token):
    return _request("POST", "/token", params={"grant_type": "refresh_token"},
                    json={"refresh_token": token}).json()


def link_url(access, provider, redirect_to):
    response = _request("GET", "/user/identities/authorize", access=access,
                        params={"provider": provider, "redirect_to": redirect_to,
                                "skip_http_redirect": "true"}, follow_redirects=False)
    url = response.headers.get("location") if response.status_code == 302 else response.json().get("url")
    if not url:
        raise AuthError("간편로그인 연결을 시작하지 못했습니다")
    return url


def login_url(provider, redirect_to):
    response = _request("GET", "/authorize", params={"provider": provider, "redirect_to": redirect_to},
                        follow_redirects=False)
    if response.status_code != 302 or not response.headers.get("location"):
        raise AuthError("간편로그인을 시작하지 못했습니다")
    return response.headers["location"]


def unlink(access, identity_id):
    _request("DELETE", f"/user/identities/{identity_id}", access=access)


def sign_out(access):
    try:
        _request("POST", "/logout", access=access, params={"scope": "local"})
    except AuthError:
        pass
