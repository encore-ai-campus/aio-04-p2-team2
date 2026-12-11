"""사건별 사고해결방 게시글과 댓글."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel

from ...db.store import add_bang_comment, add_bang_post, get_created_case, list_bang_comments, list_bang_posts, shared_case

router = APIRouter()

BANG_SECTIONS = ["와글와글", "자료공유", "Q&A", "기타"]
BANG_MAX_TITLE, BANG_MAX_TEXT, BANG_MAX_POSTS = 100, 500, 200
PostId = Annotated[int, Path(ge=1, le=2**63 - 1)]


class BangText(BaseModel):
    text: str


class BangPost(BangText):
    title: str | None = None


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


def _posts(case_id: str, section: str):
    posts = list_bang_posts(case_id, section)
    return {"section": section, "posts": [
        {**post, "title": post["title"] or _legacy_title(post["text"]), "label": "새 글"} for post in posts
    ]}


def _comments(case_id: str, post_id: int):
    comments = list_bang_comments(case_id, post_id)
    if comments is None:
        raise HTTPException(404, "게시글이 없습니다")
    return {"comments": comments}


@router.get("/api/cases/{case_id}/bang")
def case_bang_sections(case_id: str):
    _require_case(case_id)
    return {"sections": BANG_SECTIONS, "max_title": BANG_MAX_TITLE, "max_text": BANG_MAX_TEXT,
            "notice": "이 사건의 게시글과 댓글만 표시합니다. 실제 사건 자료와 개인정보는 게시하지 마세요."}


@router.get("/api/cases/{case_id}/bang/{section}")
def case_bang_list(case_id: str, section: str):
    _require_section(section)
    _require_case(case_id)
    return _posts(case_id, section)


@router.post("/api/cases/{case_id}/bang/{section}")
def case_bang_post(case_id: str, section: str, body: BangPost):
    _require_section(section)
    _require_case(case_id)
    text = _text(body, "게시글")
    title = _legacy_title(text) if body.title is None else " ".join(body.title.strip().splitlines())
    if not 1 <= len(title) <= BANG_MAX_TITLE:
        raise HTTPException(400, f"제목은 1~{BANG_MAX_TITLE}자로 입력해 주세요")
    if not add_bang_post(case_id, section, title, text, BANG_MAX_POSTS):
        raise HTTPException(400, "이 칸이 가득 찼습니다")
    return _posts(case_id, section)


@router.get("/api/cases/{case_id}/bang/{post_id}/comments")
def case_bang_comments(case_id: str, post_id: PostId):
    return _comments(case_id, post_id)


@router.post("/api/cases/{case_id}/bang/{post_id}/comments", status_code=201)
def case_bang_comment(case_id: str, post_id: PostId, body: BangText):
    comment = add_bang_comment(case_id, post_id, _text(body, "댓글"))
    if comment is None:
        raise HTTPException(404, "게시글이 없습니다")
    return comment


@router.get("/api/shared/{token}/bang/{section}")
def shared_bang_list(token: str, section: str):
    record = shared_case(token)
    if not record or section not in BANG_SECTIONS:
        raise HTTPException(404, "공유 링크 또는 게시판이 없습니다")
    return _posts(record["id"], section)


@router.get("/api/shared/{token}/bang/{post_id}/comments")
def shared_bang_comments(token: str, post_id: PostId):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없습니다")
    return _comments(record["id"], post_id)
