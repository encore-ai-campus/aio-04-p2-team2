"""사건별 공유자 소통공간 게시글과 댓글."""
from base64 import b64decode
from hashlib import sha256
import re
from secrets import token_urlsafe
from typing import Annotated
from unicodedata import normalize
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Path, Request, Response
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from ...db.store import (
    add_bang_comment, add_bang_comment_report, add_bang_post, add_bang_post_report, create_bang_post_share, delete_bang_comment,
    delete_bang_post, get_bang_attachment, get_bang_post, get_case_input, get_created_case, list_bang_attachments, list_bang_comments,
    list_bang_posts, list_share_links, initial_bang_board, resolve_bang_post_share, set_bang_post_visibility, shared_case,
    update_bang_comment, update_bang_post, update_bang_post_with_attachments,
)
from ...services.chart_analysis import chart_options
from ..session import current_user

router = APIRouter()

BANG_SECTIONS = ["자료공유", "Q&A"]
EXAMPLE_SECTIONS = {
    "dashcam-time": "Q&A",
    "evidence-checklist": "자료공유",
    "repair-estimates": "Q&A",
}
EXAMPLE_COMMENT_IDS = {
    "dashcam-time": {1, 2},
    "evidence-checklist": {1, 2, 3, 4},
    "repair-estimates": set(),
}
BANG_MAX_TITLE, BANG_MAX_TEXT, BANG_MAX_POSTS = 100, 500, 200
GUEST_COOKIE = "dma_community_guest"
GUEST_AUTHOR_PREFIX = "guest:"
MAX_ATTACHMENTS = 5
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_TOTAL_ATTACHMENT_BYTES = 20 * 1024 * 1024
MAX_ATTACHMENT_REQUEST = (MAX_TOTAL_ATTACHMENT_BYTES * 4 // 3) + 8192
ATTACHMENT_TYPES = {
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".webp": ("image/webp", b"RIFF"),
    ".pdf": ("application/pdf", b"%PDF-"),
    ".txt": ("text/plain", b""),
}
BangId = Annotated[int, Path(ge=1, le=2**63 - 1)]


class BangText(BaseModel):
    text: str


class BangComment(BangText):
    parent_id: int | None = Field(default=None, ge=1, le=2**63 - 1)


class BangExampleComment(BangComment):
    example_parent_id: int | None = Field(default=None, ge=1)


class BangPost(BangText):
    title: str | None = None


class BangEdit(BangText):
    title: str


class BangReport(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class BangVisibility(BaseModel):
    visible_to_all: bool


class BangAttachment(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    data: str = Field(min_length=1, max_length=((MAX_ATTACHMENT_BYTES + 2) // 3) * 4)


class BangPostWithAttachments(BangPost):
    attachments: list[BangAttachment] = Field(min_length=1, max_length=MAX_ATTACHMENTS)


class BangEditWithAttachments(BangEdit):
    keep_attachment_ids: list[int] = Field(default_factory=list, max_length=MAX_ATTACHMENTS)
    attachments: list[BangAttachment] = Field(default_factory=list, max_length=MAX_ATTACHMENTS)


def _decode_attachments(files: list[BangAttachment]):
    attachments, total = [], 0
    for file in files:
        name = normalize("NFC", file.name).replace("\\", "/").rsplit("/", 1)[-1].strip()
        stem, dot, extension = name.rpartition(".")
        suffix = dot + extension.lower()
        if not stem or suffix not in ATTACHMENT_TYPES or any(ord(char) < 32 for char in name):
            raise HTTPException(400, "JPG, PNG, WEBP, PDF, TXT 파일만 첨부할 수 있습니다")
        mime, signature = ATTACHMENT_TYPES[suffix]
        try:
            content = b64decode(file.data, validate=True)
            if suffix == ".txt":
                content.decode("utf-8-sig")
        except ValueError as error:
            raise HTTPException(400, "파일을 읽을 수 없습니다. TXT는 UTF-8로 저장해 주세요") from error
        total += len(content)
        if len(content) > MAX_ATTACHMENT_BYTES or total > MAX_TOTAL_ATTACHMENT_BYTES:
            raise HTTPException(413, "파일은 개당 10MB, 합계 20MB까지 첨부할 수 있습니다")
        if not content or not content.startswith(signature) or (suffix == ".webp" and content[8:12] != b"WEBP"):
            raise HTTPException(400, "파일 내용과 확장자가 일치하지 않거나 파일이 비어 있습니다")
        attachments.append((name, mime, content))
    return attachments


def _require_case(case_id: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "사건이 없습니다")


def _require_section(section: str):
    if section not in BANG_SECTIONS:
        raise HTTPException(404, "없는 칸입니다")


def _community_chart(case_id: str):
    chart_no = get_case_input(case_id).get("selected_chart_no") or ""
    return next((chart for chart in chart_options() if chart["chart_no"] == chart_no), None)


def _community_scope(case_id: str, board: str | None):
    chart = _community_chart(case_id)
    if not chart:
        raise HTTPException(409, "사고유형을 먼저 선택해 주세요")
    chart_no = chart["chart_no"]
    if board is not None and board != chart_no:
        raise HTTPException(409, "사고유형이 바뀌었습니다. 공유자 소통공간을 다시 열어 주세요")
    return chart_no


def _scoped_section(chart_no: str, section: str):
    return f"type:{chart_no}:{section}"


def _section_label(section: str):
    return section.rsplit(":", 1)[-1] if section.startswith("type:") else section


def _text(body: BangText, label: str):
    text = body.text.strip()
    if not text:
        raise HTTPException(400, f"{label} 내용이 비어 있습니다")
    if len(text) > BANG_MAX_TEXT:
        raise HTTPException(400, f"{label} 내용은 {BANG_MAX_TEXT}자까지 쓸 수 있습니다")
    return text


def _legacy_title(text: str):
    first_line = text.strip().split("\n", 1)[0].strip()
    return first_line if len(first_line) <= BANG_MAX_TITLE else first_line[:BANG_MAX_TITLE - 1] + "…"


def _title(value: str):
    title = " ".join(value.strip().splitlines())
    if not 1 <= len(title) <= BANG_MAX_TITLE:
        raise HTTPException(400, f"제목은 1~{BANG_MAX_TITLE}자로 입력해 주세요")
    return title


def _post_view(post: dict, viewer_id: str | None, reporter_id: str | None, owner_id: str | None = None):
    author_id = post.pop("author_id")
    is_author = viewer_id is not None and viewer_id == author_id
    post["title"] = post["title"] or _legacy_title(post["text"])
    post["label"] = "새 글"
    post["can_edit"] = is_author
    post["can_delete"] = is_author
    post["can_report"] = reporter_id is None or reporter_id != author_id
    post["visible_to_all"] = bool(post.get("visible_to_all"))
    post["can_publish"] = bool(owner_id and viewer_id == owner_id and author_id and author_id.startswith("share:"))
    if "section" in post:
        post["section"] = _section_label(post["section"])
    return post


def _posts(case_id: str, section: str | None, viewer_id: str | None = None, reporter_id: str | None = None,
           *, chart_no: str, share_filter: str | None = None, rows=None, owner_id=None):
    if rows is None:
        first = _scoped_section(chart_no, section or BANG_SECTIONS[0])
        second = _scoped_section(chart_no, BANG_SECTIONS[1]) if section is None else None
        rows = list_bang_posts(case_id, first, include_section=second)
    if owner_id is None:
        owner_id = get_created_case(case_id)["owner_id"]
    posts = []
    for post in rows:
        if viewer_id != owner_id and post["author_id"] not in (owner_id, viewer_id) and not post.get("visible_to_all"):
            continue
        if viewer_id == owner_id and share_filter and post["author_id"] not in (owner_id, "share:" + share_filter):
            continue
        if section is not None:
            post.pop("section")
        posts.append(_post_view(post, viewer_id, reporter_id or viewer_id, owner_id))
    return {"section": section, "posts": posts}


def _comment_view(comment: dict, viewer_id: str | None):
    author_id = comment.pop("author_id")
    if author_id and author_id.startswith(GUEST_AUTHOR_PREFIX):
        comment["author_name"] = "게스트"
    if comment.get("example_parent_id") is None:
        comment.pop("example_parent_id", None)
    is_author = viewer_id is not None and viewer_id == author_id
    return {**comment, "can_edit": is_author, "can_delete": is_author}


def _comments(case_id: str, post_id: int, viewer_id: str | None = None, *, reporter_id: str | None = None,
              allowed_authors: set[str] | None = None):
    comments = list_bang_comments(case_id, post_id)
    if comments is None:
        raise HTTPException(404, "게시글이 없습니다")
    if allowed_authors is not None:
        comments = [comment for comment in comments if comment["author_id"] in allowed_authors]
    if reporter_id:
        for comment in comments:
            if comment["author_id"] == reporter_id:
                comment["can_report"] = False
    return {"comments": [_comment_view(comment, viewer_id) for comment in comments]}


def _example_post_id(case_id: str, example_key: str, *, create: bool = False):
    if example_key not in EXAMPLE_SECTIONS:
        raise HTTPException(404, "예시 글이 없습니다")
    section = f"example:{example_key}"
    posts = list_bang_posts(case_id, section)
    if not posts and create:
        # A private section with a one-post limit gives this example one persistent comment thread per case.
        add_bang_post(case_id, section, "예시 글", "", None, 1)
        posts = list_bang_posts(case_id, section)
    return posts[0]["id"] if posts else None


def _example_comments(case_id: str, example_key: str, viewer_id: str | None = None, *, reporter_id: str | None = None):
    post_id = _example_post_id(case_id, example_key)
    return {"post_id": post_id, **(_comments(case_id, post_id, viewer_id, reporter_id=reporter_id) if post_id else {"comments": []})}


def _shared_case_id(token: str):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없습니다")
    return record["id"]


def _share_author(token: str):
    return "share:" + sha256(token.encode()).hexdigest()


def _share_context(token: str):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없거나 취소되었습니다")
    return record["id"], _share_author(token)


def _share_visible(case_id: str, author_id: str, post: dict):
    owner_id = get_created_case(case_id)["owner_id"]
    if post["author_id"] not in (owner_id, author_id) and not post.get("visible_to_all"):
        raise HTTPException(404, "게시글이 없습니다")
    return post


def _target_post(case_id: str, target: str):
    if target in EXAMPLE_SECTIONS:
        post_id = _example_post_id(case_id, target, create=True)
    elif target.isascii() and target.isdecimal() and len(target) <= 19 and 1 <= int(target) <= 2**63 - 1:
        post_id = int(target)
    else:
        raise HTTPException(404, "게시글이 없습니다")
    post = get_bang_post(case_id, post_id) if post_id else None
    if not post or (target not in EXAMPLE_SECTIONS and _section_label(post["section"]) not in BANG_SECTIONS):
        raise HTTPException(404, "게시글이 없습니다")
    return post


def _share_target(case_id: str, target: str, *, source_token: str | None = None):
    post = _target_post(case_id, target)
    if post["author_id"] and post["author_id"].startswith("share:") and not post.get("visible_to_all"):
        raise HTTPException(403, "이 공유자 글은 모든 공유자에게 공개된 뒤 링크를 만들 수 있습니다")
    token = create_bang_post_share(case_id, post["id"], source_token=source_token)
    if not token:
        raise HTTPException(404, "게시글이 없습니다")
    return {"token": token}


def _reported_by(request: Request):
    user = current_user(request)
    if not user or not user.get("nickname"):
        raise HTTPException(401, "신고하려면 로그인해 주세요")
    return user["id"]


def _report_reason(body: BangReport):
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(400, "신고 사유를 입력해 주세요")
    return reason


def _report_post(case_id: str, post: dict, reporter_id: str, body: BangReport):
    if post["author_id"] == reporter_id:
        raise HTTPException(403, "내가 작성한 글은 신고할 수 없습니다")
    if not add_bang_post_report(case_id, post["id"], reporter_id, _report_reason(body)):
        raise HTTPException(409, "이미 신고한 게시글입니다")
    return Response(status_code=201)


def _report_comment(case_id: str, post: dict, comment_key: str, reporter_id: str, body: BangReport):
    reason = _report_reason(body)
    if comment_key.startswith("example-"):
        example_key = post["section"].removeprefix("example:")
        if comment_key not in {f"example-{number}" for number in EXAMPLE_COMMENT_IDS.get(example_key, ())}:
            raise HTTPException(404, "댓글을 찾을 수 없습니다")
    else:
        comment = next((row for row in list_bang_comments(case_id, post["id"]) or ()
                        if str(row["id"]) == comment_key), None)
        if not comment:
            raise HTTPException(404, "댓글을 찾을 수 없습니다")
        if comment["author_id"] == reporter_id:
            raise HTTPException(403, "내가 작성한 댓글은 신고할 수 없습니다")
    if not add_bang_comment_report(case_id, post["id"], comment_key, reporter_id, reason):
        raise HTTPException(409, "이미 신고한 댓글입니다")
    return Response(status_code=201)


def _resolve_post_share(token: str):
    record = resolve_bang_post_share(token)
    post = get_bang_post(record["case_id"], record["id"]) if record else None
    if not post:
        raise HTTPException(404, "공유 게시글을 찾을 수 없습니다")
    return record["case_id"], post


def _public_comment_author(request: Request, response: Response | None = None):
    user = current_user(request)
    if user and user.get("nickname"):
        return user["id"], False
    guest_token = request.cookies.get(GUEST_COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", guest_token):
        if response is None:
            return None, True
        guest_token = token_urlsafe(32)
        response.set_cookie(GUEST_COOKIE, guest_token, max_age=30 * 86400, httponly=True,
                            secure=request.url.scheme == "https", samesite="lax", path="/api/community-posts")
    return GUEST_AUTHOR_PREFIX + sha256(guest_token.encode()).hexdigest(), True


def _comment_text(body: BangExampleComment, example_key: str | None):
    if body.parent_id and body.example_parent_id:
        raise HTTPException(422, "답글을 달 댓글은 하나만 선택해 주세요")
    if body.example_parent_id and body.example_parent_id not in EXAMPLE_COMMENT_IDS.get(example_key, ()):
        raise HTTPException(404, "답글을 달 수 있는 댓글이 없습니다")
    is_reply = body.parent_id or body.example_parent_id
    return _text(body, "답글" if is_reply else "댓글"), is_reply


def _board_metadata(case_id: str, *, share_label: str | None = None, board=None):
    chart_no = board["chart_no"] if board is not None else None
    chart = (next((item for item in chart_options() if item["chart_no"] == chart_no), None)
             if board is not None else _community_chart(case_id))
    return {"sections": BANG_SECTIONS, "max_title": BANG_MAX_TITLE, "max_text": BANG_MAX_TEXT,
            "community_chart": chart,
            "share_label": share_label,
            "share_links": [{"id": row["id"], "label": row["label"], "revoked_at": row["revoked_at"]}
                            for row in (board["share_links"] if board is not None else list_share_links(case_id))] if share_label is None else [],
            "attachments": {"extensions": list(ATTACHMENT_TYPES), "max_files": MAX_ATTACHMENTS,
                            "max_file_bytes": MAX_ATTACHMENT_BYTES, "max_total_bytes": MAX_TOTAL_ATTACHMENT_BYTES},
            "notice": "이 사건의 게시글과 댓글만 표시합니다. 파일을 첨부하기 전에 개인정보를 가려 주세요."}


@router.get("/api/cases/{case_id}/bang")
def case_bang_sections(case_id: str, request: Request, initial: bool = False):
    board = initial_bang_board(case_id) if initial else None
    if not board:
        _require_case(case_id)
    metadata = _board_metadata(case_id, board=board)
    if initial and metadata["community_chart"]:
        metadata["initial_posts"] = _posts(case_id, None, current_user(request)["id"],
                                           chart_no=metadata["community_chart"]["chart_no"],
                                           rows=board["posts"], owner_id=board["owner_id"])["posts"]
    return metadata


@router.get("/api/cases/{case_id}/bang/{section}")
def case_bang_list(case_id: str, section: str, request: Request, board: str | None = None,
                   share: str | None = None):
    _require_section(section)
    _require_case(case_id)
    if share and share not in {row["id"] for row in list_share_links(case_id)}:
        raise HTTPException(400, "없는 공유자입니다")
    return _posts(case_id, section, current_user(request)["id"],
                  chart_no=_community_scope(case_id, board), share_filter=share)


@router.put("/api/cases/{case_id}/bang/{post_id}/visibility")
def case_bang_visibility(case_id: str, post_id: BangId, body: BangVisibility):
    if not set_bang_post_visibility(case_id, post_id, body.visible_to_all):
        raise HTTPException(404, "공개 설정할 공유자 글이 없습니다")
    return {"visible_to_all": body.visible_to_all}


@router.post("/api/cases/{case_id}/bang/posts/{target}/share", status_code=201)
def case_bang_post_share(case_id: str, target: str):
    _require_case(case_id)
    return _share_target(case_id, target)


@router.post("/api/cases/{case_id}/bang/posts/{target}/reports", status_code=201)
def case_bang_post_report(case_id: str, target: str, body: BangReport, request: Request):
    _require_case(case_id)
    return _report_post(case_id, _target_post(case_id, target), _reported_by(request), body)


@router.post("/api/cases/{case_id}/bang/posts/{target}/comments/{comment_key}/reports", status_code=201)
def case_bang_comment_report(case_id: str, target: str, comment_key: str, body: BangReport, request: Request):
    _require_case(case_id)
    return _report_comment(case_id, _target_post(case_id, target), comment_key, _reported_by(request), body)


def _create_post(case_id: str, section: str, body: BangPost, author_id: str, *, attachments=(), board: str | None = None):
    text = _text(body, "게시글")
    title = _legacy_title(text) if body.title is None else _title(body.title)
    chart_no = _community_scope(case_id, board)
    if not add_bang_post(case_id, _scoped_section(chart_no, section), title, text, author_id, BANG_MAX_POSTS, attachments=attachments):
        raise HTTPException(400, "이 칸이 가득 찼습니다")
    return _posts(case_id, section, author_id, chart_no=chart_no)


@router.post("/api/cases/{case_id}/bang/{section}")
def case_bang_post(case_id: str, section: str, body: BangPost, request: Request, board: str | None = None):
    _require_section(section)
    _require_case(case_id)
    return _create_post(case_id, section, body, current_user(request)["id"], board=board)


@router.post("/api/cases/{case_id}/bang/{section}/with-attachments", status_code=201)
async def case_bang_post_with_attachments(case_id: str, section: str, request: Request, board: str | None = None):
    _require_section(section)
    await run_in_threadpool(_require_case, case_id)
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_ATTACHMENT_REQUEST:
            raise HTTPException(413, "파일은 개당 10MB, 합계 20MB까지 첨부할 수 있습니다")
        payload.extend(chunk)
    try:
        body = BangPostWithAttachments.model_validate_json(payload)
    except ValidationError as error:
        raise HTTPException(400, "첨부 파일 개수, 이름 또는 크기를 확인해 주세요") from error
    author_id = (await run_in_threadpool(current_user, request))["id"]
    attachments = await run_in_threadpool(_decode_attachments, body.attachments)
    return await run_in_threadpool(_create_post, case_id, section, body, author_id, attachments=attachments, board=board)


def _attachment_response(case_id: str, post_id: int, attachment_id: int, download: bool):
    record = get_bang_attachment(case_id, post_id, attachment_id)
    if not record:
        raise HTTPException(404, "첨부 파일이 없습니다")
    disposition = "inline" if record["mime"].startswith("image/") and not download else "attachment"
    return Response(record["content"], media_type=record["mime"], headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(record['name'], safe='')}",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/api/cases/{case_id}/bang/{post_id}/attachments")
def case_bang_attachments(case_id: str, post_id: BangId):
    return {"attachments": list_bang_attachments(case_id, post_id)}


@router.get("/api/cases/{case_id}/bang/{post_id}/attachments/{attachment_id}")
def case_bang_attachment(case_id: str, post_id: BangId, attachment_id: BangId, download: bool = False):
    return _attachment_response(case_id, post_id, attachment_id, download)


@router.patch("/api/cases/{case_id}/bang/{post_id}")
def case_bang_edit(case_id: str, post_id: BangId, body: BangEdit, request: Request):
    title = _title(body.title)
    text = _text(body, "게시글")
    edited_at = update_bang_post(case_id, post_id, current_user(request)["id"], title, text)
    if edited_at is None:
        raise HTTPException(404, "수정할 수 있는 게시글이 없습니다")
    return {"title": title, "text": text, "edited_at": edited_at}


async def _edit_post_with_attachments(case_id: str, post_id: int, author_id: str, request: Request):
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_ATTACHMENT_REQUEST:
            raise HTTPException(413, "파일은 개당 10MB, 합계 20MB까지 첨부할 수 있습니다")
        payload.extend(chunk)
    try:
        body = BangEditWithAttachments.model_validate_json(payload)
    except ValidationError as error:
        raise HTTPException(400, "첨부 파일 목록과 내용을 확인해 주세요") from error
    title, text = _title(body.title), _text(body, "게시글")
    attachments = await run_in_threadpool(_decode_attachments, body.attachments)
    try:
        edited_at = await run_in_threadpool(update_bang_post_with_attachments, case_id, post_id, author_id,
                                            title, text, body.keep_attachment_ids, attachments)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    if edited_at is None:
        raise HTTPException(404, "수정할 수 있는 게시글이 없습니다")
    return {"title": title, "text": text, "edited_at": edited_at}


@router.patch("/api/cases/{case_id}/bang/{post_id}/with-attachments")
async def case_bang_edit_with_attachments(case_id: str, post_id: BangId, request: Request):
    return await _edit_post_with_attachments(case_id, post_id, (await run_in_threadpool(current_user, request))["id"], request)


@router.delete("/api/cases/{case_id}/bang/{post_id}", status_code=204)
def case_bang_delete(case_id: str, post_id: BangId, request: Request):
    if not delete_bang_post(case_id, post_id, current_user(request)["id"]):
        raise HTTPException(404, "삭제할 수 있는 게시글이 없습니다")
    return Response(status_code=204)


@router.get("/api/cases/{case_id}/bang/{post_id}/comments")
def case_bang_comments(case_id: str, post_id: BangId, request: Request):
    return _comments(case_id, post_id, current_user(request)["id"])


@router.get("/api/cases/{case_id}/bang/examples/{example_key}/comments")
def case_bang_example_comments(case_id: str, example_key: str, request: Request):
    _require_case(case_id)
    return _example_comments(case_id, example_key, current_user(request)["id"])


@router.post("/api/cases/{case_id}/bang/examples/{example_key}/comments", status_code=201)
def case_bang_example_comment(case_id: str, example_key: str, body: BangExampleComment, request: Request):
    _require_case(case_id)
    author_id = current_user(request)["id"]
    text, is_reply = _comment_text(body, example_key)
    post_id = _example_post_id(case_id, example_key, create=body.parent_id is None)
    comment = add_bang_comment(case_id, post_id, text, author_id, parent_id=body.parent_id,
                               example_parent_id=body.example_parent_id) if post_id else None
    if comment is None:
        raise HTTPException(404, "답글을 달 수 있는 댓글이 없습니다" if is_reply else "예시 글이 없습니다")
    return {**_comment_view(comment, author_id), "post_id": post_id}


@router.post("/api/cases/{case_id}/bang/{post_id}/comments", status_code=201)
def case_bang_comment(case_id: str, post_id: BangId, body: BangComment, request: Request):
    author_id = current_user(request)["id"]
    comment = add_bang_comment(case_id, post_id, _text(body, "답글" if body.parent_id else "댓글"),
                               author_id, parent_id=body.parent_id)
    if comment is None:
        raise HTTPException(404, "답글을 달 수 있는 댓글이 없습니다" if body.parent_id else "게시글이 없습니다")
    return _comment_view(comment, author_id)


@router.patch("/api/cases/{case_id}/bang/{post_id}/comments/{comment_id}")
def case_bang_edit_comment(case_id: str, post_id: BangId, comment_id: BangId, body: BangText, request: Request):
    return _edit_comment(case_id, post_id, comment_id, current_user(request)["id"], body)


def _edit_comment(case_id: str, post_id: int, comment_id: int, author_id: str | None, body: BangText):
    text = _text(body, "댓글")
    edited_at = update_bang_comment(case_id, post_id, comment_id, author_id, text) if author_id else None
    if edited_at is None:
        raise HTTPException(404, "수정할 수 있는 댓글이 없습니다")
    return {"text": text, "edited_at": edited_at}


@router.delete("/api/cases/{case_id}/bang/{post_id}/comments/{comment_id}", status_code=204)
def case_bang_delete_comment(case_id: str, post_id: BangId, comment_id: BangId, request: Request):
    return _delete_comment(case_id, post_id, comment_id, current_user(request)["id"])


def _delete_comment(case_id: str, post_id: int, comment_id: int, author_id: str | None):
    if not author_id or not delete_bang_comment(case_id, post_id, comment_id, author_id):
        raise HTTPException(404, "삭제할 수 있는 댓글이 없습니다")
    return Response(status_code=204)


@router.get("/api/shared/{token}/bang")
def shared_bang_sections(token: str, request: Request, initial: bool = False):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없습니다")
    board = initial_bang_board(record["id"]) if initial else None
    metadata = _board_metadata(record["id"], share_label=record["share_label"], board=board)
    if initial and metadata["community_chart"]:
        metadata["initial_posts"] = _posts(record["id"], None, _share_author(token),
                                           reporter_id=(current_user(request) or {}).get("id"),
                                           chart_no=metadata["community_chart"]["chart_no"],
                                           rows=board["posts"], owner_id=board["owner_id"])["posts"]
    return metadata


@router.get("/api/shared/{token}/bang/{section}")
def shared_bang_list(token: str, section: str, request: Request, board: str | None = None):
    _require_section(section)
    case_id, author_id = _share_context(token)
    return _posts(case_id, section, author_id, reporter_id=(current_user(request) or {}).get("id"),
                  chart_no=_community_scope(case_id, board))


@router.post("/api/shared/{token}/bang/{section}")
def shared_bang_post(token: str, section: str, body: BangPost, board: str | None = None):
    _require_section(section)
    case_id, author_id = _share_context(token)
    return _create_post(case_id, section, body, author_id, board=board)


@router.post("/api/shared/{token}/bang/{section}/with-attachments", status_code=201)
async def shared_bang_post_with_attachments(token: str, section: str, request: Request, board: str | None = None):
    _require_section(section)
    case_id, author_id = await run_in_threadpool(_share_context, token)
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_ATTACHMENT_REQUEST:
            raise HTTPException(413, "파일은 개당 10MB, 합계 20MB까지 첨부할 수 있습니다")
        payload.extend(chunk)
    try:
        body = BangPostWithAttachments.model_validate_json(payload)
    except ValidationError as error:
        raise HTTPException(400, "첨부 파일 개수, 이름 또는 크기를 확인해 주세요") from error
    attachments = await run_in_threadpool(_decode_attachments, body.attachments)
    return await run_in_threadpool(_create_post, case_id, section, body, author_id, attachments=attachments, board=board)


@router.patch("/api/shared/{token}/bang/{post_id}")
def shared_bang_edit(token: str, post_id: BangId, body: BangEdit):
    case_id, author_id = _share_context(token)
    title, text = _title(body.title), _text(body, "게시글")
    edited_at = update_bang_post(case_id, post_id, author_id, title, text)
    if edited_at is None:
        raise HTTPException(404, "수정할 수 있는 게시글이 없습니다")
    return {"title": title, "text": text, "edited_at": edited_at}


@router.patch("/api/shared/{token}/bang/{post_id}/with-attachments")
async def shared_bang_edit_with_attachments(token: str, post_id: BangId, request: Request):
    case_id, author_id = await run_in_threadpool(_share_context, token)
    return await _edit_post_with_attachments(case_id, post_id, author_id, request)


@router.delete("/api/shared/{token}/bang/{post_id}", status_code=204)
def shared_bang_delete(token: str, post_id: BangId):
    case_id, author_id = _share_context(token)
    if not delete_bang_post(case_id, post_id, author_id):
        raise HTTPException(404, "삭제할 수 있는 게시글이 없습니다")
    return Response(status_code=204)


@router.post("/api/shared/{token}/bang/posts/{target}/share", status_code=201)
def shared_bang_post_share(token: str, target: str):
    case_id, author_id = _share_context(token)
    _share_visible(case_id, author_id, _target_post(case_id, target))
    return _share_target(case_id, target, source_token=token)


@router.post("/api/shared/{token}/bang/posts/{target}/reports", status_code=201)
def shared_bang_post_report(token: str, target: str, body: BangReport, request: Request):
    reporter_id = _reported_by(request)
    case_id, author_id = _share_context(token)
    return _report_post(case_id, _share_visible(case_id, author_id, _target_post(case_id, target)), reporter_id, body)


@router.post("/api/shared/{token}/bang/posts/{target}/comments/{comment_key}/reports", status_code=201)
def shared_bang_comment_report(token: str, target: str, comment_key: str, body: BangReport, request: Request):
    reporter_id = _reported_by(request)
    case_id, author_id = _share_context(token)
    return _report_comment(case_id, _share_visible(case_id, author_id, _target_post(case_id, target)), comment_key, reporter_id, body)


@router.get("/api/community-posts/{token}")
def public_bang_post(token: str, request: Request, response: Response):
    _, post = _resolve_post_share(token)
    author_id, guest = _public_comment_author(request, response)
    response.headers["Cache-Control"] = "private, no-store"
    if post["section"].startswith("example:"):
        key = post["section"].removeprefix("example:")
        if key not in EXAMPLE_SECTIONS:
            raise HTTPException(404, "공유 게시글을 찾을 수 없습니다")
        view = {"exampleKey": key, "comment_count": post["comment_count"], "can_report": True}
    else:
        view = _post_view(post, None, None if guest else author_id)
    return {"post": view, "max_text": BANG_MAX_TEXT, "guest_commenter": guest}


@router.get("/api/community-posts/{token}/comments")
def public_bang_post_comments(token: str, request: Request, response: Response):
    case_id, post = _resolve_post_share(token)
    author_id, _ = _public_comment_author(request)
    response.headers["Cache-Control"] = "private, no-store"
    return _comments(case_id, post["id"], viewer_id=author_id, reporter_id=author_id)


@router.post("/api/community-posts/{token}/comments", status_code=201)
def public_bang_post_comment(token: str, body: BangExampleComment, request: Request, response: Response):
    case_id, post = _resolve_post_share(token)
    example_key = post["section"].removeprefix("example:") if post["section"].startswith("example:") else None
    text, is_reply = _comment_text(body, example_key)
    author_id, _ = _public_comment_author(request, response)
    comment = add_bang_comment(case_id, post["id"], text, author_id, parent_id=body.parent_id,
                               example_parent_id=body.example_parent_id)
    if not comment:
        raise HTTPException(404, "답글을 달 수 있는 댓글이 없습니다" if is_reply else "게시글이 없습니다")
    response.headers["Cache-Control"] = "private, no-store"
    return _comment_view(comment, author_id)


@router.patch("/api/community-posts/{token}/comments/{comment_id}")
def public_bang_edit_comment(token: str, comment_id: BangId, body: BangText, request: Request):
    case_id, post = _resolve_post_share(token)
    author_id, _ = _public_comment_author(request)
    return _edit_comment(case_id, post["id"], comment_id, author_id, body)


@router.delete("/api/community-posts/{token}/comments/{comment_id}", status_code=204)
def public_bang_delete_comment(token: str, comment_id: BangId, request: Request):
    case_id, post = _resolve_post_share(token)
    author_id, _ = _public_comment_author(request)
    return _delete_comment(case_id, post["id"], comment_id, author_id)


@router.get("/api/community-posts/{token}/attachments")
def public_bang_post_attachments(token: str):
    case_id, post = _resolve_post_share(token)
    return {"attachments": list_bang_attachments(case_id, post["id"])}


@router.get("/api/community-posts/{token}/attachments/{attachment_id}")
def public_bang_post_attachment(token: str, attachment_id: BangId, download: bool = False):
    case_id, post = _resolve_post_share(token)
    return _attachment_response(case_id, post["id"], attachment_id, download)


@router.post("/api/community-posts/{token}/reports", status_code=201)
def public_bang_post_report(token: str, body: BangReport, request: Request):
    reporter_id = _reported_by(request)
    case_id, post = _resolve_post_share(token)
    return _report_post(case_id, post, reporter_id, body)


@router.post("/api/community-posts/{token}/comments/{comment_key}/reports", status_code=201)
def public_bang_comment_report(token: str, comment_key: str, body: BangReport, request: Request):
    reporter_id = _reported_by(request)
    case_id, post = _resolve_post_share(token)
    return _report_comment(case_id, post, comment_key, reporter_id, body)


@router.get("/api/shared/{token}/bang/{post_id}/attachments")
def shared_bang_attachments(token: str, post_id: BangId):
    case_id, author_id = _share_context(token)
    post = get_bang_post(case_id, post_id)
    if not post:
        raise HTTPException(404, "게시글이 없습니다")
    _share_visible(case_id, author_id, post)
    return {"attachments": list_bang_attachments(case_id, post_id)}


@router.get("/api/shared/{token}/bang/{post_id}/attachments/{attachment_id}")
def shared_bang_attachment(token: str, post_id: BangId, attachment_id: BangId, download: bool = False):
    case_id, author_id = _share_context(token)
    post = get_bang_post(case_id, post_id)
    if not post:
        raise HTTPException(404, "게시글이 없습니다")
    _share_visible(case_id, author_id, post)
    return _attachment_response(case_id, post_id, attachment_id, download)


@router.get("/api/shared/{token}/bang/{post_id}/comments")
def shared_bang_comments(token: str, post_id: BangId, request: Request):
    case_id, author_id = _share_context(token)
    post = get_bang_post(case_id, post_id)
    if not post:
        raise HTTPException(404, "게시글이 없습니다")
    _share_visible(case_id, author_id, post)
    allowed = None if post.get("visible_to_all") else {get_created_case(case_id)["owner_id"], author_id}
    return _comments(case_id, post_id, author_id, reporter_id=(current_user(request) or {}).get("id"),
                     allowed_authors=allowed)


@router.post("/api/shared/{token}/bang/{post_id}/comments", status_code=201)
def shared_bang_comment(token: str, post_id: BangId, body: BangComment):
    case_id, author_id = _share_context(token)
    post = get_bang_post(case_id, post_id)
    if not post:
        raise HTTPException(404, "게시글이 없습니다")
    _share_visible(case_id, author_id, post)
    if body.parent_id and not post.get("visible_to_all"):
        owner_id = get_created_case(case_id)["owner_id"]
        visible_ids = {row["id"] for row in list_bang_comments(case_id, post_id) or []
                       if row["author_id"] in (owner_id, author_id)}
        if body.parent_id not in visible_ids:
            raise HTTPException(404, "답글을 달 수 있는 댓글이 없습니다")
    comment = add_bang_comment(case_id, post_id, _text(body, "답글" if body.parent_id else "댓글"),
                               author_id, parent_id=body.parent_id)
    if comment is None:
        raise HTTPException(404, "답글을 달 수 있는 댓글이 없습니다" if body.parent_id else "게시글이 없습니다")
    return _comment_view(comment, author_id)


@router.patch("/api/shared/{token}/bang/{post_id}/comments/{comment_id}")
def shared_bang_edit_comment(token: str, post_id: BangId, comment_id: BangId, body: BangText):
    case_id, author_id = _share_context(token)
    post = get_bang_post(case_id, post_id)
    if not post:
        raise HTTPException(404, "게시글이 없습니다")
    _share_visible(case_id, author_id, post)
    return _edit_comment(case_id, post_id, comment_id, author_id, body)


@router.delete("/api/shared/{token}/bang/{post_id}/comments/{comment_id}", status_code=204)
def shared_bang_delete_comment(token: str, post_id: BangId, comment_id: BangId):
    case_id, author_id = _share_context(token)
    post = get_bang_post(case_id, post_id)
    if not post:
        raise HTTPException(404, "게시글이 없습니다")
    _share_visible(case_id, author_id, post)
    return _delete_comment(case_id, post_id, comment_id, author_id)


@router.get("/api/shared/{token}/bang/examples/{example_key}/comments")
def shared_bang_example_comments(token: str, example_key: str, request: Request):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없습니다")
    return _example_comments(record["id"], example_key, reporter_id=(current_user(request) or {}).get("id"))
