from pathlib import Path
import hashlib
import unicodedata
from urllib.parse import quote, unquote
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from ...db.store import (read_case_file, add_case_file, replace_case_file, update_case_file_title,
                     delete_case_file, get_case_file, get_case_input, get_created_case,
                     list_case_files, save_case_estimate, case_snapshot)
from ...services import llm
from ...services.created_case import case_view
from ...services.estimate_analysis import extract_draft, validate_review
from ...data.types_data import EVIDENCE

router = APIRouter()
# 화면(ExtraMaterial.jsx)이 이 문구를 보고 "중복 등록하시겠습니까?"를 묻는다.
DUPLICATE = "이미 같은 내용의 견적서가 등록된 상태입니다"


def _amounts(estimate):
    """비교 값: 항목 금액들과 합계. 항목 이름은 AI가 다르게 읽을 수 있어 뺀다."""
    items = estimate.get("items") or []
    return (sorted(item["amount"] for item in items), estimate.get("document_total")) if items else None


def _is_duplicate(snapshot, sha256, estimate, own_id=None):
    others = {f["id"]: f for f in snapshot["files"] if f["evidence_code"] == "E16" and f["id"] != own_id}
    if any(f["sha256"] == sha256 for f in others.values()):
        return True
    mine = _amounts(estimate)
    return bool(mine) and any(row["file_id"] in others and _amounts(row) == mine for row in snapshot["estimates"])


@router.get("/api/cases/{case_id}/files")
def created_files(case_id: str):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    return {"files": list_case_files(case_id)}


async def _file_payload(case_id: str, request: Request, require_code=True):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    raw_name = unquote(request.headers.get("x-file-name", ""))
    name = unicodedata.normalize("NFC", raw_name).replace("\\", "/").split("/")[-1].strip()
    code = request.headers.get("x-evidence-code", "")
    title = unicodedata.normalize("NFC", unquote(request.headers.get("x-document-title", ""))).strip()
    if not name or len(name) > 150 or (require_code and code not in EVIDENCE):
        raise HTTPException(400, "파일명과 자료 종류를 확인해 주세요")
    if len(title) > 100 or (code == "E99" and not title):
        raise HTTPException(400, "추가 자료 제목을 1~100자로 입력해 주세요")
    ext = Path(name).suffix.lower()
    video = ext in {".mp4", ".mov"}
    if ext not in {".txt", ".pdf", ".png", ".jpg", ".jpeg", ".mp4", ".mov"}:
        raise HTTPException(400, "TXT, PDF, PNG, JPG, MP4, MOV 파일만 올릴 수 있습니다")
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > (100 if video else 10) * 1024 * 1024:
            raise HTTPException(413, "영상은 100MB, 그 외 파일은 10MB까지 올릴 수 있습니다")
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise HTTPException(400, "빈 파일은 올릴 수 없습니다")
    signatures = {".pdf": content.startswith(b"%PDF-"), ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
                  ".jpg": content.startswith(b"\xff\xd8\xff"), ".jpeg": content.startswith(b"\xff\xd8\xff"),
                  ".mp4": content[4:8] == b"ftyp", ".mov": content[4:8] == b"ftyp"}
    if ext in signatures and not signatures[ext]:
        raise HTTPException(400, "파일 내용과 확장자가 일치하지 않습니다")
    if ext == ".txt":
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise HTTPException(400, "TXT는 UTF-8 인코딩으로 저장해 주세요") from error
    mime = {".txt": "text/plain", ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".mp4": "video/mp4", ".mov": "video/quicktime"}[ext]
    return name, code, title or name, mime, content, hashlib.sha256(content).hexdigest()


@router.post("/api/cases/{case_id}/files", status_code=201)
async def created_file_upload(case_id: str, request: Request):
    record = get_created_case(case_id)
    view = case_view(record) if record else None
    if not view or not view["input"].get("statement") or not view["input"].get("selected_chart_no"):
        raise HTTPException(409, "사고유형을 선택한 뒤 자료를 업로드해 주세요")
    name, code, title, mime, content, sha256 = await _file_payload(case_id, request)
    recommended_codes = {row["evidence_code"] for row in view["chart_analysis"]["recommendations"]}
    if code != "E99" and code not in recommended_codes:
        raise HTTPException(400, "추천 목록 이외의 자료는 추가 자료로 올려 주세요")
    draft = extract_draft(name, content) if code == "E16" else None
    # 올릴 때 글자가 읽히는 파일(TXT·글자 PDF)만 여기서 확인한다. 사진·스캔 PDF는 AI 스캔 뒤에 확인한다.
    if (draft and (draft["items"] or mime == "text/plain") and request.headers.get("x-allow-duplicate") != "1"
            and _is_duplicate(case_snapshot(case_id), sha256, draft)):
        raise HTTPException(409, DUPLICATE)
    uploaded = add_case_file(case_id, name, code, mime, content, sha256, title)
    if draft:
        save_case_estimate(case_id, uploaded["id"], draft, False)
    return uploaded


@router.put("/api/cases/{case_id}/files/{file_id}")
async def created_file_replace(case_id: str, file_id: str, request: Request):
    old = get_case_file(case_id, file_id)
    if not old:
        raise HTTPException(404, "파일이 없습니다")
    if not get_case_input(case_id).get("selected_chart_no"):
        raise HTTPException(409, "사고유형을 선택한 뒤 파일을 교체해 주세요")
    name, _, _, mime, content, sha256 = await _file_payload(case_id, request, require_code=False)
    replaced = replace_case_file(case_id, file_id, name, mime, content, sha256)
    if old["title"] in ("", old["name"]):  # 제목을 직접 바꾸지 않았다면 새 파일명을 따라간다
        replaced = update_case_file_title(case_id, file_id, name)
    if replaced["evidence_code"] == "E16":
        save_case_estimate(case_id, file_id, extract_draft(name, content), False)
    return replaced


@router.put("/api/cases/{case_id}/estimates/{file_id}")
def created_estimate_review(case_id: str, file_id: str, body: dict):
    file = get_case_file(case_id, file_id)
    if not file or file["evidence_code"] != "E16":
        raise HTTPException(404, "수리 견적서 파일이 없습니다")
    try:
        reviewed = validate_review(body)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    save_case_estimate(case_id, file_id, {**reviewed, "extraction_note": "원본 대조 후 사용자 확인"}, True)
    return case_view(get_created_case(case_id))["calc"]


@router.post("/api/cases/{case_id}/estimates/{file_id}/ai-read")
def created_estimate_ai_read(case_id: str, file_id: str):
    """결과만 돌려주고 저장하지 않는다. 사용자가 확인 저장해야 계산에 반영된다."""
    file = get_case_file(case_id, file_id)
    if not file or file["evidence_code"] != "E16":
        raise HTTPException(404, "수리 견적서 파일이 없습니다")
    if file["mime"] not in {"application/pdf", "image/png", "image/jpeg"}:
        raise HTTPException(400, "AI 읽기는 사진과 PDF만 지원합니다")
    try:
        result = llm.read_estimate(read_case_file(case_id, file_id), file["mime"])
        snapshot = case_snapshot(case_id)
        own = next((row for row in snapshot["estimates"] if row["file_id"] == file_id), None)
        # 올릴 때 이미 읽혀 확인한 파일은 다시 묻지 않는다.
        asked = own and own["items"] and not own["confirmed_at"]
        return {**result, "duplicate": not asked and _is_duplicate(snapshot, file["sha256"], result, file_id)}
    except llm.LlmNotConfigured as error:
        raise HTTPException(503, "AI 키가 설정되지 않아 읽을 수 없습니다. 직접 입력해 주세요.") from error
    except llm.LlmError as error:
        raise HTTPException(502, f"{error}. 잠시 후 다시 시도하거나 직접 입력해 주세요.") from error


class FileTitleReq(BaseModel):
    title: str


@router.patch("/api/cases/{case_id}/files/{file_id}")
def created_file_title(case_id: str, file_id: str, body: FileTitleReq):
    title = body.title.strip()
    if not 1 <= len(title) <= 100:
        raise HTTPException(400, "자료 제목은 1~100자로 입력해 주세요")
    try:
        return update_case_file_title(case_id, file_id, title)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.delete("/api/cases/{case_id}/files/{file_id}", status_code=204)
def created_file_delete(case_id: str, file_id: str):
    if not get_case_file(case_id, file_id):
        raise HTTPException(404, "파일이 없습니다")
    delete_case_file(case_id, file_id)


@router.get("/api/cases/{case_id}/files/{file_id}")
def created_file_download(case_id: str, file_id: str):
    record = get_case_file(case_id, file_id)
    if not record:
        raise HTTPException(404, "파일이 없습니다")
    return Response(read_case_file(case_id, file_id), media_type=record["mime"],
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(record["name"]),
                             "X-Content-Type-Options": "nosniff"})

