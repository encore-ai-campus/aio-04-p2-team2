"""Supabase PostgreSQL persistence through one connection URL (SUPABASE_URL in .env), no API key.

Connections are pooled and reused. Uploaded originals are stored in accident.case_files.content.
Error messages never include the connection URL or password.
"""

import atexit
import hashlib
import os
import secrets
import sys
import threading
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool, PoolTimeout

from .case_record import (CASE_TABLES, OLD_CASE_COLUMNS, OLD_CASE_TABLES, RESET_DONE_TABLE, RESET_NOTICE, case_number, created_day,
                          validate_accident_date)
from .db_url import ENV_KEY, normalize
from .email_crypto import decrypt_share_token, encrypt_share_token

URL = normalize(os.environ[ENV_KEY])
_pool = None
_pool_lock = threading.Lock()
_community_schema_lock = threading.Lock()
_community_schema_ready = False
_case_number_schema_lock = threading.Lock()
_analysis_schema_lock = threading.Lock()
_analysis_schema_ready = False
_case_number_schema_ready = False
_COMMUNITY_SCHEMA = Path(__file__).resolve().parents[3] / "supabase" / "accident_community.sql"

_CASE = "id, title, accident_date, created_at, owner_id, case_number"
_FILE = "id, case_id, name, title, evidence_code, mime, size, sha256, created_at"


def _get_pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            # autocommit: one round trip per statement (no BEGIN/COMMIT), which matters for a distant region.
            # prepare_threshold=None keeps the Supabase transaction pooler (port 6543) working too.
            _pool = ConnectionPool(URL, min_size=1, max_size=4, timeout=15, open=True, name="supabase",
                                   kwargs={"autocommit": True, "prepare_threshold": None,
                                           "row_factory": dict_row, "connect_timeout": 10})
            atexit.register(_pool.close, timeout=2)
    return _pool


def check_connection():
    """Connect once at startup. Raises with the reason (password hidden) so the server does not start without Supabase."""
    try:
        psycopg.connect(URL, connect_timeout=10, prepare_threshold=None).close()
    except psycopg.Error as error:
        message = _first_line(error)
        password = unquote(urlsplit(URL).password or "")
        if len(password) >= 4:
            message = message.replace(password, "***").replace(quote(password, safe=""), "***")
        raise RuntimeError(f"Supabase DB 연결 실패로 서버를 시작하지 않습니다: {message}") from None


_CASE_SCHEMA = Path(__file__).resolve().parents[3] / "supabase" / "accident_schema.sql"


def reset_old_case_tables():
    """서버가 켜질 때: 사건 표가 예전 구조면 사건 데이터를 지우고 새 구조로 다시 만든다. 로그인 표는 남긴다.
    DB마다 단 한 번만 한다: 끝나면(또는 처음부터 새 구조면) 표시 표를 남기고, 표시가 있으면 다시 보지 않는다.
    서버 여러 대가 동시에 켜져도 잠금으로 한 대만 처리한다. 초기화했으면 True."""
    with psycopg.connect(URL, connect_timeout=10, prepare_threshold=None) as connection:
        with connection.transaction():
            connection.execute("select pg_advisory_xact_lock(hashtext('dma_reset_old_case_tables'))")
            if connection.execute(f"select to_regclass('accident.{RESET_DONE_TABLE}')").fetchone()[0]:
                return False
            old = connection.execute("""select exists(select 1 from information_schema.tables
                    where table_schema = 'accident' and table_name = any(%s))
                or exists(select 1 from information_schema.columns
                    where table_schema = 'accident' and (table_name || '.' || column_name) = any(%s))""",
                (list(OLD_CASE_TABLES), [f"{table}.{column}" for table, column in OLD_CASE_COLUMNS])).fetchone()[0]
            if old:
                for table in CASE_TABLES:
                    connection.execute(f"drop table if exists accident.{table} cascade")
                for path in (_CASE_SCHEMA, _COMMUNITY_SCHEMA):
                    connection.execute(path.read_text(encoding="utf-8"), prepare=False)
            connection.execute(f"""create table accident.{RESET_DONE_TABLE} (done_at timestamptz not null default now(),
                reset boolean not null)""")
            connection.execute(f"alter table accident.{RESET_DONE_TABLE} enable row level security")
            connection.execute(f"revoke all on accident.{RESET_DONE_TABLE} from anon, authenticated")
            connection.execute(f"insert into accident.{RESET_DONE_TABLE}(reset) values (%s)", (old,))
    if not old:
        return False
    print(f"[저장소] {RESET_NOTICE}", file=sys.stderr, flush=True)
    return True


def warm_up():
    """Start opening the first connection in the background, so the first request does not wait for it."""
    _get_pool()


def _first_line(error):
    return (str(error).strip().splitlines() or [type(error).__name__])[0][:200]


def _connect_error():
    """The real reason the pool could not connect (wrong URL or password, network)."""
    try:
        psycopg.connect(URL, connect_timeout=10).close()
    except psycopg.Error as error:
        return _first_line(error)
    return "연결 대기 시간 초과"


@contextmanager
def _conn():
    try:
        with _get_pool().connection() as connection:
            yield connection
    except PoolTimeout:
        raise RuntimeError(f"Supabase DB 연결 실패: {_connect_error()}") from None


def _text(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def _row(row):
    return {key: _text(value) for key, value in row.items()} if row else None


def _read(work):
    """Run a read; if the server dropped idle connections, discard the broken ones and retry once."""
    for attempt in (1, 2):
        try:
            with _conn() as connection:
                return work(connection)
        except psycopg.OperationalError as error:
            if attempt == 2:
                raise RuntimeError(f"Supabase DB 연결 실패: {_first_line(error)}") from None
            _get_pool().check()  # tests every idle connection, replaces the dead ones


def _all(sql, params=()):
    return _read(lambda connection: [_row(row) for row in connection.execute(sql, params).fetchall()])


def _first(sql, params=()):
    return _read(lambda connection: _row(connection.execute(sql, params).fetchone()))


def _write(sql, params=(), missing="사건이 없습니다"):
    """Run one statement: atomic by itself in autocommit, a savepoint when already inside a transaction."""
    try:
        with _conn() as connection:
            with nullcontext() if connection.autocommit else connection.transaction():
                cursor = connection.execute(sql, params)
                return cursor.fetchone() if cursor.description else cursor.rowcount
    except psycopg.errors.ForeignKeyViolation:
        raise ValueError(missing) from None
    except psycopg.OperationalError as error:
        raise RuntimeError(f"Supabase DB 연결 실패: {_first_line(error)}") from None


def _ensure_community_schema():
    """소통공간 표가 없거나 예전 구조면 supabase/accident_community.sql을 한 번 실행한다."""
    global _community_schema_ready
    with _community_schema_lock:
        if _community_schema_ready:
            return
        with _conn() as connection:
            row = connection.execute("""select count(*) = 9 and to_regclass('accident.bang_attachments') is not null as ready
                from information_schema.columns
                where table_schema = 'accident' and (table_name, column_name) in
                    (('bang_posts', 'title'), ('bang_posts', 'author_id'), ('bang_posts', 'edited_at'),
                     ('bang_posts', 'visible_to_all'), ('bang_posts', 'removed_at'),
                     ('bang_comments', 'author_id'), ('bang_comments', 'parent_id'),
                     ('bang_comments', 'example_parent_id'), ('bang_comments', 'edited_at'))""").fetchone()
            if not row["ready"]:
                with connection.transaction():
                    connection.execute("select pg_advisory_xact_lock(604620202)")
                    connection.execute(_COMMUNITY_SCHEMA.read_text(encoding="utf-8"), prepare=False)
        _community_schema_ready = True


def _ensure_case_number_schema():
    """날짜별 사건번호 순번 표(supabase/accident_schema.sql에도 있다)."""
    global _case_number_schema_ready
    with _case_number_schema_lock:
        if _case_number_schema_ready:
            return
        with _conn() as connection:
            connection.execute("""create table if not exists accident.case_number_daily (
                created_on date primary key, last_value integer not null)""")
        _case_number_schema_ready = True


def _ensure_analysis_schema():
    """[분석 결과] 저장 표(supabase/accident_schema.sql에도 있다). 이미 초기화한 DB에서도 쓸 수 있게 없으면 만든다."""
    global _analysis_schema_ready
    with _analysis_schema_lock:
        if _analysis_schema_ready:
            return
        with _conn() as connection:
            connection.execute("""create table if not exists accident.case_analysis (
                case_id text not null references accident.created_cases(id) on delete cascade,
                kind text not null, data jsonb not null, updated_at timestamptz not null default now(),
                primary key(case_id, kind))""")
            connection.execute("alter table accident.case_analysis enable row level security")
            connection.execute("revoke all on accident.case_analysis from anon, authenticated")
        _analysis_schema_ready = True


def get_case_analysis(case_id, kind):
    _ensure_analysis_schema()
    row = _first("select data from accident.case_analysis where case_id = %s and kind = %s", (case_id, kind))
    return row["data"] if row else None


def save_case_analysis(case_id, kind, data):
    _ensure_analysis_schema()
    _write("""insert into accident.case_analysis(case_id, kind, data) values (%s, %s, %s)
        on conflict (case_id, kind) do update set data = excluded.data, updated_at = now()""", (case_id, kind, Jsonb(data)))


def clear_case_analysis():
    """시험용."""
    _ensure_analysis_schema()
    _write("delete from accident.case_analysis")


def _next_case_sequence(connection, day):
    row = connection.execute("""insert into accident.case_number_daily as daily(created_on, last_value)
        values (%s::date, 1) on conflict(created_on) do update
        set last_value = daily.last_value + 1
        where daily.last_value < 99999 returning last_value""", (day,)).fetchone()
    if not row:
        raise ValueError("오늘 발급할 수 있는 사건번호를 모두 썼습니다")
    return row["last_value"]


def list_bang_posts(case_id, section, *, include_section=None):
    _ensure_community_schema()
    return _all("""select p.id, p.section, p.title, p.text, p.author_id,
        coalesce(u.nickname, sl.label) as author_name, p.visible_to_all, p.created_at as at, p.edited_at, p.removed_at,
        (select count(*) from accident.bang_comments where post_id = p.id) as comment_count
        from accident.bang_posts p left join accident.auth_users u on u.id = p.author_id
        left join accident.share_links sl on sl.token_hash = substring(p.author_id from 7)
        where p.case_id = %s and p.section in (%s, %s) order by p.id desc""",
        (case_id, section, include_section or section))


def initial_bang_board(case_id):
    """Read the board's case input, links, and posts in one database round trip."""
    _ensure_community_schema()
    return _first("""select c.owner_id, coalesce(i.data->>'selected_chart_no', '') as chart_no,
        coalesce((select jsonb_agg(jsonb_build_object('id', s.token_hash, 'label', s.label,
            'revoked_at', s.revoked_at) order by s.created_at desc, s.token_hash desc)
            from accident.share_links s where s.case_id = c.id), '[]'::jsonb) as share_links,
        coalesce((select jsonb_agg(jsonb_build_object('id', p.id, 'section', p.section,
            'title', p.title, 'text', p.text, 'author_id', p.author_id,
            'author_name', coalesce(u.nickname, sl.label), 'visible_to_all', p.visible_to_all,
            'at', p.created_at, 'edited_at', p.edited_at, 'removed_at', p.removed_at,
            'comment_count', (select count(*) from accident.bang_comments where post_id = p.id))
            order by p.id desc)
            from accident.bang_posts p
            left join accident.auth_users u on u.id = p.author_id
            left join accident.share_links sl on sl.token_hash = substring(p.author_id from 7)
            where p.case_id = c.id
            and p.section in (concat('type:', i.data->>'selected_chart_no', ':Q&A'),
                              concat('type:', i.data->>'selected_chart_no', ':자료공유'))),
            '[]'::jsonb) as posts
        from accident.created_cases c left join accident.case_inputs i on i.case_id = c.id
        where c.id = %s""", (case_id,))


def add_bang_post(case_id, section, title, text, author_id, limit, *, attachments=()):
    _ensure_community_schema()
    with _conn() as connection, connection.transaction():
        case = connection.execute("select id from accident.created_cases where id = %s for update", (case_id,)).fetchone()
        if not case:
            raise ValueError("사건이 없습니다")
        post = connection.execute("""insert into accident.bang_posts(case_id, section, title, text, author_id)
            select %s, %s, %s, %s, %s
            where (select count(*) from accident.bang_posts where case_id = %s and section = %s) < %s
            returning id""", (case_id, section, title, text, author_id, case_id, section, limit)).fetchone()
        if not post:
            return False
        if attachments:
            with connection.cursor() as cursor:
                cursor.executemany("insert into accident.bang_attachments(post_id, name, mime, content) values (%s, %s, %s, %s)",
                                   [(post["id"], *attachment) for attachment in attachments])
        return True


def list_bang_attachments(case_id, post_id):
    _ensure_community_schema()
    return _all("""select a.id, a.name, a.mime, octet_length(a.content) as size from accident.bang_attachments a
        join accident.bang_posts p on p.id = a.post_id where p.case_id = %s and p.id = %s order by a.id""",
        (case_id, post_id))


def get_bang_attachment(case_id, post_id, attachment_id):
    _ensure_community_schema()
    return _first("""select a.name, a.mime, a.content from accident.bang_attachments a
        join accident.bang_posts p on p.id = a.post_id where p.case_id = %s and p.id = %s and a.id = %s""",
        (case_id, post_id, attachment_id))


def get_bang_post(case_id, post_id):
    _ensure_community_schema()
    return _first("""select p.id, p.section, p.title, p.text, p.author_id,
        coalesce(u.nickname, sl.label) as author_name, p.visible_to_all, p.created_at as at, p.edited_at, p.removed_at,
        (select count(*) from accident.bang_comments where post_id = p.id) as comment_count
        from accident.bang_posts p left join accident.auth_users u on u.id = p.author_id
        left join accident.share_links sl on sl.token_hash = substring(p.author_id from 7)
        where p.case_id = %s and p.id = %s""", (case_id, post_id))


def update_bang_post(case_id, post_id, author_id, title, text):
    _ensure_community_schema()
    row = _write("""update accident.bang_posts set title = %s, text = %s, edited_at = statement_timestamp()
        where case_id = %s and id = %s and author_id = %s and removed_at is null returning edited_at""",
        (title, text, case_id, post_id, author_id))
    return _text(row["edited_at"]) if row else None


def update_bang_post_with_attachments(case_id, post_id, author_id, title, text, keep_ids, attachments):
    _ensure_community_schema()
    with _conn() as connection, connection.transaction():
        post = connection.execute("""select id from accident.bang_posts where case_id = %s and id = %s
            and author_id = %s and removed_at is null for update""", (case_id, post_id, author_id)).fetchone()
        if not post:
            return None
        rows = connection.execute("""select id, octet_length(content) as size from accident.bang_attachments
            where post_id = %s for update""", (post_id,)).fetchall()
        by_id = {row["id"]: row["size"] for row in rows}
        retained = set(keep_ids)
        if len(retained) != len(keep_ids) or not retained.issubset(by_id):
            raise ValueError("유지할 첨부 파일 목록이 올바르지 않습니다")
        if len(retained) + len(attachments) > 5 or sum(by_id[file_id] for file_id in retained) + sum(len(data) for _, _, data in attachments) > 20 * 1024 * 1024:
            raise ValueError("파일은 최대 5개, 합계 20MB까지 첨부할 수 있습니다")
        edited = connection.execute("""update accident.bang_posts set title = %s, text = %s,
            edited_at = statement_timestamp() where id = %s returning edited_at""",
            (title, text, post_id)).fetchone()
        connection.execute("delete from accident.bang_attachments where post_id = %s and id <> all(%s::bigint[])",
                           (post_id, keep_ids))
        if attachments:
            with connection.cursor() as cursor:
                cursor.executemany("insert into accident.bang_attachments(post_id, name, mime, content) values (%s, %s, %s, %s)",
                                   [(post_id, *attachment) for attachment in attachments])
        return _text(edited["edited_at"])


def delete_bang_post(case_id, post_id, author_id):
    _ensure_community_schema()
    # 글을 실제로 지운다(딸린 기록은 on delete cascade). 다른 사람 댓글이 있으면 제목·본문·첨부만 지우고
    # 댓글은 남긴다('삭제된 글입니다'). 한 문장으로 처리해 중간에 끊기지 않는다.
    row = _write("""with target as (
            select id from accident.bang_posts where case_id = %s and id = %s and author_id = %s
            and removed_at is null),
        keep as (
            select t.id from target t where exists (select 1 from accident.bang_comments c
                where c.post_id = t.id and c.author_id is distinct from %s)),
        files as (delete from accident.bang_attachments where post_id in (select id from keep)),
        cleared as (update accident.bang_posts set title = '', text = '', removed_at = statement_timestamp()
            where id in (select id from keep) returning id),
        removed as (delete from accident.bang_posts
            where id in (select id from target) and id not in (select id from keep) returning id)
        select (select count(*) from cleared) + (select count(*) from removed) as changed""",
                 (case_id, post_id, author_id, author_id))
    return bool(row and row["changed"])


def set_bang_post_visibility(case_id, post_id, visible):
    _ensure_community_schema()
    return _write("""update accident.bang_posts set visible_to_all = %s
        where case_id = %s and id = %s and author_id like 'share:%%'""",
        (visible, case_id, post_id)) == 1


def list_bang_comments(case_id, post_id):
    _ensure_community_schema()
    rows = _all("""select c.id, c.text, c.author_id, c.parent_id, c.example_parent_id,
        coalesce(u.nickname, sl.label) as author_name,
        c.created_at as at, c.edited_at
        from accident.bang_posts p left join accident.bang_comments c on c.post_id = p.id
        left join accident.auth_users u on u.id = c.author_id
        left join accident.share_links sl on sl.token_hash = substring(c.author_id from 7)
        where p.case_id = %s and p.id = %s order by c.id""", (case_id, post_id))
    return [row for row in rows if row["id"] is not None] if rows else None


def add_bang_comment(case_id, post_id, text, author_id, *, parent_id=None, example_parent_id=None):
    _ensure_community_schema()
    return _row(_write("""insert into accident.bang_comments(post_id, text, author_id, parent_id, example_parent_id)
        select p.id, %s, %s, %s, %s from accident.bang_posts p where p.case_id = %s and p.id = %s
        and (%s::bigint is null or exists(select 1 from accident.bang_comments parent
            where parent.id = %s and parent.post_id = p.id for key share))
        for key share
        returning id, text, author_id, parent_id, example_parent_id, created_at as at, edited_at,
            coalesce((select nickname from accident.auth_users where id = bang_comments.author_id),
                (select label from accident.share_links where token_hash = substring(bang_comments.author_id from 7))) as author_name""",
        (text, author_id, parent_id, example_parent_id, case_id, post_id, parent_id, parent_id)))


def update_bang_comment(case_id, post_id, comment_id, author_id, text):
    _ensure_community_schema()
    row = _write("""update accident.bang_comments c set text = %s, edited_at = statement_timestamp()
        from accident.bang_posts p where p.id = c.post_id and p.case_id = %s
        and c.post_id = %s and c.id = %s and c.author_id = %s returning c.edited_at""",
        (text, case_id, post_id, comment_id, author_id))
    return _text(row["edited_at"]) if row else None


def delete_bang_comment(case_id, post_id, comment_id, author_id):
    _ensure_community_schema()
    return _write("""delete from accident.bang_comments c using accident.bang_posts p
        where p.id = c.post_id and p.case_id = %s
        and c.post_id = %s and c.id = %s and c.author_id = %s""",
        (case_id, post_id, comment_id, author_id)) == 1


def list_created_cases(owner_id):
    """Only the logged-in owner's cases."""
    _ensure_case_number_schema()
    return _all(f"select {_CASE} from accident.created_cases where owner_id = %s "
                "order by created_at desc, id desc", (owner_id,))


def get_created_case(case_id):
    _ensure_case_number_schema()
    return _first(f"select {_CASE} from accident.created_cases where id = %s", (case_id,))


def create_case(title, accident_date, owner_id):
    title = title.strip()
    if not 1 <= len(title) <= 100:
        raise ValueError("사건명은 1~100자로 입력해 주세요")
    validate_accident_date(accident_date)
    _ensure_case_number_schema()
    record = {"id": "CASE-" + secrets.token_hex(5).upper(), "title": title, "accident_date": accident_date,
              "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "owner_id": owner_id}
    with _conn() as connection:
        with connection.transaction():
            day = created_day(record["created_at"])
            record["case_number"] = case_number(day, _next_case_sequence(connection, day))
            connection.execute("""insert into accident.created_cases
                (id, title, accident_date, created_at, owner_id, case_number)
                values (%(id)s, %(title)s, %(accident_date)s, %(created_at)s, %(owner_id)s, %(case_number)s)""", record)
    return record


def get_case_input(case_id):
    row = _first("select data from accident.case_inputs where case_id = %s", (case_id,))
    return row["data"] if row else {}


def save_case_input(case_id, data, *, title=None, accident_date=None):
    if accident_date is not None:
        _ensure_case_number_schema()
        with _conn() as connection:
            with connection.transaction():
                row = connection.execute("select id from accident.created_cases where id = %s for update", (case_id,)).fetchone()
                if not row:
                    raise ValueError("사건이 없습니다")
                # 사건번호는 만든 날 기준이라 사고일을 고쳐도 그대로 둔다
                connection.execute("""update accident.created_cases set title = coalesce(%s, title),
                    accident_date = %s::date where id = %s""", (title, accident_date, case_id))
                connection.execute("""insert into accident.case_inputs(case_id, data, updated_at)
                    values (%s, %s, now()) on conflict (case_id) do update
                    set data = excluded.data, updated_at = excluded.updated_at""", (case_id, Jsonb(data)))
        return data
    query = ("insert into accident.case_inputs(case_id, data, updated_at) values (%s, %s, now()) "
             "on conflict (case_id) do update set data = excluded.data, updated_at = excluded.updated_at")
    params = (case_id, Jsonb(data))
    if title is not None:
        query = ("with updated as (update accident.created_cases set title = coalesce(%s, title), "
                 "accident_date = coalesce(%s::date, accident_date) where id = %s) ") + query
        params = (title, accident_date, case_id, *params)
    _write(query, params)
    return data


def list_case_files(case_id):
    return _all(f"select {_FILE} from accident.case_files where case_id = %s order by created_at desc, id desc",
                (case_id,))


def get_case_file(case_id, file_id):
    return _first(f"select {_FILE} from accident.case_files where case_id = %s and id = %s", (case_id, file_id))


def read_case_file(case_id, file_id):
    row = _first("select content from accident.case_files where case_id = %s and id = %s", (case_id, file_id))
    if not row or row["content"] is None:
        raise ValueError("파일이 없습니다")
    return bytes(row["content"])


def add_case_file(case_id, name, evidence_code, mime, content, sha256, title=""):
    row = _write(f"""insert into accident.case_files(id, case_id, name, title, evidence_code, mime, size, sha256, content)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s) returning {_FILE}""",
                 (secrets.token_hex(16), case_id, name, title or name, evidence_code, mime, len(content), sha256, content))
    return _row(row)


def replace_case_file(case_id, file_id, name, mime, content, sha256):
    row = _write(f"""update accident.case_files set name = %s, mime = %s, size = %s, sha256 = %s, content = %s
        where case_id = %s and id = %s returning {_FILE}""",
                 (name, mime, len(content), sha256, content, case_id, file_id))
    if not row:
        raise ValueError("파일이 없습니다")
    return _row(row)


def update_case_file_title(case_id, file_id, title):
    row = _write(f"update accident.case_files set title = %s where case_id = %s and id = %s returning {_FILE}",
                 (title, case_id, file_id))
    if not row:
        raise ValueError("파일이 없습니다")
    return _row(row)


def delete_case_file(case_id, file_id):
    if not _write("delete from accident.case_files where case_id = %s and id = %s", (case_id, file_id)):
        raise ValueError("파일이 없습니다")


def _estimate(row):
    row = _row(row)
    return {"file_id": row["file_id"], **row["data"], "confirmed_at": row["confirmed_at"], "updated_at": row["updated_at"]}


_ESTIMATES = """select e.file_id, e.data, e.confirmed_at, e.updated_at
    from accident.case_estimates e join accident.case_files f on f.id = e.file_id
    where e.case_id = %s and f.evidence_code = 'E16' order by e.updated_at desc, e.file_id desc"""


def list_case_estimates(case_id):
    return _read(lambda connection: [_estimate(row) for row in connection.execute(_ESTIMATES, (case_id,)).fetchall()])


def save_case_estimate(case_id, file_id, data, confirmed):
    _write("""insert into accident.case_estimates(file_id, case_id, data, confirmed_at, updated_at)
        values (%s, %s, %s, case when %s then clock_timestamp() end, clock_timestamp())
        on conflict (file_id) do update set data = excluded.data, confirmed_at = excluded.confirmed_at,
        updated_at = excluded.updated_at""", (file_id, case_id, Jsonb(data), confirmed), missing="파일이 없습니다")


def get_node_reviews(case_id):
    rows = _all("select node_id, fingerprint from accident.case_node_reviews where case_id = %s", (case_id,))
    return {row["node_id"]: row["fingerprint"] for row in rows}


def save_node_review(case_id, node_id, fingerprint):
    _write("""insert into accident.case_node_reviews(case_id, node_id, fingerprint, confirmed_at)
        values (%s, %s, %s, now()) on conflict (case_id, node_id)
        do update set fingerprint = excluded.fingerprint, confirmed_at = excluded.confirmed_at""",
           (case_id, node_id, fingerprint))


def remove_node_review(case_id, node_id):
    _write("delete from accident.case_node_reviews where case_id = %s and node_id = %s", (case_id, node_id))


_SNAPSHOT = f"""select
    (select data from accident.case_inputs where case_id = %(id)s) as input,
    coalesce((select json_agg(f order by f.created_at desc, f.id desc)
              from (select {_FILE} from accident.case_files where case_id = %(id)s) f), '[]'::json) as files,
    coalesce((select json_agg(e order by e.updated_at desc, e.file_id desc)
              from (select e.file_id, e.data, e.confirmed_at, e.updated_at
                    from accident.case_estimates e join accident.case_files f on f.id = e.file_id
                    where e.case_id = %(id)s and f.evidence_code = 'E16') e), '[]'::json) as estimates,
    coalesce((select json_object_agg(node_id, fingerprint)
              from accident.case_node_reviews where case_id = %(id)s), '{{}}'::json) as reviews"""


def case_snapshot(case_id):
    """Input, files, estimates and node reviews of a case in one round trip (one SQL statement)."""
    row = _first(_SNAPSHOT, {"id": case_id})
    return {"input": row["input"] or {}, "files": row["files"],
            "estimates": [_estimate(estimate) for estimate in row["estimates"]], "reviews": row["reviews"]}


def create_share_link(case_id, label="공유자"):
    token = secrets.token_urlsafe(32)
    _write("""insert into accident.share_links(token_hash, case_id, label, token_ciphertext)
        values (%s, %s, %s, %s)""",
        (hashlib.sha256(token.encode()).hexdigest(), case_id, label, encrypt_share_token(token)))
    return token


def list_share_links(case_id):
    rows = _all("""select token_hash, label, token_ciphertext, created_at, revoked_at
        from accident.share_links where case_id = %s order by created_at desc, token_hash desc""", (case_id,))
    return [{"id": row["token_hash"], "label": row["label"],
             "token": decrypt_share_token(row["token_ciphertext"]) if row["token_ciphertext"] else None,
             "created_at": row["created_at"], "revoked_at": row["revoked_at"]} for row in rows]


def shared_case(token):
    _ensure_case_number_schema()
    return _first(f"""select {', '.join('c.' + field.strip() for field in _CASE.split(','))}, s.label as share_label
        from accident.share_links s join accident.created_cases c on c.id = s.case_id
        where s.token_hash = %s and s.revoked_at is null""", (hashlib.sha256(token.encode()).hexdigest(),))


def revoke_share_link(case_id, token):
    return revoke_share_link_by_id(case_id, hashlib.sha256(token.encode()).hexdigest())


def revoke_share_link_by_id(case_id, link_id):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    return _write("""update accident.share_links set revoked_at = statement_timestamp()
        where case_id = %s and token_hash = %s and revoked_at is null""", (case_id, link_id)) == 1


def set_share_link_enabled(case_id, link_id, enabled):
    return _write("""update accident.share_links
        set revoked_at = case when %s then null else coalesce(revoked_at, statement_timestamp()) end
        where case_id = %s and token_hash = %s""", (enabled, case_id, link_id)) == 1
