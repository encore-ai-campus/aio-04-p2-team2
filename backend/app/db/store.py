"""Persistence backend selected by environment configuration."""

import os
from urllib.parse import urlsplit

from . import sqlite_store

_url = os.getenv("SUPABASE_URL")
_key = os.getenv("SUPABASE_SECRET_KEY")
if _url and _key:
    parsed = urlsplit(_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RuntimeError("SUPABASE_URL에는 PostgreSQL 접속 문자열이 아닌 Supabase HTTPS 프로젝트 URL을 입력해 주세요")
    from . import supabase_store as _selected
elif not _url and not _key:
    _selected = sqlite_store
else:
    raise RuntimeError("SUPABASE_URL과 SUPABASE_SECRET_KEY를 모두 설정해 주세요")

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
