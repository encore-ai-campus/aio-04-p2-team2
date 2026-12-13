"""[과실비율 추정] 맨 위 "도표 후보" API (분석 담당 파일).

도표 후보 에이전트(agents/chart_agent.py)의 결과와 사람이 고른 도표를 DB(analysis_memory, case_analysis 표)에 둔다.
사람이 고른 도표("chart_pick")는 [과실비율 추정]의 기준표 숫자를 정할 때 [자료 추천]의 선택보다 먼저 쓴다.
계정 검사는 main.py의 case_access_guard가 /api/cases/{id}/... 주소마다 한다.
"""

from fastapi import APIRouter, HTTPException

from ...agents import chart_agent, timeband_agent
from ...db.store import case_snapshot, get_created_case, shared_case
from ...services import analysis_memory as memory, draft_compare
from ...services.ratio_table import book_rows

router = APIRouter()
CHART = "chart_candidates"
PICK = "chart_pick"


def _case(case_id):
    record = get_created_case(case_id)
    if not record:
        raise HTTPException(404, "사건이 없습니다")
    return record, case_snapshot(case_id)


def _fingerprint(record, snapshot):
    return timeband_agent.sources_fingerprint(record["accident_date"], snapshot["input"].get("statement", ""), snapshot["files"])


def picked_chart(case_id):
    """사람이 확인한 도표 번호(기준표 지금 번호). 없으면 빈 글자."""
    return memory.get_draft(case_id, PICK) or ""


def says_none(case_id):
    """도표 후보 답이 "없음"(기준표 해당 없음)인가."""
    draft = memory.get_draft(case_id, CHART)
    return bool(draft) and draft["result"] == "없음"


def step_view(case_id, record, snapshot):
    """[AI 결과 만들기] 한 줄 요약."""
    draft = memory.get_draft(case_id, CHART)
    text = {"있음": f"도표 후보 {len(draft['candidates'])}건 · 미확정", "준용": f"준용 후보 {len(draft['candidates'])}건 · 확인 필요",
            "없음": "기준표 해당 없음 · 담당자 검토", "확인 필요": "검사에서 모두 걸러짐 · 확인 필요",
            "도표 미선택": "도표 후보 없음 · [자료 추천]에서 사고 유형을 골라 주세요"}[draft["result"]]
    return {"method": draft["method"], "total": len(draft["candidates"]), "message": text}


SIGNAL_WORDS = ("녹색", "적색", "황색", "화살표", "점멸", "비보호")


def _pieces(word):
    """낱말을 사건 자료에서 찾을 조각으로 나눈다. 녹색화살표 → 녹색, 화살표."""
    found = [w for w in SIGNAL_WORDS if w in word]
    return found or [word]


def choose_conditions(candidates, statement):
    """[고르는 조건]·[사건 자료에 있나] 칸. AI 없이 프로그램이 계산한다.
    후보끼리 같은 역할 낱말(예: 직진)은 빼고, 서로 다른 낱말만 남긴다. 그 낱말이 사고 경위 글에 있는지 낱말만 찾는다."""
    if len(candidates) < 2:
        return [{"choose": "", "in_case": ""} for _ in candidates]
    rows = []
    common = {side: set.intersection(*(set(c[f"{side}_role"].split()) for c in candidates)) for side in ("a", "b")}
    for c in candidates:
        parts, words = [], []
        for side in ("a", "b"):
            rest = [w for w in c[f"{side}_role"].split() if w not in common[side]]
            if rest:
                parts.append(f"{side.upper()} {' '.join(rest)}")
                words += rest
        if not parts and c.get("variant"):
            parts, words = [c["variant"]], c["variant"].split()
        hits = sorted({piece for w in words for piece in _pieces(w) if piece in statement})
        rows.append({"choose": " / ".join(parts),
                     "in_case": (f"낱말 있음: {', '.join(hits)} · 어느 차의 일인지 확인" if hits else "없음") if parts else ""})
    return rows


def chart_view(case_id, record, snapshot):
    draft = memory.get_draft(case_id, CHART)
    selected = chart_agent.current_no(snapshot["input"].get("selected_chart_no", ""))
    pick = picked_chart(case_id)
    view = {"selected": selected, "pick": pick, "draft": None}
    if draft:
        chosen = [c["chart"] for c in draft["candidates"]]
        view["draft"] = {**draft, "compare": draft_compare.compare_saved(case_id, CHART), "stale": draft["fingerprint"] != _fingerprint(record, snapshot),
                         "differs_from_selected": bool(selected) and draft["result"] in ("있음", "준용") and selected not in chosen
                                                  or (bool(selected) and draft["result"] == "없음")}
        view["draft"].pop("fingerprint", None)
        statement = snapshot["input"].get("statement", "")
        view["draft"]["candidates"] = [{**c, **extra} for c, extra in zip(draft["candidates"], choose_conditions(draft["candidates"], statement))]
    return view


def make_chart(case_id, record, snapshot):
    """도표 후보 에이전트를 돌려 결과를 저장한다. 사고 경위가 없으면 ValueError."""
    result = chart_agent.run(snapshot["input"].get("statement", ""), snapshot["input"].get("selected_chart_no", ""))
    result["fingerprint"] = _fingerprint(record, snapshot)
    draft_compare.replace(case_id, CHART, result)
    return result


@router.get("/api/cases/{case_id}/analysis/chart")
def chart_get(case_id: str):
    record, snapshot = _case(case_id)
    return chart_view(case_id, record, snapshot)


@router.get("/api/shared/{token}/analysis/chart")
def shared_chart_get(token: str):
    record = shared_case(token)
    if not record:
        raise HTTPException(404, "공유 링크가 없거나 취소되었습니다")
    return chart_view(record["id"], record, case_snapshot(record["id"]))


@router.post("/api/cases/{case_id}/analysis/chart/draft")
def chart_draft(case_id: str):
    record, snapshot = _case(case_id)
    try:
        make_chart(case_id, record, snapshot)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return chart_view(case_id, record, snapshot)


@router.put("/api/cases/{case_id}/analysis/chart/pick/{chart}")
def chart_pick(case_id: str, chart: str):
    """사람이 도표 하나를 확인한다. 결과 후보에 있는 번호나 [자료 추천]에서 고른 도표만 받는다."""
    record, snapshot = _case(case_id)
    draft = memory.get_draft(case_id, CHART)
    selected = chart_agent.current_no(snapshot["input"].get("selected_chart_no", ""))
    allowed = ([c["chart"] for c in draft["candidates"]] if draft else []) + ([selected] if selected else [])
    if chart not in allowed or chart not in book_rows():
        raise HTTPException(404, "도표 후보에 이 번호가 없습니다. 후보를 다시 만들어 주세요.")
    memory.save_draft(case_id, PICK, chart)
    return chart_view(case_id, record, snapshot)


@router.delete("/api/cases/{case_id}/analysis/chart/pick")
def chart_unpick(case_id: str):
    """확인을 취소한다. [과실비율 추정]은 다시 [자료 추천]의 선택을 쓴다."""
    record, snapshot = _case(case_id)
    memory.save_draft(case_id, PICK, "")
    return chart_view(case_id, record, snapshot)
