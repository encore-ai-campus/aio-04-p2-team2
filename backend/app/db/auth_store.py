"""Supabase Auth profiles, social links, and encrypted server sessions."""

import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from psycopg.errors import UniqueViolation

from .db_url import ENV_KEY, is_postgres_url
from .email_crypto import decrypt, encrypt
from ..services import supabase_auth

POSTGRES = is_postgres_url(os.getenv(ENV_KEY))
NICKNAME_RE = re.compile(r"^[가-힣A-Za-z0-9_][가-힣A-Za-z0-9_ ]*[가-힣A-Za-z0-9_]$")
SESSION_DAYS = 30            # longest a login lasts
IDLE_DAYS = 7                # a session unused this long ends
SEEN_EVERY = timedelta(minutes=10)      # last use is written at most this often
ACCESS_MARGIN = timedelta(minutes=2)    # Supabase is asked only when the access token has less left
CACHE_SECONDS = 60           # a session row read from the DB is reused this long in memory
PURGE_EVERY = 24 * 3600      # seconds between clean-ups of ended sessions


def _connection():
    if POSTGRES:
        from .postgres_store import _conn
        return _conn()
    from .sqlite_store import _db
    return _db()


def _user(row):
    if not row:
        return None
    item = dict(row)
    email = decrypt(item["email_ciphertext"])
    return {"id": item["id"], "email": email,
            "nickname": item["nickname"], "name": item["nickname"] or email,
            "provider": item["provider"]}


def normalize_nickname(value):
    nickname = unicodedata.normalize("NFKC", value or "")
    if nickname != nickname.strip():
        raise ValueError("닉네임 앞뒤에는 공백을 넣을 수 없습니다")
    if not 2 <= len(nickname) <= 20 or not NICKNAME_RE.fullmatch(nickname):
        raise ValueError("닉네임은 한글·영문·숫자·밑줄과 글자 사이 공백으로 2~20자 입력해 주세요")
    return nickname, nickname.casefold()


def upsert_supabase_user(supabase_user):
    """Keep the stable Supabase user ID as the case owner ID."""
    user_id = supabase_user.get("id")
    email = supabase_user.get("email")
    if not user_id or not email or not supabase_user.get("email_confirmed_at"):
        raise ValueError("인증된 이메일 계정이 필요합니다")
    if not any(item.get("provider") == "email" for item in supabase_user.get("identities", [])):
        raise ValueError("대표 이메일로 가입한 계정만 이메일 로그인할 수 있습니다")
    encrypted = encrypt(email)
    with _connection() as connection:
        if POSTGRES:
            row = connection.execute("""insert into accident.auth_users
                (id, provider, provider_user_id, email_ciphertext)
                values (%s, 'email', %s, %s)
                on conflict(id) do update set email_ciphertext = excluded.email_ciphertext
                returning id, provider, email_ciphertext, nickname""",
                (user_id, user_id, encrypted)).fetchone()
        else:
            connection.execute("""insert into auth_users
                (id, provider, provider_user_id, email_ciphertext, created_at)
                values (?, 'email', ?, ?, ?)
                on conflict(id) do update set email_ciphertext = excluded.email_ciphertext""",
                (user_id, user_id, encrypted, datetime.now(timezone.utc).isoformat()))
            row = connection.execute("""select id, provider, email_ciphertext, nickname
                from auth_users where id = ?""", (user_id,)).fetchone()
    _forget(user_id=user_id)
    return _user(row)


def has_supabase_user(user_id):
    with _connection() as connection:
        if POSTGRES:
            row = connection.execute("select 1 from accident.auth_users where id = %s and provider = 'email'",
                                     (user_id,)).fetchone()
        else:
            row = connection.execute("select 1 from auth_users where id = ? and provider = 'email'",
                                     (user_id,)).fetchone()
    return bool(row)


def linked_providers(user_id):
    with _connection() as connection:
        if POSTGRES:
            rows = connection.execute("select provider from accident.auth_social_links where user_id = %s", (user_id,)).fetchall()
        else:
            rows = connection.execute("select provider from auth_social_links where user_id = ?", (user_id,)).fetchall()
    return {row["provider"] for row in rows}


def record_link(user_id, provider, identity_id):
    with _connection() as connection:
        if POSTGRES:
            connection.execute("""insert into accident.auth_social_links(user_id, provider, identity_id)
                values (%s, %s, %s) on conflict(user_id, provider) do update
                set identity_id = excluded.identity_id""", (user_id, provider, identity_id))
        else:
            connection.execute("""insert into auth_social_links(user_id, provider, identity_id)
                values (?, ?, ?) on conflict(user_id, provider) do update
                set identity_id = excluded.identity_id""", (user_id, provider, identity_id))


def forget_link(user_id, provider):
    with _connection() as connection:
        if POSTGRES:
            connection.execute("delete from accident.auth_social_links where user_id = %s and provider = %s", (user_id, provider))
        else:
            connection.execute("delete from auth_social_links where user_id = ? and provider = ?", (user_id, provider))


class AuthUnavailable(RuntimeError):
    """Supabase Auth could not be reached. The session is kept; only this request fails (503)."""


def _now():
    return datetime.now(timezone.utc)


def _when(value):
    """PostgreSQL gives datetimes, SQLite gives ISO text."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(value)


def _stamp(value):
    return value if POSTGRES else value.isoformat()


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _transient(error):
    """Network trouble, rate limits and server errors say nothing about the token itself."""
    code = getattr(error, "status_code", None) or 503
    return code == 429 or code >= 500


def _unavailable(error):
    return AuthUnavailable("로그인 확인 서버에 잠시 연결할 수 없습니다. 잠시 후 다시 시도해 주세요")


def create_supabase_session(supabase_user, credentials):
    purge_expired_sessions()
    user = upsert_supabase_user(supabase_user)
    access = credentials.get("access_token")
    refresh = credentials.get("refresh_token")
    if not access or not refresh:
        raise ValueError("Supabase 세션 정보가 없습니다")
    token = secrets.token_urlsafe(32)
    now = _now()
    expiry = now + timedelta(days=SESSION_DAYS)
    access_expiry = now + timedelta(seconds=int(credentials.get("expires_in", 3600)))
    values = (_digest(token), user["id"], _stamp(expiry), encrypt(access), encrypt(refresh),
              _stamp(access_expiry), _stamp(now))
    with _connection() as connection:
        if POSTGRES:
            connection.execute("""insert into accident.auth_sessions
                (token_hash, user_id, expires_at, access_ciphertext, refresh_ciphertext, access_expires_at, last_seen_at)
                values (%s, %s, %s, %s, %s, %s, %s)""", values)
        else:
            connection.execute("""insert into auth_sessions
                (token_hash, user_id, expires_at, access_ciphertext, refresh_ciphertext, access_expires_at, last_seen_at)
                values (?, ?, ?, ?, ?, ?, ?)""", values)
    return token


def _session_row(token):
    """The session if it is within SESSION_DAYS of login and was used in the last IDLE_DAYS."""
    if not token:
        return None
    now = _now()
    params = (_digest(token), _stamp(now), _stamp(now - timedelta(days=IDLE_DAYS)))
    with _connection() as connection:
        if POSTGRES:
            row = connection.execute("""select s.*, u.provider, u.email_ciphertext,
                u.nickname from accident.auth_sessions s
                join accident.auth_users u on u.id = s.user_id
                where s.token_hash = %s and s.expires_at > %s
                and (s.last_seen_at is null or s.last_seen_at > %s)""", params).fetchone()
        else:
            row = connection.execute("""select s.*, u.provider, u.email_ciphertext,
                u.nickname from auth_sessions s
                join auth_users u on u.id = s.user_id
                where s.token_hash = ? and s.expires_at > ?
                and (s.last_seen_at is null or s.last_seen_at > ?)""", params).fetchone()
    return dict(row) if row else None


def _alive(row):
    now = _now()
    seen = _when(row.get("last_seen_at"))
    return _when(row["expires_at"]) > now and (seen is None or seen > now - timedelta(days=IDLE_DAYS))


def _access_fresh(row):
    expiry = _when(row.get("access_expires_at"))
    return bool(expiry) and expiry - _now() > ACCESS_MARGIN


# Recently read sessions, so a burst of requests does not reread the same row every time.
_cache = {}
_refresh_locks = {}
_locks_guard = threading.Lock()
_last_purge = None


def _forget(digest=None, user_id=None):
    for key, (_, row) in list(_cache.items()):
        if key == digest or (user_id and row["user_id"] == user_id):
            _cache.pop(key, None)


def _remember(row):
    _cache[row["token_hash"]] = (time.monotonic(), row)
    return row


def _load(token):
    hit = _cache.get(_digest(token))
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS and _alive(hit[1]):
        return hit[1]
    row = _session_row(token)
    if not row:
        _forget(_digest(token))
        return None
    return _remember(row)


def _touch(row):
    """Record use at most every SEEN_EVERY, so normal browsing does not write on every request."""
    now = _now()
    seen = _when(row.get("last_seen_at"))
    if seen and now - seen < SEEN_EVERY:
        return
    with _connection() as connection:
        if POSTGRES:
            connection.execute("update accident.auth_sessions set last_seen_at = %s where token_hash = %s",
                               (now, row["token_hash"]))
        else:
            connection.execute("update auth_sessions set last_seen_at = ? where token_hash = ?",
                               (now.isoformat(), row["token_hash"]))
    row["last_seen_at"] = _stamp(now)


def _refresh(token, force=False):
    """Renew the Supabase tokens once per session even when several requests arrive together.
    Returns the updated row, or None after deleting a session whose refresh token was rejected."""
    digest = _digest(token)
    with _locks_guard:
        lock = _refresh_locks.setdefault(digest, threading.Lock())
    with lock:
        row = _session_row(token)
        if not row or not row.get("refresh_ciphertext"):
            _forget(digest)
            return None
        if not force and _access_fresh(row):
            return _remember(row)
        try:
            credentials = supabase_auth.refresh(decrypt(row["refresh_ciphertext"]))
        except supabase_auth.AuthError as error:
            if _transient(error):
                raise _unavailable(error) from error
            delete_session(token)
            return None
        if not credentials.get("access_token") or not credentials.get("refresh_token"):
            delete_session(token)
            return None
        # Save first: the old refresh token is used up once Supabase answers.
        update_supabase_session(token, credentials)
        identity = credentials.get("user") or _identity(credentials["access_token"])
        if not identity or identity.get("id") != row["user_id"] or not identity.get("email_confirmed_at"):
            delete_session(token)
            return None
        row = _session_row(token)
        return _remember(row) if row else None


def _identity(access):
    """The Supabase user for an access token, or None when Supabase rejects the token."""
    try:
        return supabase_auth.user(access)
    except supabase_auth.AuthError as error:
        if _transient(error):
            raise _unavailable(error) from error
        return None


def get_session_user(token):
    """Per-request login check: the app session only. Supabase Auth is asked just when the saved
    access token is about to expire (then refreshed), not on every request."""
    if not token:
        return None
    _purge_if_due()
    row = _load(token)
    if not row or not row.get("access_ciphertext"):
        return None
    if not _access_fresh(row):
        row = _refresh(token)
        if not row:
            return None
    _touch(row)
    return _user({**row, "id": row["user_id"]})


def supabase_session(token):
    """Strong check before account changes (identity, links, nickname): always asks Supabase Auth."""
    row = _load(token) if token else None
    if not row or not row.get("access_ciphertext"):
        return None
    if not _access_fresh(row):
        row = _refresh(token)
        if not row:
            return None
    identity = _identity(decrypt(row["access_ciphertext"]))
    if identity is None:
        # Rejected before its expiry (e.g. signed out on Supabase): one forced refresh decides.
        row = _refresh(token, force=True)
        if not row:
            return None
        identity = _identity(decrypt(row["access_ciphertext"]))
        if identity is None:
            delete_session(token)
            return None
    if identity.get("id") != row["user_id"] or not identity.get("email_confirmed_at"):
        return None
    _touch(row)
    return {"user": _user({**row, "id": row["user_id"]}), "access": decrypt(row["access_ciphertext"]),
            "identity": identity}


def stored_access(token):
    """The saved access token for signing out, without asking Supabase."""
    row = _session_row(token)
    return decrypt(row["access_ciphertext"]) if row and row.get("access_ciphertext") else None


def update_supabase_session(token, credentials):
    digest = _digest(token)
    expiry = _now() + timedelta(seconds=int(credentials.get("expires_in", 3600)))
    with _connection() as connection:
        if POSTGRES:
            connection.execute("""update accident.auth_sessions set access_ciphertext = %s,
                refresh_ciphertext = %s, access_expires_at = %s where token_hash = %s""",
                (encrypt(credentials["access_token"]), encrypt(credentials["refresh_token"]), expiry, digest))
        else:
            connection.execute("""update auth_sessions set access_ciphertext = ?,
                refresh_ciphertext = ?, access_expires_at = ? where token_hash = ?""",
                (encrypt(credentials["access_token"]), encrypt(credentials["refresh_token"]), expiry.isoformat(), digest))
    _forget(digest)


def delete_session(token):
    if not token:
        return
    digest = _digest(token)
    with _connection() as connection:
        if POSTGRES:
            connection.execute("delete from accident.auth_sessions where token_hash = %s", (digest,))
        else:
            connection.execute("delete from auth_sessions where token_hash = ?", (digest,))
    _forget(digest)
    _refresh_locks.pop(digest, None)


def purge_expired_sessions():
    """Delete sessions past SESSION_DAYS or unused for IDLE_DAYS. Runs at login and once a day."""
    global _last_purge
    now = _now()
    params = (_stamp(now), _stamp(now - timedelta(days=IDLE_DAYS)))
    with _connection() as connection:
        if POSTGRES:
            connection.execute("""delete from accident.auth_sessions
                where expires_at <= %s or last_seen_at <= %s""", params)
        else:
            connection.execute("delete from auth_sessions where expires_at <= ? or last_seen_at <= ?", params)
    _last_purge = time.monotonic()


def _purge_if_due():
    if _last_purge is None or time.monotonic() - _last_purge >= PURGE_EVERY:
        purge_expired_sessions()


def nickname_available(value):
    _, key = normalize_nickname(value)
    with _connection() as connection:
        if POSTGRES:
            row = connection.execute("select id from accident.auth_users where nickname_key = %s", (key,)).fetchone()
        else:
            row = connection.execute("select id from auth_users where nickname_key = ?", (key,)).fetchone()
    return row is None


def user_by_nickname(value):
    """The app user with this confirmed nickname, or None (for local tools like scripts/seed_fake_demo.py)."""
    _, key = normalize_nickname(value)
    with _connection() as connection:
        if POSTGRES:
            row = connection.execute("""select id, provider, email_ciphertext, nickname
                from accident.auth_users where nickname_key = %s""", (key,)).fetchone()
        else:
            row = connection.execute("""select id, provider, email_ciphertext, nickname
                from auth_users where nickname_key = ?""", (key,)).fetchone()
    return _user(row)


def set_nickname(user_id, value):
    nickname, key = normalize_nickname(value)
    try:
        with _connection() as connection:
            if POSTGRES:
                row = connection.execute("""update accident.auth_users
                    set nickname = %s, nickname_key = %s where id = %s and nickname is null
                    returning id, provider, email_ciphertext, nickname""", (nickname, key, user_id)).fetchone()
            else:
                changed = connection.execute("""update auth_users set nickname = ?, nickname_key = ?
                    where id = ? and nickname is null""", (nickname, key, user_id)).rowcount
                if not changed:
                    raise ValueError("확정한 닉네임은 변경할 수 없습니다")
                row = connection.execute("""select id, provider, email_ciphertext, nickname
                    from auth_users where id = ?""", (user_id,)).fetchone()
    except (sqlite3.IntegrityError, UniqueViolation) as error:
        raise ValueError("이미 사용 중인 닉네임입니다") from error
    if not row:
        raise ValueError("확정한 닉네임은 변경할 수 없습니다")
    _forget(user_id=user_id)
    return _user(row)
