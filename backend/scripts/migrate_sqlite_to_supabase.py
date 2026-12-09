"""Copy existing local cases and originals to Supabase without deleting local data.

Run from the project root: .venv/Scripts/python.exe backend/scripts/migrate_sqlite_to_supabase.py --apply
Without --apply, print only a summary. Re-running skips records already in Supabase.
"""

import argparse
import json
import secrets
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
load_dotenv(ROOT / ".env")

from app.db import supabase_store as remote  # noqa: E402

TABLES = ("created_cases", "case_inputs", "case_files", "case_estimates", "case_node_reviews", "share_links")
LOCAL_DB = ROOT / "backend" / ".demo_state.sqlite3"
LOCAL_FILES = ROOT / "backend" / ".uploads"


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
        source = {table: rows(connection, table) for table in TABLES}
    finally:
        connection.close()
    print("Local records:", {table: len(source[table]) for table in TABLES})
    missing = [row for row in source["case_files"] if not (LOCAL_FILES / row["case_id"] / row["id"]).is_file()]
    if missing:
        raise SystemExit(f"Missing {len(missing)} original files; migration stopped")
    if not args.apply:
        print("Dry run only. Add --apply to copy these records.")
        return

    copied = {table: 0 for table in TABLES}
    for row in source["created_cases"]:
        if not remote.get_created_case(row["id"]):
            remote._insert("created_cases", row)
            copied["created_cases"] += 1
    for row in source["case_inputs"]:
        if not remote._one("case_inputs", case_id=row["case_id"]):
            row["data"] = json.loads(row["data"])
            remote._insert("case_inputs", row)
            copied["case_inputs"] += 1
    for row in source["case_files"]:
        if remote._one("case_files", id=row["id"]):
            continue
        content = (LOCAL_FILES / row["case_id"] / row["id"]).read_bytes()
        path = f"{row['case_id']}/{row['id']}/migrated-{secrets.token_hex(8)}"
        remote._upload(path, content, row["mime"])
        try:
            remote._insert("case_files", {**row, "storage_path": path})
        except Exception:
            remote._remove(path)
            raise
        copied["case_files"] += 1
    for row in source["case_estimates"]:
        if not remote._one("case_estimates", file_id=row["file_id"]):
            row["data"] = json.loads(row["data"])
            remote._insert("case_estimates", row)
            copied["case_estimates"] += 1
    for row in source["case_node_reviews"]:
        if not remote._one("case_node_reviews", case_id=row["case_id"], node_id=row["node_id"]):
            remote._insert("case_node_reviews", row)
            copied["case_node_reviews"] += 1
    for row in source["share_links"]:
        if not remote._one("share_links", token_hash=row["token_hash"]):
            remote._insert("share_links", row)
            copied["share_links"] += 1
    print("Copied records:", copied)
    print("Local SQLite database and files were kept.")


if __name__ == "__main__":
    migrate()
