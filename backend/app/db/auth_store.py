"""Supabase Auth profiles, social links, and encrypted server sessions."""

import hashlib
import os
import re
import secrets
import sqlite3
import unicodedata
from datetime import datetime, timedelta, timezone

from psycopg.errors import UniqueViolation

from .db_url import ENV_KEY, is_postgres_url
from .email_crypto import decrypt, encrypt
from ..services import supabase_auth

POSTGRES = is_postgres_url(os.getenv(ENV_KEY))
NICKNAME_RE = re.compile(r"^[가-힣A-Za-z0-9_][가-힣A-Za-z0-9_ ]*[가-힣A-Za-z0-9_]$")
SESSION_DAYS = 30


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


def create_supabase_session(supabase_user, credentials):
    user = upsert_supabase_user(supabase_user)
    access = credentials.get("access_token")
    refresh = credentials.get("refresh_token")
    if not access or not refresh:
        raise ValueError("Supabase 세션 정보가 없습니다")
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    expiry = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    access_expiry = datetime.now(timezone.utc) + timedelta(seconds=int(credentials.get("expires_in", 3600)))
    with _connection() as connection:
        if POSTGRES:
            connection.execute("""insert into accident.auth_sessions
                (token_hash, user_id, expires_at, access_ciphertext, refresh_ciphertext, access_expires_at)
                values (%s, %s, %s, %s, %s, %s)""",
                (digest, user["id"], expiry, encrypt(access), encrypt(refresh), access_expiry))
        else:
            connection.execute("""insert into auth_sessions
                (token_hash, user_id, expires_at, access_ciphertext, refresh_ciphertext, access_expires_at)
                values (?, ?, ?, ?, ?, ?)""",
                (digest, user["id"], expiry.isoformat(), encrypt(access), encrypt(refresh), access_expiry.isoformat()))
    return token


def _session_row(token):
    if not token:
        return None
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _connection() as connection:
        if POSTGRES:
            row = connection.execute("""select s.*, u.provider, u.email_ciphertext,
                u.nickname from accident.auth_sessions s
                join accident.auth_users u on u.id = s.user_id
                where s.token_hash = %s and s.expires_at > now()""", (digest,)).fetchone()
        else:
            row = connection.execute("""select s.*, u.provider, u.email_ciphertext,
                u.nickname from auth_sessions s
                join auth_users u on u.id = s.user_id
                where s.token_hash = ? and s.expires_at > ?""",
                (digest, datetime.now(timezone.utc).isoformat())).fetchone()
    return dict(row) if row else None


def supabase_session(token):
    row = _session_row(token)
    if not row or not row.get("access_ciphertext"):
        return None
    access = decrypt(row["access_ciphertext"])
    try:
        identity = supabase_auth.user(access)
    except supabase_auth.AuthError:
        try:
            credentials = supabase_auth.refresh(decrypt(row["refresh_ciphertext"]))
            access = credentials["access_token"]
            identity = supabase_auth.user(access)
        except (supabase_auth.AuthError, KeyError):
            delete_session(token)
            return None
        update_supabase_session(token, credentials)
    if identity.get("id") != row["user_id"] or not identity.get("email_confirmed_at"):
        return None
    return {"user": _user({**row, "id": row["user_id"]}), "access": access, "identity": identity}


def update_supabase_session(token, credentials):
    digest = hashlib.sha256(token.encode()).hexdigest()
    expiry = datetime.now(timezone.utc) + timedelta(seconds=int(credentials.get("expires_in", 3600)))
    with _connection() as connection:
        if POSTGRES:
            connection.execute("""update accident.auth_sessions set access_ciphertext = %s,
                refresh_ciphertext = %s, access_expires_at = %s where token_hash = %s""",
                (encrypt(credentials["access_token"]), encrypt(credentials["refresh_token"]), expiry, digest))
        else:
            connection.execute("""update auth_sessions set access_ciphertext = ?,
                refresh_ciphertext = ?, access_expires_at = ? where token_hash = ?""",
                (encrypt(credentials["access_token"]), encrypt(credentials["refresh_token"]), expiry.isoformat(), digest))


def get_session_user(token):
    session = supabase_session(token)
    return session["user"] if session else None


def delete_session(token):
    if not token:
        return
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _connection() as connection:
        if POSTGRES:
            connection.execute("delete from accident.auth_sessions where token_hash = %s", (digest,))
        else:
            connection.execute("delete from auth_sessions where token_hash = ?", (digest,))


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
    return _user(row)
