from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from ...db.case_record import validate_accident_date
from ...db.store import create_case, get_created_case, get_case_input, list_created_cases, save_case_input
from ...services.created_case import NUMBER_LABELS, case_view, numbered_case, validate_input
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
    return numbered_case(record)


@router.get("/api/cases")
def cases_list(request: Request):
    user = current_user(request)
    cases = list_created_cases(user["id"])
    if user.get("provider") != "dev":
        cases = [item for item in cases if item.get("owner_id") == user["id"]]
    return {"cases": [numbered_case(case) for case in cases]}


@router.get("/api/cases/{case_id}")
def case_detail(case_id: str):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "사건이 없습니다")
    return numbered_case(record)


@router.get("/api/cases/{case_id}/workspace")
def created_workspace(case_id: str):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    return case_view(record)


@router.put("/api/cases/{case_id}/input")
def created_input(case_id: str, body: dict):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "저장된 신규 사건이 없습니다")
    try:
        title = None
        accident_date = None
        if "title" in body:
            value = body.pop("title")
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100:
                raise ValueError("사건명은 1~100자로 입력해 주세요")
            if value.strip() != record["title"]:
                title = value.strip()
        if "accident_date" in body:
            value = validate_accident_date(body.pop("accident_date"))
            if value != record["accident_date"]:
                accident_date = value
        old = get_case_input(case_id)
        clean = validate_input(body)
        for key in NUMBER_LABELS:
            if key in old:
                clean.setdefault(key, old[key])
        clean["selected_chart_no"] = old.get("selected_chart_no", "")
        if old.get("statement", "") != clean["statement"] or old.get("place", "") != clean["place"]:
            clean["fact_overrides"] = {}
        return save_case_input(case_id, clean, title=title, accident_date=accident_date)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


