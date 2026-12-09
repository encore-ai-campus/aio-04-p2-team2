from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from urllib.parse import quote
from ...db.store import (read_case_file, create_share_link, get_case_file, get_created_case,
                     revoke_share_link, shared_case)
from ...services.created_case import case_view

router = APIRouter()


@router.post("/api/cases/{case_id}/share-links", status_code=201)
def shared_link_create(case_id: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    return {"token": create_share_link(case_id)}


@router.delete("/api/cases/{case_id}/share-links/{token}", status_code=204)
def shared_link_revoke(case_id: str, token: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    revoke_share_link(case_id, token)


@router.get("/api/shared/{token}")
def shared_workspace(token: str):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없거나 취소되었습니다")
    return case_view(record)


@router.get("/api/shared/{token}/files/{file_id}")
def shared_file_download(token: str, file_id: str):
    record = shared_case(token)
    file = get_case_file(record["id"], file_id) if record else None
    if not file:
        raise HTTPException(404, "파일이 없습니다")
    return Response(read_case_file(record["id"], file_id), media_type=file["mime"],
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(file["name"]),
                             "X-Content-Type-Options": "nosniff"})


