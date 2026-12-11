"""Persistence backend selected by environment configuration."""

import os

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

list_created_cases = _selected.list_created_cases
get_created_case = _selected.get_created_case
create_case = _selected.create_case
get_case_input = _selected.get_case_input
save_case_input = _selected.save_case_input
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
shared_case = _selected.shared_case
revoke_share_link = _selected.revoke_share_link
list_bang_posts = _selected.list_bang_posts
add_bang_post = _selected.add_bang_post
list_bang_comments = _selected.list_bang_comments
add_bang_comment = _selected.add_bang_comment


def _composed_snapshot(case_id):
    return {"input": get_case_input(case_id), "files": list_case_files(case_id),
            "estimates": list_case_estimates(case_id), "reviews": get_node_reviews(case_id)}


# Input, files, estimates and reviews of one case; PostgreSQL answers it in one round trip.
case_snapshot = getattr(_selected, "case_snapshot", _composed_snapshot)
