"""Supabase PostgREST and private Storage persistence for created cases."""

import hashlib
import os
import secrets
from datetime import date, datetime, timezone
from urllib.parse import quote

import httpx

URL = os.environ["SUPABASE_URL"].rstrip("/")
KEY = os.environ["SUPABASE_SECRET_KEY"]
SCHEMA = "accident"
BUCKET = "case-originals"


def _now(timespec="seconds"):
    return datetime.now(timezone.utc).isoformat(timespec=timespec)


def _request(method, path, *, params=None, data=None, content=None, mime=None, storage=False, returning=False):
    headers = {"apikey": KEY, "Authorization": f"Bearer {KEY}"}
    if not storage:
        headers["Content-Profile" if method != "GET" else "Accept-Profile"] = SCHEMA
        if method != "GET":
            headers["Prefer"] = "return=representation" if returning else "return=minimal"
    if mime:
        headers["Content-Type"] = mime
    try:
        response = httpx.request(method, URL + path, params=params, json=data, content=content,
                                 headers=headers, timeout=120 if storage else 15)
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        # Never include the request URL or credentials in an API error.
        raise RuntimeError(f"Supabase 요청 실패 ({error.response.status_code}): {error.response.text[:300]}") from None
    except httpx.RequestError as error:
        raise RuntimeError(f"Supabase 연결 실패: {type(error).__name__}") from None
    if storage and method == "GET":
        return response.content
    return response.json() if response.content else None


def _rows(table, **filters):
    return _request("GET", f"/rest/v1/{table}", params={**{key: f"eq.{value}" for key, value in filters.items()}, "select": "*"}) or []


def _one(table, **filters):
    rows = _rows(table, **filters)
    return rows[0] if rows else None


def _insert(table, row):
    _request("POST", f"/rest/v1/{table}", data=row)


def _upsert(table, row, conflict):
    headers = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Profile": SCHEMA,
               "Prefer": "resolution=merge-duplicates,return=minimal"}
    try:
        response = httpx.post(URL + f"/rest/v1/{table}", params={"on_conflict": conflict}, json=row,
                              headers=headers, timeout=15)
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        raise RuntimeError(f"Supabase 요청 실패 ({error.response.status_code}): {error.response.text[:300]}") from None
    except httpx.RequestError as error:
        raise RuntimeError(f"Supabase 연결 실패: {type(error).__name__}") from None


def _update(table, values, **filters):
    _request("PATCH", f"/rest/v1/{table}", params={key: f"eq.{value}" for key, value in filters.items()}, data=values)


def _delete(table, **filters):
    _request("DELETE", f"/rest/v1/{table}", params={key: f"eq.{value}" for key, value in filters.items()})


def _storage_path(path):
    return f"/storage/v1/object/{quote(BUCKET, safe='')}/{quote(path, safe='/')}"


def _upload(path, content, mime):
    _request("POST", _storage_path(path), content=content, mime=mime, storage=True)


def _remove(path):
    _request("DELETE", f"/storage/v1/object/{quote(BUCKET, safe='')}", data={"prefixes": [path]}, storage=True)


_CASE_FIELDS = ("id", "title", "accident_date", "created_at", "owner_id")


def list_created_cases(owner_id):
    """The owner's cases plus cases created before accounts existed (no owner)."""
    return _request("GET", "/rest/v1/created_cases", params={
        "select": ",".join(_CASE_FIELDS), "or": f"(owner_id.eq.{owner_id},owner_id.is.null)",
        "order": "created_at.desc,id.desc"}) or []


def get_created_case(case_id):
    row = _one("created_cases", id=case_id)
    return {key: row[key] for key in _CASE_FIELDS} if row else None


def create_case(title, accident_date, owner_id):
    title = title.strip()
    if not 1 <= len(title) <= 100:
        raise ValueError("사건명은 1~100자로 입력해 주세요")
    try:
        parsed = date.fromisoformat(accident_date)
        if parsed.isoformat() != accident_date:
            raise ValueError
    except ValueError as error:
        raise ValueError("사고일을 YYYY-MM-DD 형식으로 입력해 주세요") from error
    if parsed > date.today():
        raise ValueError("사고일은 미래일 수 없습니다")
    row = {"id": "CASE-" + secrets.token_hex(5).upper(), "title": title,
           "accident_date": accident_date, "created_at": _now(), "owner_id": owner_id}
    _insert("created_cases", row)
    return row


def get_case_input(case_id):
    row = _one("case_inputs", case_id=case_id)
    return row["data"] if row else {}


def save_case_input(case_id, data):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    _upsert("case_inputs", {"case_id": case_id, "data": data, "updated_at": _now()}, "case_id")
    return data


_FILE_FIELDS = ("id", "case_id", "name", "title", "evidence_code", "mime", "size", "sha256", "created_at")


def _public_file(row):
    return {key: row[key] for key in _FILE_FIELDS} if row else None


def list_case_files(case_id):
    rows = _request("GET", "/rest/v1/case_files", params={"case_id": f"eq.{case_id}", "select": "*", "order": "created_at.desc,id.desc"}) or []
    return [_public_file(row) for row in rows]


def get_case_file(case_id, file_id):
    return _public_file(_one("case_files", case_id=case_id, id=file_id))


def read_case_file(case_id, file_id):
    row = _one("case_files", case_id=case_id, id=file_id)
    if not row:
        raise ValueError("파일이 없습니다")
    return _request("GET", f"/storage/v1/object/authenticated/{quote(BUCKET, safe='')}/{quote(row['storage_path'], safe='/')}", storage=True)


def add_case_file(case_id, name, evidence_code, mime, content, sha256, title=""):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    file_id = secrets.token_hex(16)
    path = f"{case_id}/{file_id}/{secrets.token_hex(8)}"
    row = {"id": file_id, "case_id": case_id, "name": name, "title": title or name,
           "evidence_code": evidence_code, "mime": mime, "size": len(content),
           "sha256": sha256, "created_at": _now(), "storage_path": path}
    _upload(path, content, mime)
    try:
        _insert("case_files", row)
    except Exception:
        _remove(path)
        raise
    return _public_file(row)


def replace_case_file(case_id, file_id, name, mime, content, sha256):
    old = _one("case_files", case_id=case_id, id=file_id)
    if not old:
        raise ValueError("파일이 없습니다")
    path = f"{case_id}/{file_id}/{secrets.token_hex(8)}"
    _upload(path, content, mime)
    try:
        _update("case_files", {"name": name, "mime": mime, "size": len(content),
                               "sha256": sha256, "storage_path": path}, case_id=case_id, id=file_id)
    except Exception:
        _remove(path)
        raise
    _remove(old["storage_path"])
    return get_case_file(case_id, file_id)


def update_case_file_title(case_id, file_id, title):
    if not get_case_file(case_id, file_id):
        raise ValueError("파일이 없습니다")
    _update("case_files", {"title": title}, case_id=case_id, id=file_id)
    return get_case_file(case_id, file_id)


def delete_case_file(case_id, file_id):
    row = _one("case_files", case_id=case_id, id=file_id)
    if not row:
        raise ValueError("파일이 없습니다")
    _remove(row["storage_path"])
    _delete("case_files", case_id=case_id, id=file_id)


def list_case_estimates(case_id):
    files = {row["id"] for row in _rows("case_files", case_id=case_id) if row["evidence_code"] == "E16"}
    rows = [row for row in _rows("case_estimates", case_id=case_id) if row["file_id"] in files]
    rows.sort(key=lambda row: (row["updated_at"], row["file_id"]), reverse=True)
    return [{"file_id": row["file_id"], **row["data"], "confirmed_at": row["confirmed_at"], "updated_at": row["updated_at"]} for row in rows]


def save_case_estimate(case_id, file_id, data, confirmed):
    now = _now("microseconds")
    _upsert("case_estimates", {"file_id": file_id, "case_id": case_id, "data": data,
                               "confirmed_at": now if confirmed else None, "updated_at": now}, "file_id")


def get_node_reviews(case_id):
    return {row["node_id"]: row["fingerprint"] for row in _rows("case_node_reviews", case_id=case_id)}


def save_node_review(case_id, node_id, fingerprint):
    _upsert("case_node_reviews", {"case_id": case_id, "node_id": node_id,
                                  "fingerprint": fingerprint, "confirmed_at": _now()}, "case_id,node_id")


def create_share_link(case_id):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    token = secrets.token_urlsafe(32)
    _insert("share_links", {"token_hash": hashlib.sha256(token.encode()).hexdigest(),
                             "case_id": case_id, "created_at": _now()})
    return token


def shared_case(token):
    row = _one("share_links", token_hash=hashlib.sha256(token.encode()).hexdigest())
    return get_created_case(row["case_id"]) if row else None


def revoke_share_link(case_id, token):
    if not get_created_case(case_id):
        raise ValueError("사건이 없습니다")
    _delete("share_links", case_id=case_id, token_hash=hashlib.sha256(token.encode()).hexdigest())
