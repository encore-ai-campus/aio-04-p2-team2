from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from ...services import llm
from ...db.store import get_case_input, get_created_case, save_case_input, save_node_review
from ...services.created_case import case_view
from ...services.chart_analysis import analyze, validate_chart_no, validate_facts

router = APIRouter()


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
    text = f"사고 장소: {view['input'].get('place', '')}\n사고 경위: {statement}"
    method, note = "AI", "AI가 입력 문장과 구조화된 도표 후보를 대조했습니다. 적용 여부는 확인이 필요합니다."
    try:
        result = llm.propose_charts(text, viable)
        suggestions = result["suggestions"]
    except (llm.LlmNotConfigured, llm.LlmError):
        method, note = "규칙 기반", "AI를 사용할 수 없어 입력 문장 단서와 도표 조건으로 후보를 제시했습니다."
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
    if not get_case_input(case_id).get("statement"):
        raise HTTPException(409, "사고 경위를 먼저 저장해 주세요")
    try:
        chart_no = validate_chart_no(body.chart_no)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    old_view = case_view(record)
    old_codes = {row["evidence_code"] for row in old_view["chart_analysis"]["recommendations"]}
    data = old_view["input"]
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




@router.get("/api/ai/ping")
def ai_ping():
    """OpenAI 키 시험. 사건 자료를 보내지 않고, 키 값도 돌려주지 않는다."""
    try:
        return llm.check_key()
    except llm.LlmNotConfigured as error:
        raise HTTPException(503, str(error)) from error
