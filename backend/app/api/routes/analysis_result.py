"""[분석 결과] 탭 API (분석 담당 파일). 이 파일이 에이전트 실행 순서를 정하는 오케스트레이터 자리다.

계정 검사는 main.py의 case_access_guard가 /api/cases/{id}/... 주소마다 한다.
AI 결과와 확인 기록은 DB(case_analysis 표, analysis_memory.py)에 둔다. 서버를 다시 켜도 남는다.
"""

import os
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...agents import causemap_agent, ratio_agent, scene_agent, timeband_agent
from . import chart_candidate
from ...db import store
from ...db.store import case_snapshot, get_created_case, read_case_file, shared_case
from ...services import analysis_memory as memory
from ...services import draft_compare, estimate_check, fake_ai, ratio_table, scene_layout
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
    current = timeband_agent.sources_fingerprint(record["accident_date"], snapshot["input"].get("statement", ""), snapshot["files"])
    events = [draft_compare.mark(case_id, TIMEBAND, event) for event in draft["events"]]
    return {"method": draft["method"], "note": draft["note"], "dropped": draft["dropped"], "events": events,
            "drop_reasons": draft.get("drop_reasons", {}), "compare": draft_compare.compare_saved(case_id, TIMEBAND),
            "stale": draft["fingerprint"] != current,
            "confirmed": sum(event["state"] == "사용자 확인" for event in events), "total": len(events)}


@router.get("/api/cases/{case_id}/analysis")
def analysis_result(case_id: str):
    record, snapshot = _case(case_id)
    return {"timeband_ai": _timeband_view(case_id, record, snapshot),
            "causemap_ai": _causemap_view(case_id, record, snapshot),
            "calc_check": _calc_check(case_id, record, snapshot),
            "ratio": _ratio(case_id, record, snapshot),
            "scene": _scene_view(case_id, record, snapshot),
            "last_run": memory.get_last_run(case_id),  # 마지막 진행 보고. 탭을 옮겨 화면을 다시 열어도 보여 준다
            "showing_previous": memory.showing_previous(case_id),
            "judged": _judged(case_id)}  # [다시 만들기] 전에 "판정이 풀릴 수 있다"고 물을지 정한다


@router.get("/api/shared/{token}/analysis/map")
def shared_map_analysis(token: str):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없거나 취소되었습니다")
    snapshot = case_snapshot(record["id"])
    return {"causemap_ai": _causemap_view(record["id"], record, snapshot),
            "scene": _scene_view(record["id"], record, snapshot)}


def _make_timeband(case_id, record, snapshot):
    """A1을 돌려 결과를 저장한다. 자료가 없으면 ValueError."""
    statement = snapshot["input"].get("statement", "")
    sources = timeband_agent.collect_sources(statement, snapshot["files"], lambda file_id: read_case_file(case_id, file_id))
    result = timeband_agent.run(record["accident_date"], sources)
    result["fingerprint"] = timeband_agent.sources_fingerprint(record["accident_date"], statement, snapshot["files"])
    draft_compare.replace(case_id, TIMEBAND, result)


@router.post("/api/cases/{case_id}/analysis/timeband/draft")
def timeband_draft(case_id: str):
    record, snapshot = _case(case_id)
    try:
        _make_timeband(case_id, record, snapshot)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _timeband_view(case_id, record, snapshot)


JUDGE = {"confirm": memory.confirm, "reject": memory.reject}  # [사건 자료와 맞음] / [사건 자료와 다름]


def _judge(action):
    if action not in JUDGE:
        raise HTTPException(404, "없는 주소입니다")
    return JUDGE[action]


@router.put("/api/cases/{case_id}/analysis/timeband/{event_id}/{action}")
def timeband_confirm(case_id: str, event_id: str, action: str):
    judge = _judge(action)
    record, snapshot = _case(case_id)
    draft = memory.get_draft(case_id, TIMEBAND)
    if not draft or not any(event["id"] == event_id for event in draft["events"]):
        raise HTTPException(404, "AI 결과에 이 항목이 없습니다. 결과를 다시 만들어 주세요.")
    judge(case_id, TIMEBAND, event_id)
    return _timeband_view(case_id, record, snapshot)


# ---------- [사고 경위 맵] A3 근인 후보 에이전트 ----------

def _causemap_view(case_id, record, snapshot):
    draft = memory.get_draft(case_id, CAUSEMAP)
    if not draft:
        return None
    current = timeband_agent.sources_fingerprint(record["accident_date"], snapshot["input"].get("statement", ""), snapshot["files"])
    nodes = [draft_compare.mark(case_id, CAUSEMAP, node) for node in draft["nodes"]]
    return {"method": draft["method"], "note": draft["note"], "dropped": draft["dropped"], "nodes": nodes,
            "compare": draft_compare.compare_saved(case_id, CAUSEMAP), "stale": draft["fingerprint"] != current,
            "confirmed": sum(node["state"] == "사용자 확인" for node in nodes), "total": len(nodes)}


def _make_causemap(case_id, record, snapshot):
    """A3을 돌려 결과를 저장한다. 사고 경위가 없으면 ValueError."""
    data = snapshot["input"]
    result = causemap_agent.run(data.get("statement", ""), record["accident_date"],
                                data.get("accident_time", ""), snapshot["files"])
    result["fingerprint"] = timeband_agent.sources_fingerprint(record["accident_date"], data.get("statement", ""), snapshot["files"])
    draft_compare.replace(case_id, CAUSEMAP, result)


@router.post("/api/cases/{case_id}/analysis/causemap/draft")
def causemap_draft(case_id: str):
    record, snapshot = _case(case_id)
    try:
        _make_causemap(case_id, record, snapshot)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _causemap_view(case_id, record, snapshot)


@router.put("/api/cases/{case_id}/analysis/causemap/{node_id}/{action}")
def causemap_confirm(case_id: str, node_id: str, action: str):
    judge = _judge(action)
    record, snapshot = _case(case_id)
    draft = memory.get_draft(case_id, CAUSEMAP)
    if not draft or not any(node["id"] == node_id for node in draft["nodes"]):
        raise HTTPException(404, "AI 결과에 이 노드가 없습니다. 결과를 다시 만들어 주세요.")
    judge(case_id, CAUSEMAP, node_id)
    return _causemap_view(case_id, record, snapshot)


# ---------- [계산표·추정 손해액] 사건 자료 대조 (AI 없음) ----------

def _calc_check(case_id, record, snapshot):
    calc_result = build_analysis(record, snapshot)["calc"]
    text = ""
    if calc_result and calc_result["source_file_id"]:
        file = next((f for f in snapshot["files"] if f["id"] == calc_result["source_file_id"]), None)
        if file:
            text = timeband_agent.text_of(file["name"], read_case_file(case_id, file["id"]))
    return {"check": estimate_check.check_items(calc_result, text), "damage": estimate_check.damage_table(calc_result)}


# ---------- [과실비율 추정] 기준표 기본 비율 + A4 AI 추정 숫자 ----------

RATIO_SIDE = "ratio_side"
RATIO_AI = "ratio_ai"


class SideReq(BaseModel):
    side: Literal["A", "B"]


def _fingerprint(record, snapshot):
    return timeband_agent.sources_fingerprint(record["accident_date"], snapshot["input"].get("statement", ""), snapshot["files"])


def _base(case_id, snapshot):
    """기준표 기본 비율. 도표는 [도표 후보]에서 사람이 확인한 도표를 먼저 쓰고, 없으면 [자료 추천]에서 고른 도표를 쓴다.
    도표 후보 답이 "기준표 해당 없음"이고 사람이 도표를 확인하지 않았으면 숫자를 내지 않는다."""
    side = memory.get_draft(case_id, RATIO_SIDE) or ""
    pick = chart_candidate.picked_chart(case_id)
    if pick:
        return ratio_table.base_ratio(pick, side)
    if chart_candidate.says_none(case_id):
        return {"status": "기준표 해당 없음", "chart_no": "",
                "message": "[도표 후보]가 '기준표 해당 없음'이라 비율 숫자를 보여 주지 않습니다. 담당자가 검토해 주세요. "
                           "[자료 추천]에서 고른 도표가 맞다면 [도표 후보]에서 그 도표로 확인해 주세요."}
    return ratio_table.base_ratio(snapshot["input"].get("selected_chart_no", ""), side)


def _with_side(a, side):
    out = {"a": a, "b": 100 - a}
    if side:
        out["gap"], out["eul"] = (a, 100 - a) if side == "A" else (100 - a, a)
    return out


def _ratio_ai_view(case_id, record, snapshot, base):
    draft = memory.get_draft(case_id, RATIO_AI)
    if not draft:
        return None
    rows = [draft_compare.mark(case_id, RATIO_AI, row) for row in draft["adjustments"]]
    confirmed = [row for row in rows if row["state"] == "사용자 확인"]
    side = base.get("our_side", "")
    return {"method": draft["method"], "note": draft["note"], "dropped": draft["dropped"], "adjustments": rows,
            "ai": _with_side(draft["ai"]["a"], side) if draft["ai"] else None, "check": draft["check"],
            "estimate": _with_side(ratio_agent.recount(base["a"], confirmed), side), "compare": draft_compare.compare_saved(case_id, RATIO_AI),
            "stale": draft["fingerprint"] != _fingerprint(record, snapshot) or draft["chart_no"] != base["chart_no"],
            "confirmed": len(confirmed), "total": len(rows)}


def _ratio(case_id, record, snapshot):
    base = _base(case_id, snapshot)
    result = {"notice": ratio_table.NOTICE, **base}
    if base["status"] == "기본 비율":
        result["ai_draft"] = _ratio_ai_view(case_id, record, snapshot, base)
    return result


def _make_ratio(case_id, record, snapshot):
    """A4를 돌려 결과를 저장한다. 도표나 사고 경위가 없거나 도표 후보가 "기준표 해당 없음"이면 ValueError."""
    base = _base(case_id, snapshot)
    if base["status"] == "기준표 해당 없음":
        raise ValueError("[도표 후보]가 '기준표 해당 없음'이라 AI 추정 숫자를 만들지 않았습니다.")
    result = ratio_agent.run(base, snapshot["input"].get("statement", ""))
    result["fingerprint"], result["chart_no"] = _fingerprint(record, snapshot), base["chart_no"]
    draft_compare.replace(case_id, RATIO_AI, result)


def _ratio_step_view(case_id, record, snapshot):
    view = _ratio_ai_view(case_id, record, snapshot, _base(case_id, snapshot))
    return {"method": view["method"], "total": view["total"]}


@router.get("/api/cases/{case_id}/analysis/ratio")
def ratio_view(case_id: str):
    record, snapshot = _case(case_id)
    return _ratio(case_id, record, snapshot)


@router.get("/api/shared/{token}/analysis/ratio")
def shared_ratio_view(token: str):
    """공유 화면(읽기 전용)용. 사건 담당자가 고른 갑의 자리와 AI 추정까지 그대로 보여 주고, 고치지는 못한다."""
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없거나 취소되었습니다")
    return _ratio(record["id"], record, case_snapshot(record["id"]))


@router.put("/api/cases/{case_id}/analysis/ratio/side")
def ratio_side(case_id: str, body: SideReq):
    """갑이 기준표의 A·B 중 어느 자리인지 사람이 고른다. DB(analysis_memory)에 둔다."""
    record, snapshot = _case(case_id)
    memory.save_draft(case_id, RATIO_SIDE, body.side)
    return _ratio(case_id, record, snapshot)


@router.post("/api/cases/{case_id}/analysis/ratio/draft")
def ratio_draft(case_id: str):
    record, snapshot = _case(case_id)
    try:
        _make_ratio(case_id, record, snapshot)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _ratio(case_id, record, snapshot)


@router.put("/api/cases/{case_id}/analysis/ratio/{adjustment_id}/{action}")
def ratio_confirm(case_id: str, adjustment_id: str, action: str):
    judge = _judge(action)
    record, snapshot = _case(case_id)
    draft = memory.get_draft(case_id, RATIO_AI)
    if not draft or not any(row["id"] == adjustment_id for row in draft["adjustments"]):
        raise HTTPException(404, "AI 결과에 이 수정요소가 없습니다. 결과를 다시 만들어 주세요.")
    judge(case_id, RATIO_AI, adjustment_id)
    return _ratio(case_id, record, snapshot)


# ---------- [사고 경위 맵] 가운데 원반의 사고 그림 ----------

SCENE = "scene"


def _scene_view(case_id, record, snapshot):
    """그림은 볼 때마다 프로그램이 짠다. 도표·갑의 자리가 바뀌면 바로 따라 바뀐다. 방위·움직임만 결과에서 가져온다."""
    draft = memory.get_draft(case_id, SCENE)
    scene = scene_layout.compose(snapshot["input"].get("selected_chart_no", ""), memory.get_draft(case_id, RATIO_SIDE) or "", draft)
    scene["draft"] = None if not draft else {
        "method": draft["method"], "note": draft["note"], "dropped": draft["dropped"], "vehicles": draft["vehicles"],
        "compare": draft_compare.compare_saved(case_id, SCENE),
        "stale": draft["fingerprint"] != _fingerprint(record, snapshot), "total": len(draft["vehicles"])}
    return scene


def _make_scene(case_id, record, snapshot):
    """사고 그림 에이전트를 돌려 방위·움직임 결과를 저장한다. 사고 경위가 없으면 ValueError."""
    result = scene_agent.run(snapshot["input"].get("statement", ""))
    result["fingerprint"] = _fingerprint(record, snapshot)
    draft_compare.replace(case_id, SCENE, result)


def _scene_step_view(case_id, record, snapshot):
    draft = _scene_view(case_id, record, snapshot)["draft"]
    return {"method": draft["method"], "total": draft["total"]}


@router.post("/api/cases/{case_id}/analysis/scene/draft")
def scene_draft(case_id: str):
    record, snapshot = _case(case_id)
    try:
        _make_scene(case_id, record, snapshot)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _scene_view(case_id, record, snapshot)


# ---------- [AI 초안 만들기] 한 번에 실행 (오케스트레이터) ----------

STEPS = [("타임밴드", TIMEBAND, _make_timeband, _timeband_view), ("사고 경위 맵", CAUSEMAP, _make_causemap, _causemap_view),
         ("사고 그림", SCENE, _make_scene, _scene_step_view),
         ("도표 후보", chart_candidate.CHART, chart_candidate.make_chart, chart_candidate.step_view),
         ("과실비율 추정", RATIO_AI, _make_ratio, _ratio_step_view)]
METHOD_TEXT = {"AI": "AI 결과", "규칙 기반": "규칙 기반"}


def _judged(case_id):
    """[사건 자료와 맞음/다름]으로 판정한 줄 수(다섯 칸 합)."""
    return sum(len(memory.confirmed_ids(case_id, key) | memory.rejected_ids(case_id, key)) for _, key, _, _ in STEPS)


def _unjudged(case_id, key):
    """방금 새 결과로 바뀌면서 글이 달라져 판정이 풀린 줄 수."""
    return len(memory.changed_rows(case_id, key))


@router.post("/api/cases/{case_id}/analysis/draft-all")
def draft_all(case_id: str):
    """하부 버튼 순서대로 A1(타임밴드) → A3(사고 경위 맵) → 사고 그림 → 도표 후보 → A4(과실비율 추정)를 차례로 돌린다.
    한쪽이 실패해도 다른 쪽은 계속한다. 결과는 순서가 아니라 이름(key)으로 짝짓는다. [계산표]는 AI가 없어 돌리지 않는다."""
    record, snapshot = _case(case_id)
    steps = []
    made_any = False
    for name, key, make, view in STEPS:
        try:
            make(case_id, record, snapshot)
            made_any = True
        except ValueError as error:
            steps.append({"name": name, "key": key, "status": "건너뜀", "message": str(error)})
            continue
        except Exception:  # AI 호출 오류 등. 키나 내부 내용은 화면에 내지 않는다.
            steps.append({"name": name, "key": key, "status": "실패", "message": "결과를 만들지 못했습니다. 잠시 뒤 다시 눌러 주세요."})
            continue
        result = view(case_id, record, snapshot)
        if result["method"] not in METHOD_TEXT:  # A4는 키가 없으면 숫자를 지어내지 않는다.
            steps.append({"name": name, "key": key, "status": "건너뜀", "method": result["method"], "total": 0,
                          "message": "AI 키가 없어 AI 추정 숫자를 만들지 않았습니다. 기준표 기본 비율만 보여 줍니다."})
            continue
        compare = draft_compare.compare_saved(case_id, key)
        # 건수·확인 수는 쓰지 않는다(12-10 결정). 도표 후보의 결과 요약과 이전 결과 비교만 적는다.
        message = " · ".join(text for text in (result.get("message", ""), compare and compare["text"]) if text)
        steps.append({"name": name, "key": key, "status": "완료", "method": result["method"], "total": result["total"],
                      "compare": compare, "message": message, "unjudged": _unjudged(case_id, key)})
    if made_any:
        memory.set_showing_previous(case_id, False)
    memory.save_last_run(case_id, steps)
    return {"steps": steps, "showing_previous": memory.showing_previous(case_id), "fake_ai": fake_ai.on()}


@router.post("/api/cases/{case_id}/analysis/restore-previous")
def restore_previous(case_id: str):
    """[이전으로] 버튼: 다섯 칸을 바로 앞 결과로 되돌린다. AI를 부르지 않는다. 사람이 고른 도표·갑의 자리는 그대로 둔다."""
    _case(case_id)
    steps = []
    showing_previous = not memory.showing_previous(case_id)
    changed = False
    for name, key, _, _ in STEPS:
        if draft_compare.restore(case_id, key):
            changed = True
            steps.append({"name": name, "key": key, "status": "되돌림", "compare": draft_compare.compare_saved(case_id, key),
                          "message": "이전 결과를 표시합니다." if showing_previous else "새 결과를 다시 표시합니다.",
                          "unjudged": _unjudged(case_id, key)})
        else:
            steps.append({"name": name, "key": key, "status": "그대로", "message": "이전 결과가 없습니다."})
    if changed:
        memory.set_showing_previous(case_id, showing_previous)
    memory.save_last_run(case_id, steps)
    return {"steps": steps, "showing_previous": memory.showing_previous(case_id), "fake_ai": fake_ai.on()}


@router.get("/api/analysis/mode")
def analysis_mode():
    """AI를 쓸 수 있는지(키가 있거나 가짜 AI 모드)와 가짜 AI 모드인지 알려 준다. 키 값·사건 자료는 돌려주지 않는다."""
    fake = fake_ai.on()
    return {"fake_ai": fake, "ai_ready": fake or bool(os.getenv("LLM_API_KEY")), "local_db": store.LOCAL}
