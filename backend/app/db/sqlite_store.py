"""Local case inputs and original uploads for the single-user prototype."""

import json
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .case_record import validate_accident_date

DB_PATH = Path(os.getenv("DEMO_DB_PATH", Path(__file__).resolve().parents[2] / ".demo_state.sqlite3"))
UPLOAD_DIR = Path(os.getenv("DEMO_UPLOAD_DIR", Path(__file__).resolve().parents[2] / ".uploads"))


@contextmanager
def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("""create table if not exists created_cases (
            id text primary key,
            title text not null,
            accident_date text not null,
            created_at text not null
        )""")
        if "owner_id" not in {row[1] for row in connection.execute("pragma table_info(created_cases)")}:
            connection.execute("alter table created_cases add column owner_id text")
        connection.execute("""create table if not exists auth_users (
            id text primary key, provider text not null, provider_user_id text not null,
            email_ciphertext blob not null, nickname text, nickname_key text unique, created_at text not null,
            unique(provider, provider_user_id))""")
        connection.execute("""create table if not exists auth_sessions (
            token_hash text primary key, user_id text not null references auth_users(id),
            expires_at text not null)""")
        session_columns = {row[1] for row in connection.execute("pragma table_info(auth_sessions)")}
        for column in ("access_ciphertext", "refresh_ciphertext", "access_expires_at", "last_seen_at"):
            if column not in session_columns:
                connection.execute(f"alter table auth_sessions add column {column} text")
        connection.execute("""create table if not exists auth_social_links (
            user_id text not null references auth_users(id), provider text not null,
            identity_id text not null unique, primary key(user_id, provider))""")
        connection.execute("""create table if not exists share_links (
            token_hash text primary key, case_id text not null, created_at text not null)""")
        connection.execute("""create table if not exists case_inputs (
            case_id text primary key references created_cases(id),
            data text not null,
            updated_at text not null
        )""")
        connection.execute("""create table if not exists case_files (
            id text primary key,
            case_id text not null references created_cases(id),
            name text not null,
            evidence_code text not null,
            mime text not null,
            size integer not null,
            sha256 text not null,
            created_at text not null
        )""")
        if "title" not in {row[1] for row in connection.execute("pragma table_info(case_files)")}:
            connection.execute("alter table case_files add column title text not null default ''")
        connection.execute("""create table if not exists case_estimates (
            file_id text primary key,
            case_id text not null,
            data text not null,
            confirmed_at text,
            updated_at text not null
        )""")
        connection.execute("""create table if not exists case_node_reviews (
            case_id text not null,
            node_id text not null,
            fingerprint text not null,
            confirmed_at text not null,
            primary key(case_id, node_id)
        )""")
        connection.execute("""create table if not exists bang_posts (
            id integer primary key autoincrement,
            case_id text not null references created_cases(id) on delete cascade,
            section text not null,
            title text not null default '',
            text text not null,
            created_at text not null
        )""")
        if "title" not in {row[1] for row in connection.execute("pragma table_info(bang_posts)")}:
            connection.execute("begin immediate")
            if "title" not in {row[1] for row in connection.execute("pragma table_info(bang_posts)")}:
                connection.execute("alter table bang_posts add column title text not null default ''")
            connection.commit()
        connection.execute("create index if not exists bang_posts_case_section_idx on bang_posts(case_id, section, id)")
        connection.execute("""create table if not exists bang_comments (
            id integer primary key autoincrement,
            post_id integer not null references bang_posts(id) on delete cascade,
            text text not null,
            created_at text not null
        )""")
        connection.execute("create index if not exists bang_comments_post_idx on bang_comments(post_id, id)")
        yield connection
        connection.commit()
    finally:
        connection.close()


def list_created_cases(owner_id: str):
    """Only the logged-in owner's cases."""
    with _db() as connection:
        rows = connection.execute(
            "select id, title, accident_date, created_at, owner_id from created_cases "
            "where owner_id = ? order by created_at desc, id desc",
            (owner_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_created_case(case_id: str):
    with _db() as connection:
        row = connection.execute(
            "select id, title, accident_date, created_at, owner_id from created_cases where id = ?",
            (case_id,),
        ).fetchone()
    return dict(row) if row else None


def create_case(title: str, accident_date: str, owner_id: str | None):
    title = title.strip()
    if not 1 <= len(title) <= 100:
        raise ValueError("사건명은 1~100자로 입력해 주세요")
    validate_accident_date(accident_date)

    record = {
        "id": "CASE-" + secrets.token_hex(5).upper(),
        "title": title,
        "accident_date": accident_date,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "owner_id": owner_id,
    }
    with _db() as connection:
        connection.execute(
            "insert into created_cases(id, title, accident_date, created_at, owner_id) values(?, ?, ?, ?, ?)",
            tuple(record[key] for key in ("id", "title", "accident_date", "created_at", "owner_id")),
        )
    return record


def get_case_input(case_id: str):
    with _db() as connection:
        row = connection.execute("select data from case_inputs where case_id = ?", (case_id,)).fetchone()
    return json.loads(row["data"]) if row else {}


def list_bang_posts(case_id, section):
    with _db() as connection:
        rows = connection.execute("""select p.id, p.title, p.text, p.created_at as at,
            (select count(*) from bang_comments where post_id = p.id) as comment_count
            from bang_posts p where p.case_id = ? and p.section = ? order by p.id desc""",
            (case_id, section)).fetchall()
    return [dict(row) for row in rows]


def add_bang_post(case_id, section, title, text, limit):
    now = datetime.now(timezone.utc).isoformat()
    with _db() as connection:
        cursor = connection.execute("""insert into bang_posts(case_id, section, title, text, created_at)
            select ?, ?, ?, ?, ? where (select count(*) from bang_posts where case_id = ? and section = ?) < ?""",
            (case_id, section, title, text, now, case_id, section, limit))
        return cursor.rowcount == 1


def list_bang_comments(case_id, post_id):
    with _db() as connection:
        rows = connection.execute("""select c.id, c.text, c.created_at as at
            from bang_posts p left join bang_comments c on c.post_id = p.id
            where p.case_id = ? and p.id = ? order by c.id""", (case_id, post_id)).fetchall()
    return [dict(row) for row in rows if row["id"] is not None] if rows else None


def add_bang_comment(case_id, post_id, text):
    now = datetime.now(timezone.utc).isoformat()
    with _db() as connection:
        row = connection.execute("""insert into bang_comments(post_id, text, created_at)
            select id, ?, ? from bang_posts where case_id = ? and id = ?
            returning id, text, created_at as at""", (text, now, case_id, post_id)).fetchone()
    return dict(row) if row else None


def save_case_input(case_id: str, data: dict, *, title: str | None = None, accident_date: str | None = None):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _db() as connection:
        if title is not None or accident_date is not None:
            connection.execute("update created_cases set title = coalesce(?, title), "
                               "accident_date = coalesce(?, accident_date) where id = ?", (title, accident_date, case_id))
        connection.execute("""insert into case_inputs(case_id, data, updated_at) values(?, ?, ?)
            on conflict(case_id) do update set data = excluded.data, updated_at = excluded.updated_at""",
            (case_id, json.dumps(data, ensure_ascii=False), now))
    return data


def list_case_files(case_id: str):
    with _db() as connection:
        rows = connection.execute("""select id, case_id, name, title, evidence_code, mime, size, sha256, created_at
            from case_files where case_id = ? order by created_at desc, id desc""", (case_id,)).fetchall()
    return [dict(row) for row in rows]


def get_case_file(case_id: str, file_id: str):
    with _db() as connection:
        row = connection.execute("""select id, case_id, name, title, evidence_code, mime, size, sha256, created_at
            from case_files where case_id = ? and id = ?""", (case_id, file_id)).fetchone()
    return dict(row) if row else None


def read_case_file(case_id: str, file_id: str) -> bytes:
    if not get_case_file(case_id, file_id):
        raise ValueError("파일이 없습니다")
    return (UPLOAD_DIR / case_id / file_id).read_bytes()


def add_case_file(case_id: str, name: str, evidence_code: str, mime: str, content: bytes, sha256: str, title: str = ""):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    file_id = secrets.token_hex(16)
    folder = UPLOAD_DIR / case_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / file_id
    path.write_bytes(content)
    record = {"id": file_id, "case_id": case_id, "name": name, "title": title or name,
              "evidence_code": evidence_code, "mime": mime,
              "size": len(content), "sha256": sha256,
              "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        with _db() as connection:
            connection.execute("""insert into case_files(id, case_id, name, title, evidence_code, mime, size, sha256, created_at)
                values(:id, :case_id, :name, :title, :evidence_code, :mime, :size, :sha256, :created_at)""", record)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return record


def replace_case_file(case_id: str, file_id: str, name: str, mime: str, content: bytes, sha256: str):
    record = get_case_file(case_id, file_id)
    if not record:
        raise ValueError("파일이 없습니다")
    path = UPLOAD_DIR / case_id / file_id
    old_content = path.read_bytes()
    path.write_bytes(content)
    try:
        with _db() as connection:
            connection.execute("""update case_files set name = ?, mime = ?, size = ?, sha256 = ?
                where case_id = ? and id = ?""", (name, mime, len(content), sha256, case_id, file_id))
    except Exception:
        path.write_bytes(old_content)
        raise
    return get_case_file(case_id, file_id)


def update_case_file_title(case_id: str, file_id: str, title: str):
    if not get_case_file(case_id, file_id):
        raise ValueError("파일이 없습니다")
    with _db() as connection:
        connection.execute("update case_files set title = ? where case_id = ? and id = ?", (title, case_id, file_id))
    return get_case_file(case_id, file_id)


def delete_case_file(case_id: str, file_id: str):
    record = get_case_file(case_id, file_id)
    if not record:
        raise ValueError("파일이 없습니다")
    path = UPLOAD_DIR / case_id / file_id
    with _db() as connection:
        connection.execute("delete from case_estimates where case_id = ? and file_id = ?", (case_id, file_id))
        connection.execute("delete from case_files where case_id = ? and id = ?", (case_id, file_id))
    path.unlink(missing_ok=True)


def list_case_estimates(case_id: str):
    with _db() as connection:
        rows = connection.execute("""select e.file_id, e.data, e.confirmed_at, e.updated_at
            from case_estimates e join case_files f on f.id = e.file_id
            where e.case_id = ? and f.evidence_code = 'E16'
            order by e.updated_at desc, e.file_id desc""", (case_id,)).fetchall()
    return [{"file_id": row["file_id"], **json.loads(row["data"]),
             "confirmed_at": row["confirmed_at"], "updated_at": row["updated_at"]} for row in rows]


def save_case_estimate(case_id: str, file_id: str, data: dict, confirmed: bool):
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    with _db() as connection:
        connection.execute("""insert into case_estimates(file_id, case_id, data, confirmed_at, updated_at)
            values(?, ?, ?, ?, ?) on conflict(file_id) do update set
            data = excluded.data, confirmed_at = excluded.confirmed_at, updated_at = excluded.updated_at""",
            (file_id, case_id, json.dumps(data, ensure_ascii=False), now if confirmed else None, now))


def get_node_reviews(case_id: str):
    with _db() as connection:
        rows = connection.execute("select node_id, fingerprint from case_node_reviews where case_id = ?", (case_id,)).fetchall()
    return {row["node_id"]: row["fingerprint"] for row in rows}


def save_node_review(case_id: str, node_id: str, fingerprint: str):
    with _db() as connection:
        connection.execute("""insert into case_node_reviews(case_id, node_id, fingerprint, confirmed_at)
            values(?, ?, ?, ?) on conflict(case_id, node_id) do update set
            fingerprint = excluded.fingerprint, confirmed_at = excluded.confirmed_at""",
            (case_id, node_id, fingerprint, datetime.now(timezone.utc).isoformat(timespec="seconds")))


def create_share_link(case_id: str):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    token = secrets.token_urlsafe(32)
    with _db() as connection:
        connection.execute("insert into share_links values (?, ?, ?)",
                           (hashlib.sha256(token.encode()).hexdigest(), case_id,
                            datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return token


def shared_case(token: str):
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _db() as connection:
        row = connection.execute("""select c.id, c.title, c.accident_date, c.created_at, c.owner_id
            from share_links s join created_cases c on c.id = s.case_id where s.token_hash = ?""", (digest,)).fetchone()
    return dict(row) if row else None


def revoke_share_link(case_id: str, token: str):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    with _db() as connection:
        connection.execute("delete from share_links where case_id = ? and token_hash = ?",
                           (case_id, hashlib.sha256(token.encode()).hexdigest()))
