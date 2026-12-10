"""Validate user-entered facts and derive cautious case views without demo facts."""

from datetime import date, datetime

from . import calc
from .chart_analysis import analyze, validate_chart_no, validate_facts
from .causemap_analysis import build_nodes
from ..db.store import case_snapshot
from ..data.types_data import EVIDENCE, FRAGILE, TYPES, WHERE

NUMBER_LABELS = {
    "case_number": "사건 번호",
    "insurance_claim_number": "보험사 사고접수번호",
    "police_report_number": "경찰 교통사고 접수번호",
}
FIELDS = ("place", "statement_time", "video_time", "photo_date", "statement",
          "estimate_date", "doc_total", "items", "type_id", "fact_overrides", "selected_chart_no", *NUMBER_LABELS)


def numbered_case(record):
    accident_day = record["accident_date"].replace("-", "")
    suffix = record["id"].removeprefix("CASE-")
    return {**record, "case_number": f"{accident_day}-{suffix}"}


def validate_input(data):
    if not isinstance(data, dict) or set(data) - set(FIELDS):
        raise ValueError("지원하지 않는 입력 항목이 있습니다")
    clean = {}
    for key in ("place", "statement"):
        value = data.get(key, "")
        if not isinstance(value, str) or len(value) > (5000 if key == "statement" else 200):
            raise ValueError(f"{key} 입력이 너무 깁니다")
        clean[key] = value.strip()
    for key in ("statement_time", "video_time"):
        value = data.get(key, "") or ""
        if not isinstance(value, str):
            raise ValueError(f"{key} 형식이 올바르지 않습니다")
        try:
            if value:
                datetime.strptime(value, "%H:%M")
        except ValueError as error:
            raise ValueError(f"{key}는 HH:MM 형식이어야 합니다") from error
        clean[key] = value
    for key in ("photo_date", "estimate_date"):
        value = data.get(key, "") or ""
        try:
            if value and date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except (ValueError, TypeError) as error:
            raise ValueError(f"{key}는 YYYY-MM-DD 형식이어야 합니다") from error
        clean[key] = value
    total = data.get("doc_total")
    if total in ("", None):
        clean["doc_total"] = None
    elif isinstance(total, bool) or not isinstance(total, int) or not 0 <= total <= 10**12:
        raise ValueError("문서 합계는 0 이상의 정수여야 합니다")
    else:
        clean["doc_total"] = total
    items = data.get("items", [])
    if not isinstance(items, list) or len(items) > 50:
        raise ValueError("견적 항목은 50개까지 입력할 수 있습니다")
    clean["items"] = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not 1 <= len(item["name"].strip()) <= 100:
            raise ValueError("견적 항목명을 입력해 주세요")
        amount = item.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, int) or not 0 <= amount <= 10**12:
            raise ValueError("견적 금액은 0 이상의 정수여야 합니다")
        clean["items"].append({"name": item["name"].strip(), "amount": amount})
    type_id = data.get("type_id", "") or ""
    if type_id and type_id not in {t[0] for t in TYPES}:
        raise ValueError("사고 유형을 다시 선택해 주세요")
    clean["type_id"] = type_id
    clean["fact_overrides"] = validate_facts(data.get("fact_overrides", {}))
    clean["selected_chart_no"] = validate_chart_no(data.get("selected_chart_no", "") or "")
    for key, label in NUMBER_LABELS.items():
        if key not in data:
            continue
        number = data[key]
        if not isinstance(number, str) or len(number.strip()) > 100:
            raise ValueError(f"{label}는 100자 이하로 입력해 주세요")
        clean[key] = number.strip()
    return clean


def case_view(record):
    snapshot = case_snapshot(record["id"])
    data, files, estimates = snapshot["input"], snapshot["files"], snapshot["estimates"]
    confirmed_estimate = next((row for row in estimates if row["confirmed_at"]), None)
    acc = record["accident_date"]
    checks = []
    st, vd = data.get("statement_time"), data.get("video_time")
    if st and vd:
        minutes = calc.time_gap_minutes(st + ":00", vd + ":00")
        checks.append({"title": "사고 시각", "badge": "확인 필요", "headline": f"{minutes}분 차이",
                       "body": f"입력한 사고 시각 {st}, 영상 시계 {vd}", "source": "사용자 입력"})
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
        if diff is not None:
            checks.append({"title": "견적서 합계", "badge": "불일치" if diff else "확인 필요",
                           "headline": f"{abs(diff):,}원 차이" if diff else "차이 없음",
                           "body": f"입력한 문서 합계 {doc_total:,}원, 항목 합계 {recount:,}원", "source": "사용자 입력"})
    if data.get("photo_date"):
        days = calc.days_before(data["photo_date"], acc)
        checks.append({"title": "입력한 사진 촬영일", "badge": "확인 필요",
                       "headline": f"사고일보다 {days}일 앞섬" if days > 0 else ("사고일과 같음" if days == 0 else f"사고일보다 {-days}일 뒤"),
                       "body": f"사진 날짜 {data['photo_date']}, 사고일 {acc}", "source": "사용자 입력"})
    # (정렬 날짜, 같은 날 순서, 항목). 사진·견적은 시각이 없어 같은 날이면 사고 뒤, 날짜 없는 영상 시각은 사고 바로 뒤.
    events = []
    if data.get("photo_date"):
        events.append((data["photo_date"], 2, {"when": data["photo_date"], "clock": "", "title": "입력한 사진 촬영일", "source": "사용자 입력"}))
    if st:
        events.append((acc, 0, {"when": acc, "clock": st, "title": "사고 시각(입력)", "source": "사용자 입력"}))
    if vd:
        events.append((acc, 1, {"when": "날짜 미입력", "clock": vd, "title": "영상 시계 시각", "source": "사용자 입력"}))
    estimate_date = confirmed_estimate.get("estimate_date") if confirmed_estimate else data.get("estimate_date")
    if estimate_date:
        events.append((estimate_date, 3, {"when": estimate_date, "clock": "", "title": "수리 견적일", "source": "견적서 확인값" if confirmed_estimate else "기존 입력값"}))
    timeline = [{"no": n, **event} for n, (_, _, event) in enumerate(sorted(events, key=lambda e: e[:2]), 1)]
    gaps = []
    if data.get("photo_date") and st:
        photo_no = next(item["no"] for item in timeline if item["title"] == "입력한 사진 촬영일")
        # 간격 표시는 after 번호 뒤에 그려지므로, 사진이 사고 뒤면 사진 바로 앞에 둔다.
        gaps.append({"after": photo_no if data["photo_date"] < acc else photo_no - 1, "text": f"{abs(calc.days_before(data['photo_date'], acc))}일",
                     "basis": "입력한 사진 촬영일과 사고일"})
    if st and vd:
        accident_no = next(item["no"] for item in timeline if item["title"] == "사고 시각(입력)")
        gaps.append({"after": accident_no, "text": f"{calc.time_gap_minutes(st + ':00', vd + ':00')}분",
                     "basis": "진술 시각과 영상 시계(영상 날짜 미확인)"})
    chosen = next((t for t in TYPES if t[0] == data.get("type_id")), None)
    evidence = {file["evidence_code"]: ("있음", file["name"]) for file in files}
    if data.get("statement"):
        evidence.setdefault("E24", ("확인 필요", "입력한 사고 경위 · 원본 미제출"))
    if data.get("place"):
        evidence.setdefault("E29", ("확인 필요", "입력한 사고 장소 · 위치 자료 미제출"))
    if files:
        evidence["E30"] = ("있음", "업로드 원본 SHA-256 기록")
    type_check = None
    if chosen:
        rows = [{"no": code, "name": EVIDENCE[code], "status": evidence.get(code, ("없음", ""))[0],
                 "source": evidence.get(code, ("없음", ""))[1], "fragile": code in FRAGILE, "where": WHERE.get(code, "")}
                for code in chosen[3]]
        type_check = {"type": {"id": chosen[0], "name": chosen[1], "focus": chosen[2]},
                      "rows": rows, "have": sum(row["status"] == "있음" for row in rows), "total": len(rows)}
    estimate_for_map = confirmed_estimate or ({"items": items, "estimate_date": estimate_date} if items else None)
    nodes = build_nodes(data.get("statement", ""), acc, st, files, estimate_for_map, snapshot["reviews"])
    for node in nodes:
        if node["branch"] == "사고 후 손해" and node["said_by"] == "견적 확인값":
            node["tl_no"] = next((i["no"] for i in timeline if i["title"] == "수리 견적일"), None)
        elif st:
            node["tl_no"] = next((i["no"] for i in timeline if i["title"] == "사고 시각(입력)"), None)
    causemap = {"branches": ["사고 전", "직접 행위", "충돌", "사고 후 손해"], "nodes": nodes,
                "heads": [], "heads_text": "", "heads_basis": "방향 정보가 입력되지 않았습니다",
                "notice": "입력 내용을 정리한 연결이며 원인이나 책임 판단이 아닙니다.",
                "note": "사용자 입력을 토대로 만든 초안입니다. 원본 자료와 대조해 주세요."}
    has_input = any(value for value in data.values())
    visible_input = {key: value for key, value in data.items() if key not in NUMBER_LABELS}
    return {"case": numbered_case(record), "input": visible_input, "files": files, "checks": checks, "calc": calc_result,
            "timeline": timeline, "timeline_gaps": gaps, "causemap": causemap, "type_check": type_check,
            "estimate_reviews": estimates,
            "chart_analysis": analyze(data.get("statement", ""), data.get("place", ""), data.get("fact_overrides"), files,
                                      data.get("selected_chart_no", "")),
            "status": "확인 필요" if has_input or files else "자료 없음"}
