"""Persistence backend selected by environment configuration."""

import os
import time

from . import sqlite_store
from .db_url import ENV_KEY, is_postgres_url

# SUPABASE_URL holds the PostgreSQL connection URL (no API key). Empty means local SQLite.
_url = (os.getenv(ENV_KEY) or "").strip()
if is_postgres_url(_url):
    from . import postgres_store as _selected
    _selected.warm_up()  # connects in the background while the server starts
elif _url:
    raise RuntimeError(f"{ENV_KEY}에는 Supabase 대시보드 [Connect] > Session pooler의 PostgreSQL 접속 URL(postgresql://...)을 "
                       "넣어 주세요. https:// 프로젝트 주소와 secret key 방식은 더 이상 쓰지 않습니다")
else:
    _selected = sqlite_store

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
save_node_review = _selected.save_node_review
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
create_bang_post_share = _selected.create_bang_post_share
resolve_bang_post_share = _selected.resolve_bang_post_share
add_bang_post_report = _selected.add_bang_post_report
add_bang_comment_report = _selected.add_bang_comment_report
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
