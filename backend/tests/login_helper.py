"""Test-only login. Every case API needs an email login, so tests and the scoring tool sign in here.

It stores a real app session (auth_users, auth_sessions) for a fake confirmed email user in the
test database and stubs only the Supabase Auth user check. Nothing is sent to Supabase.
"""

import base64
import os
import secrets
import uuid
from unittest.mock import patch

_NAMESPACE = uuid.UUID("6f1c2a52-5d1e-4b7a-9a3e-2f4c8d9b1e70")
_IDENTITIES = {}
_patcher = None


def _fake_user(access):
    from app.services.supabase_auth import AuthError

    identity = _IDENTITIES.get(access)
    if identity is None:
        raise AuthError("알 수 없는 시험용 토큰입니다", 401)
    return identity


def login(client, name="user1", nickname=None):
    """Sign `client` (a TestClient) in as test user `name`, made on first use. Returns the app user."""
    global _patcher
    os.environ.setdefault("AUTH_EMAIL_KEY", base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
    from app.api.session import AUTH_COOKIE
    from app.db import auth_store

    if _patcher is None:
        # Kept for the whole run. Like the real check, only tokens made here are accepted.
        _patcher = patch("app.services.supabase_auth.user", side_effect=_fake_user)
        _patcher.start()
    identity = {"id": str(uuid.uuid5(_NAMESPACE, name)), "email": f"{name}@example.com",
                "email_confirmed_at": "2026-12-10T00:00:00Z",
                "identities": [{"id": f"{name}-email", "provider": "email"}]}
    access = f"test-access-{name}"
    _IDENTITIES[access] = identity
    token = auth_store.create_supabase_session(identity, {"access_token": access, "refresh_token": f"test-refresh-{name}"})
    user = auth_store.get_session_user(token)
    if not user["nickname"]:
        user = auth_store.set_nickname(identity["id"], nickname or f"시험 {name}")
    client.cookies.set(AUTH_COOKIE, token)
    return user
