"""[분석 결과] 탭: 계산표 · 타임밴드 · 근인맵 결과를 만든다. (분석 담당 파일)

created_case.py의 case_view()에서 [분석 결과] 부분을 복사해 왔다(main 7a09cbf 기준).
지금은 원본과 같은 결과를 내는 복사본이며, 아직 어디서도 부르지 않는다.
대시보드 확인 항목(checks)과 [자료 추천] 결과는 created_case.py에 그대로 둔다.
"""

from . import calc
from .causemap_analysis import build_nodes


def build_analysis(record, snapshot):
    """사건 기록과 저장된 자료(snapshot)로 calc, timeline, timeline_gaps, causemap을 만든다."""
    data, files, estimates = snapshot["input"], snapshot["files"], snapshot["estimates"]
    confirmed_estimate = next((row for row in estimates if row["confirmed_at"]), None)
    acc = record["accident_date"]
    accident_time = data.get("accident_time") or ""

    # 계산표 · 추정 손해액
    items = confirmed_estimate["items"] if confirmed_estimate else data.get("items", [])
    doc_total = confirmed_estimate["document_total"] if confirmed_estimate else data.get("doc_total")
    calc_result = None
    if items:
        recount = calc.sum_amounts(items)
        diff = doc_total - recount if doc_total is not None else None
        calc_result = {"items": items, "recount": recount, "doc_total": doc_total, "diff": diff,
                       "estimate_date": confirmed_estimate.get("estimate_date") if confirmed_estimate else data.get("estimate_date", ""),
                       "source_file_id": confirmed_estimate["file_id"] if confirmed_estimate else None,
                       "source": "확인한 업로드 견적서" if confirmed_estimate else "기존 입력값",
                       "diff_text": "문서가 많음" if diff is not None and diff > 0 else
                                    ("문서가 적음" if diff is not None and diff < 0 else "차이 없음" if diff == 0 else "문서 합계 미입력"),
                       "note": "사용자가 원본과 대조해 확인한 항목의 합계입니다. 인정액이나 확정 손해액은 아닙니다." if confirmed_estimate else "기존 입력 항목의 합계입니다. 원본 견적서와 대조해 주세요."}

    # 타임라인: 날짜와 선택 입력한 사고 시각을 표시한다.
    events = []
    if accident_time:
        events.append((acc, 0, {"when": acc, "clock": accident_time, "title": "사고 발생 시각", "source": "사용자 입력"}))
    estimate_date = confirmed_estimate.get("estimate_date") if confirmed_estimate else data.get("estimate_date")
    if estimate_date:
        events.append((estimate_date, 3, {"when": estimate_date, "clock": "", "title": "수리 견적일", "source": "견적서 확인값" if confirmed_estimate else "기존 입력값"}))
    timeline = [{"no": n, **event} for n, (_, _, event) in enumerate(sorted(events, key=lambda e: e[:2]), 1)]
    gaps = []

    # 근인맵
    estimate_for_map = confirmed_estimate or ({"items": items, "estimate_date": estimate_date} if items else None)
    nodes = build_nodes(data.get("statement", ""), acc, accident_time, files, estimate_for_map, snapshot["reviews"])
    for node in nodes:
        if node["branch"] == "사고 후" and node["said_by"] == "견적 확인값":
            node["tl_no"] = next((i["no"] for i in timeline if i["title"] == "수리 견적일"), None)
        elif accident_time:
            node["tl_no"] = next((i["no"] for i in timeline if i["title"] == "사고 발생 시각"), None)
    causemap = {"branches": ["사고 전", "사고 직전", "충돌", "사고 후"], "nodes": nodes,
                "heads": [], "heads_text": "", "heads_basis": "방향 정보가 입력되지 않았습니다",
                "notice": "입력 내용을 정리한 연결이며 원인이나 책임 판단이 아닙니다.",
                "note": "입력을 토대로 만든 초안입니다."}

    return {"calc": calc_result, "timeline": timeline, "timeline_gaps": gaps, "causemap": causemap}
