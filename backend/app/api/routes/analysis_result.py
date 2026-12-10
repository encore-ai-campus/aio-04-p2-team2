"""[분석 결과] 탭 API (분석 담당 파일). 이 파일이 에이전트 실행 순서를 정하는 오케스트레이터 자리다.

계정 검사는 main.py의 case_access_guard가 /api/cases/{id}/... 주소마다 한다.
AI 초안과 확인 기록은 서버 메모리(analysis_memory.py)에 둔다. 서버를 다시 켜면 사라진다.
"""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...agents import causemap_agent, timeband_agent
from ...db.store import case_snapshot, get_created_case, read_case_file
from ...services import analysis_memory as memory
from ...services import estimate_check, ratio_table
from ...services.analysis_view import build_analysis

router = APIRouter()
TIMEBAND = "timeband"
CAUSEMAP = "causemap"


def _case(case_id):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "사건이 없습니다")
    return record, case_snapshot(case_id)


def _timeband_view(case_id, record, snapshot):
    draft = memory.get_draft(case_id, TIMEBAND)
    if not draft:
        return None
    ok = memory.confirmed_ids(case_id, TIMEBAND)
    current = timeband_agent.sources_fingerprint(record["accident_date"], snapshot["input"].get("statement", ""), snapshot["files"])
    events = [{**event, "state": "사용자 확인" if event["id"] in ok else "미확정"} for event in draft["events"]]
    return {"method": draft["method"], "note": draft["note"], "dropped": draft["dropped"], "events": events,
            "stale": draft["fingerprint"] != current,
            "confirmed": sum(event["state"] == "사용자 확인" for event in events), "total": len(events)}


@router.get("/api/cases/{case_id}/analysis")
def analysis_result(case_id: str):
    record, snapshot = _case(case_id)
    return {"timeband_ai": _timeband_view(case_id, record, snapshot),
            "causemap_ai": _causemap_view(case_id, record, snapshot),
            "calc_check": _calc_check(case_id, record, snapshot),
            "ratio": _ratio(case_id, snapshot)}


def _make_timeband(case_id, record, snapshot):
    """A1을 돌려 초안을 저장한다. 자료가 없으면 ValueError."""
    statement = snapshot["input"].get("statement", "")
    sources = timeband_agent.collect_sources(statement, snapshot["files"], lambda file_id: read_case_file(case_id, file_id))
    result = timeband_agent.run(record["accident_date"], sources)
    result["fingerprint"] = timeband_agent.sources_fingerprint(record["accident_date"], statement, snapshot["files"])
    memory.save_draft(case_id, TIMEBAND, result)


@router.post("/api/cases/{case_id}/analysis/timeband/draft")
def timeband_draft(case_id: str):
    record, snapshot = _case(case_id)
    try:
        _make_timeband(case_id, record, snapshot)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _timeband_view(case_id, record, snapshot)


@router.put("/api/cases/{case_id}/analysis/timeband/{event_id}/confirm")
def timeband_confirm(case_id: str, event_id: str):
    record, snapshot = _case(case_id)
    draft = memory.get_draft(case_id, TIMEBAND)
    if not draft or not any(event["id"] == event_id for event in draft["events"]):
        raise HTTPException(404, "AI 초안에 이 항목이 없습니다. 초안을 다시 만들어 주세요.")
    memory.confirm(case_id, TIMEBAND, event_id)
    return _timeband_view(case_id, record, snapshot)


# ---------- [근인맵] A3 근인 후보 에이전트 ----------

def _causemap_view(case_id, record, snapshot):
    draft = memory.get_draft(case_id, CAUSEMAP)
    if not draft:
        return None
    ok = memory.confirmed_ids(case_id, CAUSEMAP)
    current = timeband_agent.sources_fingerprint(record["accident_date"], snapshot["input"].get("statement", ""), snapshot["files"])
    nodes = [{**node, "state": "사용자 확인" if node["id"] in ok else "미확정"} for node in draft["nodes"]]
    return {"method": draft["method"], "note": draft["note"], "dropped": draft["dropped"], "nodes": nodes,
            "stale": draft["fingerprint"] != current,
            "confirmed": sum(node["state"] == "사용자 확인" for node in nodes), "total": len(nodes)}


def _make_causemap(case_id, record, snapshot):
    """A3을 돌려 초안을 저장한다. 사고 경위가 없으면 ValueError."""
    data = snapshot["input"]
    result = causemap_agent.run(data.get("statement", ""), record["accident_date"], data.get("statement_time", ""), snapshot["files"])
    result["fingerprint"] = timeband_agent.sources_fingerprint(record["accident_date"], data.get("statement", ""), snapshot["files"])
    memory.save_draft(case_id, CAUSEMAP, result)


@router.post("/api/cases/{case_id}/analysis/causemap/draft")
def causemap_draft(case_id: str):
    record, snapshot = _case(case_id)
    try:
        _make_causemap(case_id, record, snapshot)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _causemap_view(case_id, record, snapshot)


@router.put("/api/cases/{case_id}/analysis/causemap/{node_id}/confirm")
def causemap_confirm(case_id: str, node_id: str):
    record, snapshot = _case(case_id)
    draft = memory.get_draft(case_id, CAUSEMAP)
    if not draft or not any(node["id"] == node_id for node in draft["nodes"]):
        raise HTTPException(404, "AI 초안에 이 노드가 없습니다. 초안을 다시 만들어 주세요.")
    memory.confirm(case_id, CAUSEMAP, node_id)
    return _causemap_view(case_id, record, snapshot)


# ---------- [계산표·추정 손해액] 원문 대조 (AI 없음) ----------

def _calc_check(case_id, record, snapshot):
    calc_result = build_analysis(record, snapshot)["calc"]
    text = ""
    if calc_result and calc_result["source_file_id"]:
        file = next((f for f in snapshot["files"] if f["id"] == calc_result["source_file_id"]), None)
        if file:
            text = timeband_agent.text_of(file["name"], read_case_file(case_id, file["id"]))
    return {"check": estimate_check.check_items(calc_result, text), "damage": estimate_check.damage_table(calc_result)}


# ---------- [과실비율 추정] 기준표 기본 비율 (AI 없음) ----------

RATIO_SIDE = "ratio_side"


class SideReq(BaseModel):
    side: Literal["A", "B"]


def _ratio(case_id, snapshot):
    side = memory.get_draft(case_id, RATIO_SIDE) or ""
    return {"notice": ratio_table.NOTICE, **ratio_table.base_ratio(snapshot["input"].get("selected_chart_no", ""), side)}


@router.put("/api/cases/{case_id}/analysis/ratio/side")
def ratio_side(case_id: str, body: SideReq):
    """갑이 기준표의 A·B 중 어느 자리인지 사람이 고른다. 서버 메모리에 둔다."""
    _, snapshot = _case(case_id)
    memory.save_draft(case_id, RATIO_SIDE, body.side)
    return _ratio(case_id, snapshot)


# ---------- [AI 초안 만들기] 한 번에 실행 (오케스트레이터) ----------

STEPS = [("타임밴드", TIMEBAND, _make_timeband, _timeband_view), ("근인맵", CAUSEMAP, _make_causemap, _causemap_view)]


@router.post("/api/cases/{case_id}/analysis/draft-all")
def draft_all(case_id: str):
    """버튼 순서대로 A1(타임밴드) → A3(근인맵)을 차례로 돌린다. 한쪽이 실패해도 다른 쪽은 계속한다.
    결과는 순서가 아니라 이름(key)으로 짝짓는다. [과실비율 추정]과 [계산표]는 AI가 없어 여기서 돌리지 않는다."""
    record, snapshot = _case(case_id)
    steps = []
    for name, key, make, view in STEPS:
        try:
            make(case_id, record, snapshot)
        except ValueError as error:
            steps.append({"name": name, "key": key, "status": "건너뜀", "message": str(error)})
            continue
        except Exception:  # AI 호출 오류 등. 키나 내부 내용은 화면에 내지 않는다.
            steps.append({"name": name, "key": key, "status": "실패", "message": "초안을 만들지 못했습니다. 잠시 뒤 다시 눌러 주세요."})
            continue
        result = view(case_id, record, snapshot)
        steps.append({"name": name, "key": key, "status": "완료", "method": result["method"], "total": result["total"],
                      "message": f"{'AI 초안' if result['method'] == 'AI' else '규칙 기반'} {result['total']}건 · 모두 미확정"})
    return {"steps": steps}
