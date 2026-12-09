"""Copy existing local cases and originals to Supabase (SUPABASE_URL in .env) without deleting local data.

Run from the project root: .venv/Scripts/python.exe backend/scripts/migrate_sqlite_to_supabase.py --apply
Without --apply, print only a summary. Re-running skips records already in Supabase.
"""

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
load_dotenv(ROOT / ".env")
if not os.getenv("SUPABASE_URL", "").startswith(("postgresql://", "postgres://")):
    raise SystemExit("Set SUPABASE_URL in .env to the PostgreSQL connection URL first")

from psycopg.types.json import Jsonb  # noqa: E402

from app.db import postgres_store as remote  # noqa: E402

LOCAL_DB = ROOT / "backend" / ".demo_state.sqlite3"
LOCAL_FILES = ROOT / "backend" / ".uploads"
COLUMNS = {
    "created_cases": ("id", "title", "accident_date", "created_at", "owner_id"),
    "case_inputs": ("case_id", "data", "updated_at"),
    "case_files": ("id", "case_id", "name", "title", "evidence_code", "mime", "size", "sha256", "created_at", "content"),
    "case_estimates": ("file_id", "case_id", "data", "confirmed_at", "updated_at"),
    "case_node_reviews": ("case_id", "node_id", "fingerprint", "confirmed_at"),
    "share_links": ("token_hash", "case_id", "created_at"),
}
JSON_COLUMNS = {"data"}


def rows(connection, table):
    return [dict(row) for row in connection.execute(f"select * from {table}")]


def migrate():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="copy records and original files")
    args = parser.parse_args()
    if not LOCAL_DB.exists():
        raise SystemExit("Local SQLite database not found")

    connection = sqlite3.connect(LOCAL_DB)
    connection.row_factory = sqlite3.Row
    try:
        source = {table: rows(connection, table) for table in COLUMNS}
    finally:
        connection.close()
    print("Local records:", {table: len(source[table]) for table in COLUMNS})
    missing = [row for row in source["case_files"] if not (LOCAL_FILES / row["case_id"] / row["id"]).is_file()]
    if missing:
        raise SystemExit(f"Missing {len(missing)} original files; migration stopped")
    if not args.apply:
        print("Dry run only. Add --apply to copy these records.")
        return

    for row in source["case_files"]:
        row["content"] = (LOCAL_FILES / row["case_id"] / row["id"]).read_bytes()
    copied = {table: 0 for table in COLUMNS}
    with remote._conn() as db, db.transaction():
        for table, columns in COLUMNS.items():
            sql = (f"insert into accident.{table}({', '.join(columns)}) "
                   f"values ({', '.join(['%s'] * len(columns))}) on conflict do nothing")
            for row in source[table]:
                values = [Jsonb(json.loads(row[c])) if c in JSON_COLUMNS else row.get(c) for c in columns]
                copied[table] += db.execute(sql, values).rowcount
    print("Copied records:", copied)
    print("Local SQLite database and files were kept.")


if __name__ == "__main__":
    migrate()
