"""Local case inputs and original uploads for the single-user prototype."""

import json
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .case_record import case_number, created_day, validate_accident_date
from .email_crypto import decrypt_share_token, encrypt_share_token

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
        if "case_number" not in {row[1] for row in connection.execute("pragma table_info(created_cases)")}:
            connection.execute("alter table created_cases add column case_number text")
        connection.execute("create unique index if not exists created_cases_case_number_idx on created_cases(case_number)")
        if not connection.execute("select 1 from sqlite_master where type = 'table' and name = 'case_number_daily'").fetchone():
            _renumber_by_created_day(connection)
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
            token_hash text primary key, case_id text not null, created_at text not null,
            label text not null default '기존 공유 링크', token_ciphertext blob, revoked_at text)""")
        share_columns = {row[1] for row in connection.execute("pragma table_info(share_links)")}
        for name, definition in (("label", "text not null default '기존 공유 링크'"),
                                 ("token_ciphertext", "blob"), ("revoked_at", "text")):
            if name not in share_columns:
                connection.execute(f"alter table share_links add column {name} {definition}")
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
            author_id text,
            text text not null,
            created_at text not null,
            edited_at text
        )""")
        post_columns = {row[1] for row in connection.execute("pragma table_info(bang_posts)")}
        if not {"title", "author_id", "edited_at"} <= post_columns:
            connection.execute("begin immediate")
            post_columns = {row[1] for row in connection.execute("pragma table_info(bang_posts)")}
            if "title" not in post_columns:
                connection.execute("alter table bang_posts add column title text not null default ''")
            if "author_id" not in post_columns:
                connection.execute("alter table bang_posts add column author_id text")
            if "edited_at" not in post_columns:
                connection.execute("alter table bang_posts add column edited_at text")
            connection.commit()
        if "deleted_at" not in post_columns:
            connection.execute("alter table bang_posts add column deleted_at text")
        if "visible_to_all" not in post_columns:
            connection.execute("alter table bang_posts add column visible_to_all integer not null default 0")
        if "removed_at" not in post_columns:
            connection.execute("alter table bang_posts add column removed_at text")
        connection.execute("create index if not exists bang_posts_case_section_idx on bang_posts(case_id, section, id)")
        connection.execute("""create table if not exists bang_comments (
            id integer primary key autoincrement,
            post_id integer not null references bang_posts(id) on delete cascade,
            text text not null,
            author_id text,
            parent_id integer references bang_comments(id) on delete set null,
            example_parent_id integer,
            created_at text not null,
            edited_at text
        )""")
        comment_columns = {row[1] for row in connection.execute("pragma table_info(bang_comments)")}
        if not {"author_id", "parent_id", "example_parent_id", "edited_at"} <= comment_columns:
            connection.execute("begin immediate")
            comment_columns = {row[1] for row in connection.execute("pragma table_info(bang_comments)")}
            if "author_id" not in comment_columns:
                connection.execute("alter table bang_comments add column author_id text")
            if "parent_id" not in comment_columns:
                connection.execute("alter table bang_comments add column parent_id integer references bang_comments(id) on delete set null")
            if "example_parent_id" not in comment_columns:
                connection.execute("alter table bang_comments add column example_parent_id integer")
            if "edited_at" not in comment_columns:
                connection.execute("alter table bang_comments add column edited_at text")
            connection.commit()
        connection.execute("create index if not exists bang_comments_post_idx on bang_comments(post_id, id)")
        connection.execute("create index if not exists bang_comments_parent_idx on bang_comments(parent_id)")
        connection.execute("""create table if not exists bang_attachments (
            id integer primary key autoincrement,
            post_id integer not null references bang_posts(id) on delete cascade,
            name text not null,
            mime text not null,
            content blob not null
        )""")
        connection.execute("create index if not exists bang_attachments_post_idx on bang_attachments(post_id, id)")
        connection.execute("""create table if not exists bang_post_shares (
            token_hash text primary key,
            post_id integer not null references bang_posts(id) on delete cascade,
            source_share_hash text
        )""")
        connection.execute("create index if not exists bang_post_shares_post_idx on bang_post_shares(post_id)")
        connection.execute("""create table if not exists bang_post_reports (
            post_id integer not null references bang_posts(id) on delete cascade,
            reporter_id text not null,
            reason text not null,
            created_at text not null,
            primary key(post_id, reporter_id)
        )""")
        connection.execute("""create table if not exists bang_comment_reports (
            post_id integer not null references bang_posts(id) on delete cascade,
            comment_key text not null,
            reporter_id text not null,
            reason text not null,
            created_at text not null,
            primary key(post_id, comment_key, reporter_id)
        )""")
        yield connection
        connection.commit()
    finally:
        connection.close()


def list_created_cases(owner_id: str):
    """Only the logged-in owner's cases."""
    with _db() as connection:
        rows = connection.execute(
            "select id, title, accident_date, created_at, owner_id, case_number from created_cases "
            "where owner_id = ? order by created_at desc, id desc",
            (owner_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_created_case(case_id: str):
    with _db() as connection:
        row = connection.execute(
            "select id, title, accident_date, created_at, owner_id, case_number from created_cases where id = ?",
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
        connection.execute("begin immediate")
        day = created_day(record["created_at"])
        record["case_number"] = case_number(day, _next_case_sequence(connection, day))
        connection.execute(
            "insert into created_cases(id, title, accident_date, created_at, owner_id, case_number) values(?, ?, ?, ?, ?, ?)",
            tuple(record[key] for key in ("id", "title", "accident_date", "created_at", "owner_id", "case_number")),
        )
    return record


def _renumber_by_created_day(connection):
    """한 번만: 예전(사고일 기준) 번호를 만든 날 기준으로 다시 매기고, 날짜별 마지막 순번 표를 만든다."""
    connection.commit()
    connection.execute("begin immediate")  # 다른 연결이 동시에 하지 않게 잠그고 다시 확인한다
    if connection.execute("select 1 from sqlite_master where type = 'table' and name = 'case_number_daily'").fetchone():
        connection.commit()
        return
    connection.execute("create table case_number_daily (created_on text primary key, last_value integer not null)")
    rows = connection.execute("select id, created_at from created_cases order by created_at, id").fetchall()
    connection.execute("update created_cases set case_number = null")
    last = {}
    for row in rows:
        day = created_day(row["created_at"])
        last[day] = last.get(day, 0) + 1
        connection.execute("update created_cases set case_number = ? where id = ?", (case_number(day, last[day]), row["id"]))
    connection.executemany("insert into case_number_daily(created_on, last_value) values(?, ?)", list(last.items()))
    connection.commit()  # 아래 스키마 정리가 'begin immediate'로 새 트랜잭션을 연다


def _next_case_sequence(connection, day):
    row = connection.execute("""insert into case_number_daily(created_on, last_value) values(?, 1)
        on conflict(created_on) do update set last_value = last_value + 1
        returning last_value""", (day,)).fetchone()
    if row["last_value"] > 99999:
        raise ValueError("오늘 발급할 수 있는 사건번호를 모두 썼습니다")
    return row["last_value"]


def get_case_input(case_id: str):
    with _db() as connection:
        row = connection.execute("select data from case_inputs where case_id = ?", (case_id,)).fetchone()
    return json.loads(row["data"]) if row else {}


def list_bang_posts(case_id, section, *, include_section=None):
    with _db() as connection:
        rows = connection.execute("""select p.id, p.section, p.title, p.text, p.author_id,
            coalesce(u.nickname, sl.label) as author_name, p.visible_to_all,
            p.created_at as at, p.edited_at, p.removed_at,
            (select count(*) from bang_comments where post_id = p.id) as comment_count
            from bang_posts p left join auth_users u on u.id = p.author_id
            left join share_links sl on sl.token_hash = substr(p.author_id, 7)
            where p.case_id = ? and p.section in (?, ?) and p.deleted_at is null order by p.id desc""",
            (case_id, section, include_section or section)).fetchall()
    return [dict(row) for row in rows]


def add_bang_post(case_id, section, title, text, author_id, limit, *, attachments=()):
    now = datetime.now(timezone.utc).isoformat()
    with _db() as connection:
        post = connection.execute("""insert into bang_posts(case_id, section, title, text, author_id, created_at)
            select ?, ?, ?, ?, ?, ? where (select count(*) from bang_posts where case_id = ? and section = ? and deleted_at is null) < ?
            returning id""", (case_id, section, title, text, author_id, now, case_id, section, limit)).fetchone()
        if not post:
            return False
        if attachments:
            connection.executemany("insert into bang_attachments(post_id, name, mime, content) values (?, ?, ?, ?)",
                                   [(post["id"], *attachment) for attachment in attachments])
        return True


def list_bang_attachments(case_id, post_id):
    with _db() as connection:
        rows = connection.execute("""select a.id, a.name, a.mime, length(a.content) as size from bang_attachments a
            join bang_posts p on p.id = a.post_id where p.case_id = ? and p.id = ? and p.deleted_at is null order by a.id""",
            (case_id, post_id)).fetchall()
    return [dict(row) for row in rows]


def get_bang_attachment(case_id, post_id, attachment_id):
    with _db() as connection:
        row = connection.execute("""select a.name, a.mime, a.content from bang_attachments a
            join bang_posts p on p.id = a.post_id where p.case_id = ? and p.id = ? and a.id = ? and p.deleted_at is null""",
            (case_id, post_id, attachment_id)).fetchone()
    return dict(row) if row else None


def get_bang_post(case_id, post_id):
    with _db() as connection:
        row = connection.execute("""select p.id, p.section, p.title, p.text, p.author_id,
            coalesce(u.nickname, sl.label) as author_name, p.visible_to_all, p.created_at as at, p.edited_at, p.removed_at,
            (select count(*) from bang_comments where post_id = p.id) as comment_count
            from bang_posts p left join auth_users u on u.id = p.author_id
            left join share_links sl on sl.token_hash = substr(p.author_id, 7)
            where p.case_id = ? and p.id = ? and p.deleted_at is null""",
            (case_id, post_id)).fetchone()
    return dict(row) if row else None


def update_bang_post(case_id, post_id, author_id, title, text):
    with _db() as connection:
        row = connection.execute("""update bang_posts set title = ?, text = ?, edited_at = ?
            where case_id = ? and id = ? and author_id = ? and deleted_at is null and removed_at is null returning edited_at""",
            (title, text, datetime.now(timezone.utc).isoformat(), case_id, post_id, author_id)).fetchone()
    return row["edited_at"] if row else None


def update_bang_post_with_attachments(case_id, post_id, author_id, title, text, keep_ids, attachments):
    with _db() as connection:
        post = connection.execute("""select id from bang_posts where case_id = ? and id = ?
            and author_id = ? and deleted_at is null and removed_at is null""", (case_id, post_id, author_id)).fetchone()
        if not post:
            return None
        existing = connection.execute("select id, length(content) as size from bang_attachments where post_id = ?",
                                      (post_id,)).fetchall()
        by_id = {row["id"]: row["size"] for row in existing}
        retained = set(keep_ids)
        if len(retained) != len(keep_ids) or not retained.issubset(by_id):
            raise ValueError("유지할 첨부 파일 목록이 올바르지 않습니다")
        if len(retained) + len(attachments) > 5 or sum(by_id[file_id] for file_id in retained) + sum(len(data) for _, _, data in attachments) > 20 * 1024 * 1024:
            raise ValueError("파일은 최대 5개, 합계 20MB까지 첨부할 수 있습니다")
        edited_at = datetime.now(timezone.utc).isoformat()
        connection.execute("update bang_posts set title = ?, text = ?, edited_at = ? where id = ?",
                           (title, text, edited_at, post_id))
        connection.executemany("delete from bang_attachments where post_id = ? and id = ?",
                               [(post_id, file_id) for file_id in by_id if file_id not in retained])
        connection.executemany("insert into bang_attachments(post_id, name, mime, content) values (?, ?, ?, ?)",
                               [(post_id, *attachment) for attachment in attachments])
        return edited_at


def delete_bang_post(case_id, post_id, author_id):
    """글을 실제로 지운다. 다른 사람 댓글이 있으면 제목·본문·첨부만 지우고 댓글은 남긴다('삭제된 글입니다').
    SQLite는 외래키 연쇄 삭제가 꺼져 있어 딸린 기록을 직접 지운다."""
    with _db() as connection:
        found = connection.execute("""select id from bang_posts where case_id = ? and id = ? and author_id = ?
            and deleted_at is null and removed_at is null""", (case_id, post_id, author_id)).fetchone()
        if not found:
            return False
        others = connection.execute("""select 1 from bang_comments where post_id = ?
            and (author_id is null or author_id != ?) limit 1""", (post_id, author_id)).fetchone()
        for table in ("bang_post_reports", "bang_post_shares", "bang_attachments"):
            connection.execute(f"delete from {table} where post_id = ?", (post_id,))
        if others:
            return connection.execute("update bang_posts set title = '', text = '', removed_at = ? where id = ?",
                                      (datetime.now(timezone.utc).isoformat(), post_id)).rowcount == 1
        for table in ("bang_comment_reports", "bang_comments"):
            connection.execute(f"delete from {table} where post_id = ?", (post_id,))
        return connection.execute("delete from bang_posts where id = ?", (post_id,)).rowcount == 1


def set_bang_post_visibility(case_id, post_id, visible):
    with _db() as connection:
        return connection.execute("""update bang_posts set visible_to_all = ?
            where case_id = ? and id = ? and author_id like 'share:%' and deleted_at is null""",
            (int(visible), case_id, post_id)).rowcount == 1


def list_bang_comments(case_id, post_id):
    with _db() as connection:
        rows = connection.execute("""select c.id, c.text, c.author_id, c.parent_id, c.example_parent_id,
            coalesce(u.nickname, sl.label) as author_name,
            c.created_at as at, c.edited_at
            from bang_posts p left join bang_comments c on c.post_id = p.id
            left join auth_users u on u.id = c.author_id
            left join share_links sl on sl.token_hash = substr(c.author_id, 7)
            where p.case_id = ? and p.id = ? and p.deleted_at is null order by c.id""", (case_id, post_id)).fetchall()
    return [dict(row) for row in rows if row["id"] is not None] if rows else None


def add_bang_comment(case_id, post_id, text, author_id, *, parent_id=None, example_parent_id=None):
    now = datetime.now(timezone.utc).isoformat()
    with _db() as connection:
        row = connection.execute("""insert into bang_comments(post_id, text, author_id, created_at, parent_id, example_parent_id)
            select p.id, ?, ?, ?, ?, ? from bang_posts p where p.case_id = ? and p.id = ? and p.deleted_at is null
            and (? is null or exists(select 1 from bang_comments parent
                where parent.id = ? and parent.post_id = p.id))
            returning id, text, author_id, parent_id, example_parent_id, created_at as at, edited_at,
                coalesce((select nickname from auth_users where id = bang_comments.author_id),
                    (select label from share_links where token_hash = substr(bang_comments.author_id, 7))) as author_name""",
            (text, author_id, now, parent_id, example_parent_id, case_id, post_id, parent_id, parent_id)).fetchone()
    return dict(row) if row else None


def update_bang_comment(case_id, post_id, comment_id, author_id, text):
    with _db() as connection:
        row = connection.execute("""update bang_comments set text = ?, edited_at = ?
            where id = ? and post_id = ? and author_id = ?
            and exists(select 1 from bang_posts where id = bang_comments.post_id and case_id = ?)
            returning edited_at""",
            (text, datetime.now(timezone.utc).isoformat(), comment_id, post_id, author_id, case_id)).fetchone()
    return row["edited_at"] if row else None


def delete_bang_comment(case_id, post_id, comment_id, author_id):
    with _db() as connection:
        deleted = connection.execute("""delete from bang_comments
            where id = ? and post_id = ? and author_id = ?
            and exists(select 1 from bang_posts where id = bang_comments.post_id and case_id = ?)""",
            (comment_id, post_id, author_id, case_id))
        if deleted.rowcount:
            connection.execute("update bang_comments set parent_id = null where parent_id = ?", (comment_id,))
        return deleted.rowcount == 1


def save_case_input(case_id: str, data: dict, *, title: str | None = None, accident_date: str | None = None):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _db() as connection:
        if title is not None or accident_date is not None:  # 사건번호는 만든 날 기준이라 사고일을 고쳐도 그대로 둔다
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


def create_share_link(case_id: str, label: str = "공유자"):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    token = secrets.token_urlsafe(32)
    with _db() as connection:
        connection.execute("""insert into share_links(token_hash, case_id, created_at, label, token_ciphertext)
            values (?, ?, ?, ?, ?)""", (hashlib.sha256(token.encode()).hexdigest(), case_id,
            datetime.now(timezone.utc).isoformat(timespec="seconds"), label, encrypt_share_token(token)))
    return token


def list_share_links(case_id: str):
    with _db() as connection:
        rows = connection.execute("""select token_hash, label, token_ciphertext, created_at, revoked_at
            from share_links where case_id = ? order by created_at desc, token_hash desc""", (case_id,)).fetchall()
    return [{"id": row["token_hash"], "label": row["label"],
             "token": decrypt_share_token(row["token_ciphertext"]) if row["token_ciphertext"] else None,
             "created_at": row["created_at"], "revoked_at": row["revoked_at"]} for row in rows]


def initial_bang_board(case_id):
    record = get_created_case(case_id)
    if not record:
        return None
    chart_no = get_case_input(case_id).get("selected_chart_no") or ""
    posts = list_bang_posts(case_id, f"type:{chart_no}:Q&A", include_section=f"type:{chart_no}:자료공유") if chart_no else []
    return {"owner_id": record["owner_id"], "chart_no": chart_no,
            "share_links": list_share_links(case_id), "posts": posts}


def shared_case(token: str):
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _db() as connection:
        row = connection.execute("""select c.id, c.title, c.accident_date, c.created_at, c.owner_id, c.case_number,
            s.label as share_label
            from share_links s join created_cases c on c.id = s.case_id
            where s.token_hash = ? and s.revoked_at is null""", (digest,)).fetchone()
    return dict(row) if row else None


def revoke_share_link(case_id: str, token: str):
    return revoke_share_link_by_id(case_id, hashlib.sha256(token.encode()).hexdigest())


def revoke_share_link_by_id(case_id: str, link_id: str):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    with _db() as connection:
        return connection.execute("""update share_links set revoked_at = ?
            where case_id = ? and token_hash = ? and revoked_at is null""",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), case_id, link_id)).rowcount == 1


def set_share_link_enabled(case_id: str, link_id: str, enabled: bool):
    with _db() as connection:
        return connection.execute("""update share_links
            set revoked_at = case when ? then null else coalesce(revoked_at, ?) end
            where case_id = ? and token_hash = ?""",
            (enabled, datetime.now(timezone.utc).isoformat(timespec="seconds"), case_id, link_id)).rowcount == 1
