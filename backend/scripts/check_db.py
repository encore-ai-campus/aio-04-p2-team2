"""Check SUPABASE_URL in the root .env before the server starts (run.bat / setup.bat call this).

- PostgreSQL URL (postgresql://...): connect once, show the host and round-trip time, and check the schema.
- Old https:// project URL: ask for the PostgreSQL URL (input hidden), then rewrite .env.
- Empty: stop. DMA_LOCAL_DB=1 (in .env or the environment) skips all of this and runs on local SQLite.
Exit code 0 lets the server start; 1 stops it. The password is never printed.
"""

import argparse
import getpass
import os
import statistics
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.db.case_record import OLD_CASE_COLUMNS, OLD_CASE_TABLES, RESET_DONE_TABLE, RESET_NOTICE  # noqa: E402
from app.db.db_url import ENV_KEY, is_postgres_url, normalize  # noqa: E402

OLD_KEY = "SUPABASE_SECRET_KEY"
ADD_LAST_SEEN_SQL = "  alter table accident.auth_sessions add column if not exists last_seen_at timestamptz;"
# Columns added after the first schema: (table, column)
NEWER_COLUMNS = (("auth_sessions", "last_seen_at"),)


def check(url):
    import psycopg

    password = unquote(urlsplit(url).password or "")
    try:
        with psycopg.connect(url, connect_timeout=10, prepare_threshold=None) as connection:
            times = []
            for _ in range(3):
                start = time.perf_counter()
                connection.execute("select 1").fetchone()
                times.append((time.perf_counter() - start) * 1000)
            has_schema = connection.execute("select to_regclass('accident.created_cases') is not null").fetchone()[0]
            found = {tuple(row) for row in connection.execute("""select table_name::text, column_name::text
                from information_schema.columns where table_schema = 'accident'""")}
            missing = {column for column in NEWER_COLUMNS if column not in found}
            # 사건 표가 예전 구조면 서버가 켜질 때 한 번 초기화한다(postgres_store.reset_old_case_tables)
            reset_done = connection.execute(f"select to_regclass('accident.{RESET_DONE_TABLE}') is not null").fetchone()[0]
            if not reset_done and ({table for table, _ in found} & set(OLD_CASE_TABLES) or set(OLD_CASE_COLUMNS) & found):
                missing.add(("old", "case_tables"))
    except psycopg.Error as error:
        message = (str(error).strip().splitlines() or [type(error).__name__])[0][:200]
        if len(password) >= 4:  # shorter strings would also mask unrelated text
            message = message.replace(password, "***").replace(quote(password, safe=""), "***")
        raise ValueError(f"연결 실패: {message}") from None
    return statistics.median(times), has_schema, missing


def save(env_file, url):
    """Write the entered URL to SUPABASE_URL, drop the old secret key line and keep every other line."""
    lines = env_file.read_text(encoding="utf-8-sig").splitlines() if env_file.exists() else []
    kept, placed = [], False
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key == OLD_KEY:
            continue
        if key == ENV_KEY:
            if not placed:
                kept.append(f"{ENV_KEY}={url}")
                placed = True
            continue
        kept.append(line)
    if not placed:
        kept.insert(0, f"{ENV_KEY}={url}")
    env_file.write_text("\n".join(kept) + "\n", encoding="utf-8")


def interactive():
    """True only for a real console. On Windows a NUL stdin also passes isatty(), and getpass would then wait forever."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    if os.name != "nt":
        return True
    import ctypes
    import msvcrt

    try:
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
    except OSError:
        return False
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(ctypes.c_uint32())))


def ask(reason):
    if not interactive():
        return ""
    print(reason)
    print("Supabase 대시보드 [Connect] > Session pooler URI에서 [YOUR-PASSWORD]를 DB 비밀번호로 바꾼 값입니다.")
    print("마우스 오른쪽 클릭 또는 Ctrl+V로 붙여넣으세요. 입력 내용은 화면에 보이지 않습니다.")
    return getpass.getpass(f"{ENV_KEY} (Enter = 건너뛰기): ").strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ask", action="store_true", help="ask for the URL also when SUPABASE_URL is empty")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args(argv)
    env = dotenv_values(args.env_file, encoding="utf-8-sig") if args.env_file.exists() else {}
    if (os.getenv("DMA_LOCAL_DB") or env.get("DMA_LOCAL_DB") or "").strip() == "1":
        print("[저장소] 로컬 SQLite 모드 (DMA_LOCAL_DB=1) · 이 컴퓨터에만 저장되고 Supabase 사건은 보이지 않습니다")
        return 0
    stored = (env.get(ENV_KEY) or "").strip()
    outdated = bool(stored) and not is_postgres_url(stored)

    url, entered = stored, False
    if outdated or (not stored and args.ask):
        url = ask(f"Supabase 연결 방식이 바뀌었습니다: {ENV_KEY}에 https:// 주소 대신 PostgreSQL 접속 URL을 넣습니다."
                  if outdated else "Supabase DB 접속 URL을 입력하세요. 비워 두면 서버를 시작하지 않습니다.")
        entered = bool(url)
    if outdated and not entered:
        print(f"[저장소] .env의 {ENV_KEY}를 PostgreSQL 접속 URL(postgresql://...)로 바꾼 뒤 다시 실행해 주세요.")
        return 1
    if not url:
        print(f"[저장소] .env의 {ENV_KEY}가 비어 있어 서버를 시작하지 않습니다. Supabase 접속 URL(postgresql://...)을 넣어 주세요.")
        return 1

    while True:
        try:
            url = normalize(url)
            ms, has_schema, missing = check(url)
            break
        except ValueError as error:
            print(f"[저장소] Supabase DB {error}")
            if not entered:
                print(f"[저장소] .env의 {ENV_KEY} 값과 인터넷 연결을 확인해 주세요.")
                return 1
            url = ask("다시 입력해 주세요.")
            if not url:
                return 1

    if entered:
        save(args.env_file, url)
        print(f"[저장소] .env의 {ENV_KEY}에 접속 URL을 저장했습니다."
              + (f" 쓰지 않는 {OLD_KEY} 줄은 지웠습니다." if env.get(OLD_KEY) else ""))
    print(f"[저장소] Supabase PostgreSQL 연결 확인: {urlsplit(url).hostname} (왕복 {ms:.0f}ms)")
    if not has_schema:
        print("[저장소] accident 스키마가 없습니다. supabase/accident_schema.sql을 SQL Editor에서 실행해 주세요.")
        return 1
    if ("auth_sessions", "last_seen_at") in missing:
        print("[저장소] 로그인 세션의 마지막 사용 시각 칸이 없어 로그인할 수 없습니다. SQL Editor에서 한 번 실행해 주세요:")
        print(ADD_LAST_SEEN_SQL)
        return 1
    if ("old", "case_tables") in missing:
        print(f"[저장소] 주의: 서버가 켜지면 {RESET_NOTICE.replace('초기화하고 새 구조로 만들었습니다', '초기화하고 새 구조로 만듭니다')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
