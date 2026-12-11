from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from urllib.parse import quote
from ...db.store import (read_case_file, create_share_link, get_case_file, get_created_case,
                     list_share_links, revoke_share_link, revoke_share_link_by_id, set_share_link_enabled, shared_case)
from ...services.created_case import case_view
from pydantic import BaseModel

router = APIRouter()


class ShareLinkRequest(BaseModel):
    label: str


class ShareLinkStatusRequest(BaseModel):
    enabled: bool


def _label(value: str):
    label = value.strip()
    if not 1 <= len(label) <= 60:
        raise HTTPException(400, "공유 링크 명칭은 1~60자로 입력해 주세요")
    return label


@router.get("/api/cases/{case_id}/share-links")
def shared_links_list(case_id: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "사건이 없습니다")
    return {"links": list_share_links(case_id)}


@router.post("/api/cases/{case_id}/share-links", status_code=201)
def shared_link_create(case_id: str, body: ShareLinkRequest | None = None):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    label = _label(body.label) if body else "공유자"
    if body and any(row["label"] == label and not row["revoked_at"] for row in list_share_links(case_id)):
        raise HTTPException(409, "이미 사용 중인 공유 링크 명칭입니다")
    return {"token": create_share_link(case_id, label)}


@router.patch("/api/cases/{case_id}/share-links/{link_id}/revoke")
def shared_link_cancel(case_id: str, link_id: str):
    if not revoke_share_link_by_id(case_id, link_id):
        raise HTTPException(404, "활성 공유 링크가 없습니다")
    return {"revoked": True}


@router.put("/api/cases/{case_id}/share-links/{link_id}/status")
def shared_link_set_status(case_id: str, link_id: str, body: ShareLinkStatusRequest):
    if not set_share_link_enabled(case_id, link_id, body.enabled):
        raise HTTPException(404, "공유 링크가 없습니다")
    return {"enabled": body.enabled}


@router.delete("/api/cases/{case_id}/share-links/{token}", status_code=204)
def shared_link_revoke(case_id: str, token: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    revoke_share_link(case_id, token)


@router.get("/api/shared/{token}")
def shared_workspace(token: str):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크를 열 수 없습니다")
    return {**case_view({key: value for key, value in record.items() if key != "share_label"}),
            "share_label": record["share_label"]}


@router.get("/api/shared/{token}/files/{file_id}")
def shared_file_download(token: str, file_id: str):
    record = shared_case(token)
    file = get_case_file(record["id"], file_id) if record else None
    if not file:
        raise HTTPException(404, "파일이 없습니다")
    return Response(read_case_file(record["id"], file_id), media_type=file["mime"],
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(file["name"]),
                             "X-Content-Type-Options": "nosniff"})


