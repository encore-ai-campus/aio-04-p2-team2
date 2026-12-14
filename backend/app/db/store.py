"""Persistence backend selected by environment configuration."""

import os
import sys
import time

from . import sqlite_store
from .db_url import ENV_KEY, is_postgres_url

# SUPABASE_URL holds the PostgreSQL connection URL (no API key). The app runs on Supabase unless DMA_LOCAL_DB=1 asks for
# local SQLite. Without the URL, or when Supabase cannot be reached at startup, the server refuses to start instead of
# quietly saving cases somewhere else. Tests and scripts that set DEMO_DB_PATH with no URL also use SQLite.
def _stop(message):
    """Stop startup with one readable line instead of a traceback (run.bat, uvicorn and the Render log alike)."""
    print(f"[저장소] {message}", file=sys.stderr, flush=True)
    raise SystemExit(1)


_url = (os.getenv(ENV_KEY) or "").strip()
LOCAL = (os.getenv("DMA_LOCAL_DB") or "").strip() == "1"
if LOCAL:
    if os.getenv("RENDER"):
        _stop("배포 서버에서는 DMA_LOCAL_DB=1을 쓸 수 없습니다. 배포 디스크는 재배포 때 지워집니다. 값을 지우거나 0으로 바꿔 주세요")
    print("[저장소] 로컬 SQLite 모드 (DMA_LOCAL_DB=1) · 이 컴퓨터에만 저장되고 Supabase 사건은 보이지 않습니다", file=sys.stderr, flush=True)
    _selected = sqlite_store
elif is_postgres_url(_url):
    from . import postgres_store as _selected
    try:
        _selected.check_connection()
        _selected.reset_old_case_tables()  # 예전 구조면 한 번 초기화(로그인 정보는 그대로)
    except RuntimeError as error:
        _stop(str(error))
    _selected.warm_up()  # opens the pool in the background while the server starts
elif _url:
    _stop(f"{ENV_KEY}에는 Supabase 대시보드 [Connect] > Session pooler의 PostgreSQL 접속 URL(postgresql://...)을 "
          "넣어 주세요. https:// 프로젝트 주소와 secret key 방식은 더 이상 쓰지 않습니다")
elif os.getenv("DEMO_DB_PATH"):
    _selected = sqlite_store
else:
    _stop(f"{ENV_KEY}가 비어 있어 서버를 시작하지 않습니다. 루트 .env에 Supabase 접속 URL(postgresql://...)을 넣어 주세요. "
          "오프라인 시험만 하려면 DMA_LOCAL_DB=1로 로컬 SQLite를 켭니다")
LOCAL = _selected is sqlite_store

get_case_input = _selected.get_case_input
list_case_files = _selected.list_case_files
get_case_file = _selected.get_case_file
read_case_file = _selected.read_case_file
add_case_file = _selected.add_case_file
replace_case_file = _selected.replace_case_file
update_case_file_title = _selected.update_case_file_title
delete_case_file = _selected.delete_case_file
list_case_estimates = _selected.list_case_estimates
save_case_estimate = _selected.save_case_estimate
get_node_reviews = _selected.get_node_reviews
get_case_analysis = _selected.get_case_analysis
save_case_analysis = _selected.save_case_analysis
clear_case_analysis = _selected.clear_case_analysis
save_node_review = _selected.save_node_review
remove_node_review = _selected.remove_node_review
create_share_link = _selected.create_share_link
list_share_links = _selected.list_share_links
shared_case = _selected.shared_case
revoke_share_link = _selected.revoke_share_link
revoke_share_link_by_id = _selected.revoke_share_link_by_id
set_share_link_enabled = _selected.set_share_link_enabled
list_bang_posts = _selected.list_bang_posts
initial_bang_board = _selected.initial_bang_board
add_bang_post = _selected.add_bang_post
list_bang_attachments = _selected.list_bang_attachments
get_bang_attachment = _selected.get_bang_attachment
get_bang_post = _selected.get_bang_post
update_bang_post = _selected.update_bang_post
update_bang_post_with_attachments = _selected.update_bang_post_with_attachments
delete_bang_post = _selected.delete_bang_post
set_bang_post_visibility = _selected.set_bang_post_visibility
list_bang_comments = _selected.list_bang_comments
add_bang_comment = _selected.add_bang_comment
update_bang_comment = _selected.update_bang_comment
delete_bang_comment = _selected.delete_bang_comment


# Case records (title, date, owner) are read on almost every case request but change only when the
# case info is saved. Keeping them briefly in memory saves a database round trip per request.
RECORD_SECONDS = 60
_records = {}


def _keep(record):
    _records[record["id"]] = (time.monotonic(), dict(record))
    return dict(record)


def get_created_case(case_id):
    hit = _records.get(case_id)
    if hit and time.monotonic() - hit[0] < RECORD_SECONDS:
        return dict(hit[1])
    record = _selected.get_created_case(case_id)
    if not record:
        _records.pop(case_id, None)
        return None
    return _keep(record)


def list_created_cases(owner_id):
    return [_keep(record) for record in _selected.list_created_cases(owner_id)]


def create_case(*args, **kwargs):
    return _keep(_selected.create_case(*args, **kwargs))


def save_case_input(case_id, data, *, title=None, accident_date=None):
    try:
        return _selected.save_case_input(case_id, data, title=title, accident_date=accident_date)
    finally:
        if title is not None or accident_date is not None:
            _records.pop(case_id, None)


def _composed_snapshot(case_id):
    return {"input": get_case_input(case_id), "files": list_case_files(case_id),
            "estimates": list_case_estimates(case_id), "reviews": get_node_reviews(case_id)}


# Input, files, estimates and reviews of one case; PostgreSQL answers it in one round trip.
case_snapshot = getattr(_selected, "case_snapshot", _composed_snapshot)
