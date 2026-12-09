from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from ...db.repo import get_case
from ...db.store import create_case, get_created_case, get_case_input, save_case_input
from ...services.created_case import case_view, validate_input
from ...services.chart_analysis import analyze
from ..session import current_user, remember_owner

router = APIRouter()


class CaseCreate(BaseModel):
    title: str
    accident_date: str


@router.post("/api/cases", status_code=201)
def cases_create(body: CaseCreate, request: Request):
    owner_id = current_user(request)["id"]
    try:
        record = create_case(body.title, body.accident_date, owner_id)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    remember_owner(record["id"], owner_id)
    return {**record, "kind": "created"}


@router.get("/api/cases/{case_id}")
def case_detail(case_id: str):
    record = get_created_case(case_id)
    if record:
        return {**record, "kind": "created"}
    c = get_case(case_id)
    if c:
        return {"id": c["id"], "title": c["title"], "accident_date": c["accident_date"], "kind": "demo"}
    raise HTTPException(404, "사건이 없습니다")


@router.get("/api/cases/{case_id}/workspace")
def created_workspace(case_id: str):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    return case_view(record)


@router.get("/api/cases/{case_id}/chart-analysis")
def case_chart_analysis(case_id: str):
    record = get_created_case(case_id)
    if record:
        return case_view(record)["chart_analysis"]
    demo = get_case(case_id)
    if demo:
        return analyze(demo.get("doc_texts", {}).get("01", ""))
    raise HTTPException(404, "사건이 없습니다")


@router.put("/api/cases/{case_id}/input")
def created_input(case_id: str, body: dict):
    if not get_created_case(case_id):
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    try:
        old = get_case_input(case_id)
        clean = validate_input(body)
        clean["selected_chart_no"] = old.get("selected_chart_no", "")
        if old.get("statement", "") != clean["statement"] or old.get("place", "") != clean["place"]:
            clean["fact_overrides"] = {}
        return save_case_input(case_id, clean)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


