from io import BytesIO
from pathlib import PurePath
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from pypdf import PdfReader
from ...services import llm
from ...db.store import get_case_input, get_created_case, save_case_input, save_node_review, remove_node_review
from ...services.created_case import case_view
from ...services.chart_analysis import accident_text_candidates, analyze, validate_chart_no, validate_facts
from ...services.document_analysis import EXTRACTABLE_FIELDS, document_draft, validated_fields

router = APIRouter()


def _statement_draft(content: bytes, extension: str) -> dict:
    if extension == ".pdf":
        try:
            reader = PdfReader(BytesIO(content))
            if len(reader.pages) > 20:
                raise HTTPException(422, "20쪽 이하 PDF를 올리거나 필요한 본문을 붙여넣어 주세요")
            statement = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(422, "PDF를 읽지 못했습니다. 잠금 상태를 확인하거나 본문을 붙여넣어 주세요") from error
    else:
        try:
            statement = content.decode("utf-8-sig").strip()
        except UnicodeDecodeError as error:
            raise HTTPException(422, "TXT를 UTF-8로 저장하거나 본문을 붙여넣어 주세요") from error
    if not statement or len(statement) > 5000:
        raise HTTPException(422, "읽을 수 있는 5,000자 이하의 경위서 본문을 입력해 주세요. 스캔 PDF는 본문을 붙여넣어 주세요")

    draft = {"statement": statement}
    try:
        fields = llm.extract_case_fields(statement)
    except (llm.LlmNotConfigured, llm.LlmError):
        return {"input": draft, "note": "AI 자동 입력을 사용할 수 없습니다. 본문을 확인하고 나머지 항목을 직접 입력해 주세요."}

    draft.update(validated_fields(fields, EXTRACTABLE_FIELDS, statement))
    quotes = {name: fields[name]["quote"] for name in draft if name == "accident_time"}
    return {"input": draft, "quotes": quotes, "note": ""}


async def _read_draft_body(case_id: str, request: Request) -> bytes:
    if not await run_in_threadpool(get_created_case, case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > 10 * 1024 * 1024:
            raise HTTPException(413, "파일 하나당 10MB까지 읽을 수 있습니다")
        content.extend(chunk)
    return bytes(content)


@router.post("/api/cases/{case_id}/ai/statement-draft")
async def statement_draft(case_id: str, request: Request):
    filename = unquote(request.headers.get("x-file-name", ""))
    extension = PurePath(filename).suffix.lower() if filename else ".txt"
    if extension not in {".txt", ".pdf"}:
        raise HTTPException(400, "텍스트 PDF 또는 UTF-8 TXT를 선택해 주세요")
    content = await _read_draft_body(case_id, request)
    return await run_in_threadpool(_statement_draft, content, extension)


@router.post("/api/cases/{case_id}/ai/document-draft")
async def uploaded_document_draft(case_id: str, request: Request):
    content = await _read_draft_body(case_id, request)
    try:
        return await run_in_threadpool(document_draft, content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except llm.LlmNotConfigured as error:
        raise HTTPException(503, "AI 자동 입력을 사용하려면 OpenAI API 키를 설정해 주세요") from error
    except llm.LlmError as error:
        raise HTTPException(502, "AI가 문서를 읽지 못했습니다. 다시 시도하거나 내용을 직접 입력해 주세요") from error


@router.put("/api/cases/{case_id}/chart-facts")
def created_chart_facts(case_id: str, body: dict):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    try:
        data = get_case_input(case_id)
        data["fact_overrides"] = validate_facts(body)
        save_case_input(case_id, data)
        return case_view(get_created_case(case_id))["chart_analysis"]
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/api/cases/{case_id}/ai/chart-type")
def created_chart_type_suggestion(case_id: str):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    view = case_view(record)
    statement = view["input"].get("statement", "")
    if not statement:
        raise HTTPException(409, "사고 경위를 먼저 저장해 주세요")
    analysis = view["chart_analysis"]
    viable = [row for row in analysis["candidates"] if row["status"] != "비적용 가능"]
    from_text = accident_text_candidates(analysis) if not viable else []
    candidates = viable or from_text
    text = f"사고 장소: {view['input'].get('place', '')}\n사고 경위: {statement}"
    method, note = "조건 대조", "앱에 등록된 도표 중 저장된 사고 정보와 비교할 후보가 없습니다."
    suggestions = []
    if candidates:
        try:
            suggestions = llm.propose_charts(text, candidates)["suggestions"]
            method = "AI"
            note = ("저장한 사고 경위와 장소만으로 후보를 검토했습니다. 적용 조건은 추가 확인이 필요합니다."
                    if from_text else "저장한 사고 정보와 도표 적용 조건을 대조했습니다.")
        except (llm.LlmNotConfigured, llm.LlmError):
            method = "규칙 기반"
            note = ("AI를 사용할 수 없어 사고 경위만으로 후보를 검토하지 못했습니다."
                    if from_text else "AI를 사용할 수 없어 입력 문장 단서와 도표 조건으로 후보를 제시했습니다.")
            suggestions = [{"chart_no": row["chart_no"], "name": row["name"], "status": row["status"],
                            "reason": "입력된 진행·충돌 형태가 이 도표의 검색 조건에 해당합니다.", "quote": ""}
                           for row in viable]
    return {"method": method, "note": note, "suggestions": suggestions,
            "questions": analysis["questions"], "selection_options": analysis["selection_options"],
            "status": analysis["status"]}


class SelectedChartReq(BaseModel):
    chart_no: str
    confirm_excluded: bool = False


@router.put("/api/cases/{case_id}/selected-chart")
def created_selected_chart(case_id: str, body: SelectedChartReq):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    data = get_case_input(case_id)
    if not data.get("statement"):
        raise HTTPException(409, "사고 경위를 먼저 저장해 주세요")
    try:
        chart_no = validate_chart_no(body.chart_no)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    old_view = case_view(record)
    old_codes = {row["evidence_code"] for row in old_view["chart_analysis"]["recommendations"]}
    new_analysis = analyze(data.get("statement", ""), data.get("place", ""), data.get("fact_overrides"),
                           old_view["files"], chart_no)
    new_codes = {row["evidence_code"] for row in new_analysis["recommendations"]}
    excluded = [{"id": file["id"], "name": file["name"], "evidence_code": file["evidence_code"]}
                for file in old_view["files"] if file["evidence_code"] in old_codes - new_codes]
    if excluded and not body.confirm_excluded:
        raise HTTPException(409, {"message": "새 유형의 추천 목록에서 제외되는 업로드 자료가 있습니다.",
                                  "excluded_files": excluded})
    data["selected_chart_no"] = chart_no
    save_case_input(case_id, data)
    return {"analysis": new_analysis, "excluded_files": excluded}


@router.put("/api/cases/{case_id}/causemap/nodes/{node_id}/confirm")
def created_node_confirm(case_id: str, node_id: str):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "사건이 없습니다")
    node = next((row for row in case_view(record)["causemap"]["nodes"] if row["id"] == node_id), None)
    if not node:
        raise HTTPException(404, "현재 사고 경위에 해당하는 노드가 없습니다")
    save_node_review(case_id, node_id, node["fingerprint"])
    return next(row for row in case_view(record)["causemap"]["nodes"] if row["id"] == node_id)


@router.delete("/api/cases/{case_id}/causemap/nodes/{node_id}/confirm")
def created_node_unconfirm(case_id: str, node_id: str):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "사건이 없습니다")
    node = next((row for row in case_view(record)["causemap"]["nodes"] if row["id"] == node_id), None)
    if not node:
        raise HTTPException(404, "현재 사고 경위에 해당하는 노드가 없습니다")
    remove_node_review(case_id, node_id)
    return next(row for row in case_view(record)["causemap"]["nodes"] if row["id"] == node_id)




@router.get("/api/ai/ping")
def ai_ping():
    """OpenAI 키 시험. 사건 자료를 보내지 않고, 키 값도 돌려주지 않는다."""
    try:
        return llm.check_key()
    except llm.LlmNotConfigured as error:
        raise HTTPException(503, str(error)) from error
