"""사건별 마방(게시판). 글은 서버 메모리에만 두고(서버를 끄면 사라진다) 글쓴이는 저장하지 않는다(익명)."""
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...db.store import get_created_case, shared_case

router = APIRouter()

BANG_SECTIONS = ["와글와글", "자료공유", "Q&A", "기타"]
BANG_MAX_TEXT, BANG_MAX_POSTS = 500, 200
_CASE_BANG_POSTS = {}


class BangPost(BaseModel):
    text: str


def _require_case(case_id: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "사건이 없습니다")


def _case_bang(case_id: str, section: str):
    if section not in BANG_SECTIONS:
        raise HTTPException(404, "없는 칸입니다")
    _require_case(case_id)
    return _CASE_BANG_POSTS.setdefault(case_id, {s: [] for s in BANG_SECTIONS})[section]


@router.get("/api/cases/{case_id}/bang")
def case_bang_sections(case_id: str):
    _require_case(case_id)
    return {"sections": BANG_SECTIONS, "max_text": BANG_MAX_TEXT,
            "notice": "이 사건의 글만 표시합니다. 시연판이라 서버를 끄면 글이 사라집니다. 실제 사건 자료와 개인정보는 쓰지 마십시오."}


@router.get("/api/cases/{case_id}/bang/{section}")
def case_bang_list(case_id: str, section: str):
    return {"section": section, "posts": list(reversed(_case_bang(case_id, section)))}


@router.post("/api/cases/{case_id}/bang/{section}")
def case_bang_post(case_id: str, section: str, body: BangPost):
    posts = _case_bang(case_id, section)
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "글이 비어 있습니다")
    if len(text) > BANG_MAX_TEXT:
        raise HTTPException(400, f"글은 {BANG_MAX_TEXT}자까지 쓸 수 있습니다")
    if len(posts) >= BANG_MAX_POSTS:
        raise HTTPException(400, "이 칸이 가득 찼습니다")
    posts.append({"text": text, "label": "새 글", "at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    return {"section": section, "posts": list(reversed(posts))}


@router.get("/api/shared/{token}/bang/{section}")
def shared_bang_list(token: str, section: str):
    record = shared_case(token)
    if not record or section not in BANG_SECTIONS:
        raise HTTPException(404, "공유 링크 또는 게시판이 없습니다")
    posts = _CASE_BANG_POSTS.get(record["id"], {}).get(section, [])
    return {"section": section, "posts": list(reversed(posts))}
