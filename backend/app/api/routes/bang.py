"""사건별 사고해결방 게시글과 댓글."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request, Response
from pydantic import BaseModel, Field

from ...db.store import (
    add_bang_comment, add_bang_post, delete_bang_comment, delete_bang_post, get_created_case, list_bang_comments,
    list_bang_posts, shared_case, update_bang_comment, update_bang_post,
)
from ..session import current_user

router = APIRouter()

FREE_SECTION = "와글와글"
LEGACY_SECTION = "기타"
BANG_SECTIONS = [FREE_SECTION, "자료공유", "Q&A"]
BANG_MAX_TITLE, BANG_MAX_TEXT, BANG_MAX_POSTS = 100, 500, 200
BangId = Annotated[int, Path(ge=1, le=2**63 - 1)]


class BangText(BaseModel):
    text: str


class BangComment(BangText):
    parent_id: int | None = Field(default=None, ge=1, le=2**63 - 1)


class BangPost(BangText):
    title: str | None = None


class BangEdit(BangText):
    title: str


def _require_case(case_id: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "사건이 없습니다")


def _require_section(section: str):
    if section not in BANG_SECTIONS:
        raise HTTPException(404, "없는 칸입니다")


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


def _posts(case_id: str, section: str, viewer_id: str | None = None):
    posts = list_bang_posts(case_id, section, include_section=LEGACY_SECTION if section == FREE_SECTION else None)
    for post in posts:
        author_id = post.pop("author_id")
        post["title"] = post["title"] or _legacy_title(post["text"])
        post["label"] = "새 글"
        is_author = viewer_id is not None and viewer_id == author_id
        post["can_edit"] = is_author
        post["can_delete"] = is_author
    return {"section": section, "posts": posts}


def _comment_view(comment: dict, viewer_id: str | None):
    author_id = comment.pop("author_id")
    is_author = viewer_id is not None and viewer_id == author_id
    return {**comment, "can_edit": is_author, "can_delete": is_author}


def _comments(case_id: str, post_id: int, viewer_id: str | None = None):
    comments = list_bang_comments(case_id, post_id)
    if comments is None:
        raise HTTPException(404, "게시글이 없습니다")
    return {"comments": [_comment_view(comment, viewer_id) for comment in comments]}


@router.get("/api/cases/{case_id}/bang")
def case_bang_sections(case_id: str):
    _require_case(case_id)
    return {"sections": BANG_SECTIONS, "max_title": BANG_MAX_TITLE, "max_text": BANG_MAX_TEXT,
            "notice": "이 사건의 게시글과 댓글만 표시합니다. 실제 사건 자료와 개인정보는 게시하지 마세요."}


@router.get("/api/cases/{case_id}/bang/{section}")
def case_bang_list(case_id: str, section: str, request: Request):
    _require_section(section)
    _require_case(case_id)
    return _posts(case_id, section, current_user(request)["id"])


@router.post("/api/cases/{case_id}/bang/{section}")
def case_bang_post(case_id: str, section: str, body: BangPost, request: Request):
    _require_section(section)
    _require_case(case_id)
    text = _text(body, "게시글")
    title = _legacy_title(text) if body.title is None else _title(body.title)
    author_id = current_user(request)["id"]
    if not add_bang_post(case_id, section, title, text, author_id, BANG_MAX_POSTS):
        raise HTTPException(400, "이 칸이 가득 찼습니다")
    return _posts(case_id, section, author_id)


@router.patch("/api/cases/{case_id}/bang/{post_id}")
def case_bang_edit(case_id: str, post_id: BangId, body: BangEdit, request: Request):
    title = _title(body.title)
    text = _text(body, "게시글")
    edited_at = update_bang_post(case_id, post_id, current_user(request)["id"], title, text)
    if edited_at is None:
        raise HTTPException(404, "수정할 수 있는 게시글이 없습니다")
    return {"title": title, "text": text, "edited_at": edited_at}


@router.delete("/api/cases/{case_id}/bang/{post_id}", status_code=204)
def case_bang_delete(case_id: str, post_id: BangId, request: Request):
    if not delete_bang_post(case_id, post_id, current_user(request)["id"]):
        raise HTTPException(404, "삭제할 수 있는 게시글이 없습니다")
    return Response(status_code=204)


@router.get("/api/cases/{case_id}/bang/{post_id}/comments")
def case_bang_comments(case_id: str, post_id: BangId, request: Request):
    return _comments(case_id, post_id, current_user(request)["id"])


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
    text = _text(body, "댓글")
    edited_at = update_bang_comment(case_id, post_id, comment_id, current_user(request)["id"], text)
    if edited_at is None:
        raise HTTPException(404, "수정할 수 있는 댓글이 없습니다")
    return {"text": text, "edited_at": edited_at}


@router.delete("/api/cases/{case_id}/bang/{post_id}/comments/{comment_id}", status_code=204)
def case_bang_delete_comment(case_id: str, post_id: BangId, comment_id: BangId, request: Request):
    if not delete_bang_comment(case_id, post_id, comment_id, current_user(request)["id"]):
        raise HTTPException(404, "삭제할 수 있는 댓글이 없습니다")
    return Response(status_code=204)


@router.get("/api/shared/{token}/bang/{section}")
def shared_bang_list(token: str, section: str):
    record = shared_case(token)
    if not record or section not in BANG_SECTIONS:
        raise HTTPException(404, "공유 링크 또는 게시판이 없습니다")
    return _posts(record["id"], section)


@router.get("/api/shared/{token}/bang/{post_id}/comments")
def shared_bang_comments(token: str, post_id: BangId):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없습니다")
    return _comments(record["id"], post_id)
