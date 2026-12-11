"""Small, explicitly curated KNIA chart index and fact-to-evidence suggestions.

This is a candidate finder, not a full copy of the official criteria or a fault decision.
"""

import re

import httpx

from ..data.types_data import EVIDENCE

SOURCE = "https://accident.knia.or.kr/standard"
CHECKED = "2026-12-09"
OTHER = "other"

CHARTS = [
    {"no": "차3-6", "name": "신호 교차로 직진차와 좌회전차", "pattern": "straight_left",
     "url": "https://accident.knia.or.kr/myaccident-content?chartNo=%EC%B0%A83-6&chartType=1",
     "conditions": [("setting", "signal_intersection", "신호기 있는 교차로"), ("straight_signal", "green", "직진차 녹색 신호"), ("left_signal", "red", "좌회전차 적색 신호")]},
    {"no": "차11-2", "name": "직진 차로와 우측 직진 전용 차로의 좌회전차", "pattern": "straight_left",
     "url": "https://accident.knia.or.kr/myaccident-content?chartNo=%EC%B0%A811-2&chartType=1",
     "conditions": [("setting", "signal_intersection", "신호기 있는 교차로"), ("left_lane", "right_straight_only", "좌회전차가 우측 직진 전용 차로에서 좌회전")]},
    {"no": "245", "name": "선행 사고 후 정차 차량에 대한 추돌", "pattern": "rear_end",
     "url": "https://accident.knia.or.kr/myaccident-content?chartNo=245&chartType=1",
     "conditions": [("setting", "general_road", "일반도로"), ("lead_state", "after_prior_accident", "앞차가 앞선 사고 후 정차")]},
    {"no": "253", "name": "주행 또는 막 정지한 앞차에 대한 추돌", "pattern": "rear_end",
     "url": "https://accident.knia.or.kr/myaccident-content?chartNo=253&chartType=1",
     "conditions": [("lead_state", "moving_or_just_stopped", "앞차가 주행 중이거나 막 정지")]},
    {"no": "255", "name": "노변 주·정차 차량에 대한 충돌", "pattern": "rear_end",
     "url": "https://accident.knia.or.kr/myaccident-content?chartNo=255&chartType=1",
     "conditions": [("lead_state", "roadside_parked", "앞차가 노변에 주·정차")]},
    {"no": "차51-1", "name": "주차 통로 진행차와 주차구획 출차", "pattern": "parking_exit",
     "url": "https://accident.knia.or.kr/myaccident-content?chartNo=%EC%B0%A851-1&chartType=1",
     "conditions": [("setting", "parking_lot", "주차장 또는 유사 장소"), ("parking_motion", "exiting_stall", "한 차량이 주차구획에서 출차")]},
    {"no": "252-2", "name": "양측 차량의 동일 차로 동시 진로변경", "pattern": "lane_change",
     "url": "https://accident.knia.or.kr/myaccident-content?chartNo=252-2&chartType=1",
     "conditions": [("lane_timing", "simultaneous", "양측 차량이 거의 동시에 같은 차로로 변경")]},
]

FACTS = {
    "setting": ("사고 장소 유형", {"unknown": "확인 안 됨", "signal_intersection": "신호 교차로", "general_road": "일반도로", "highway": "고속도로", "parking_lot": "주차장"}),
    "pattern": ("차량 진행·충돌 형태", {"unknown": "확인 안 됨", "straight_left": "직진차·좌회전차", "rear_end": "추돌", "parking_exit": "주차구획 출차", "lane_change": "진로변경"}),
    "straight_signal": ("직진차 신호", {"unknown": "확인 안 됨", "green": "녹색", "other": "녹색 아님"}),
    "left_signal": ("좌회전차 신호", {"unknown": "확인 안 됨", "red": "적색", "other": "적색 아님"}),
    "left_lane": ("좌회전차 차로", {"unknown": "확인 안 됨", "right_straight_only": "우측 직진 전용 차로", "other": "그 외"}),
    "lead_state": ("앞차 상태", {"unknown": "확인 안 됨", "after_prior_accident": "앞선 사고 후 정차", "moving_or_just_stopped": "주행 또는 막 정지", "roadside_parked": "노변 주·정차"}),
    "parking_motion": ("주차 차량 움직임", {"unknown": "확인 안 됨", "exiting_stall": "주차구획 출차", "other": "그 외"}),
    "lane_timing": ("차로 변경 시점", {"unknown": "확인 안 됨", "simultaneous": "거의 동시", "completed": "한쪽 변경 완료"}),
}

MATERIALS = {
    "setting": [("E05", "현장 구조와 차량 위치를 확인"), ("E29", "사고 장소를 특정")],
    "pattern": [("E01", "차량 진행 방향과 충돌 순서를 확인"), ("E05", "파손 위치와 충돌 지점을 확인")],
    "straight_signal": [("E01", "사고 당시 직진차 신호를 확인"), ("E03", "차량과 신호가 함께 보이는 영상 확보를 요청"), ("E22", "신호 현시를 대조")],
    "left_signal": [("E01", "좌회전차의 진입 신호를 확인"), ("E03", "신호가 보이는 영상 확보를 요청"), ("E22", "신호 현시를 대조")],
    "left_lane": [("E06", "차로별 노면표시를 확인"), ("E01", "좌회전차의 출발 차로를 확인")],
    "lead_state": [("E01", "앞차의 주행·정차 및 앞선 사고 여부를 확인"), ("E05", "정차 위치와 파손 상태를 확인")],
    "parking_motion": [("E03", "주차구획 출차 장면 확보를 요청"), ("E05", "주차구획과 통로 위치를 확인")],
    "lane_timing": [("E01", "양측 차로 변경 시작·완료 시점을 확인"), ("E03", "전체 진행 장면 확보를 요청")],
}

QUESTIONS = {
    "setting": "사고 장소가 신호 교차로, 일반도로, 고속도로, 주차장 중 어디에 해당하나요?",
    "pattern": "각 차량의 진행 방향과 충돌 순서는 어떻게 되나요? 직진·좌회전, 추돌, 출차, 차로 변경 중 해당하는 상황이 있나요?",
    "straight_signal": "사고 당시 직진 차량의 신호는 무엇이었나요?",
    "left_signal": "사고 당시 좌회전 차량의 신호는 무엇이었나요?",
    "left_lane": "좌회전 차량이 출발한 차로의 노면표시는 무엇이었나요?",
    "lead_state": "충돌 직전 앞차는 주행 중, 막 정지, 앞선 사고 후 정차, 노변 주·정차 중 어떤 상태였나요?",
    "parking_motion": "주차 차량이 주차구획에서 나오는 중이었나요?",
    "lane_timing": "두 차량의 차로 변경은 거의 동시에 시작됐나요, 아니면 한쪽이 먼저 완료했나요?",
}


_RESULT_CACHE = {}


def _twice(value):
    """페이지에서 '100100'처럼 같은 숫자가 두 번 붙어 읽히는 경우를 한 번으로 줄인다."""
    half = len(value) // 2
    return value[:half] if len(value) % 2 == 0 and half and value[:half] * 2 == value else value


def official_result(chart_no):
    """공식 도표 페이지에서 과실 비율 결과를 읽어 저장한다. 실패하면 None (다음에 다시 읽는다)."""
    chart = next((c for c in CHARTS if c["no"] == chart_no), None)
    if not chart:
        return None
    if chart_no in _RESULT_CACHE:
        return _RESULT_CACHE[chart_no]
    try:
        html = httpx.get(chart["url"], timeout=4).content.decode("utf-8", errors="replace")
    except httpx.HTTPError:
        return None
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    base = re.search(r"A 기본 과실\s*([\d ]+?)\s*B 기본 과실\s*([\d ]+?)\s*자동차", text)
    final = re.findall(r"(\d[\d ]*?)\s*%\s*자동차\s*([AB])", text)
    situation = re.findall(r"자동차\s*([AB])\s*:\s*(\S+ \S+)", text)
    if not base or len(final) < 2 or len(situation) < 2:
        return None
    digits = lambda value: _twice(re.sub(r"\s", "", value))  # 페이지가 "0 0", "100 100"처럼 띄어 써서 공백을 지운다
    result = {
        "base": {"A": digits(base.group(1)), "B": digits(base.group(2))},
        "final": {letter: digits(value) for value, letter in final[:2]},
        "situation": {letter: state for letter, state in situation[:2]},
        "source_url": chart["url"],
    }
    _RESULT_CACHE[chart_no] = result
    return result


def chart_options():
    return [{"chart_no": chart["no"], "name": chart["name"], "source_url": chart["url"]} for chart in CHARTS] + [
        {"chart_no": OTHER, "name": "해당 도표 없음 · 담당자 검토", "source_url": SOURCE}]


def validate_chart_no(value):
    if not isinstance(value, str) or value not in {item["chart_no"] for item in chart_options()} | {""}:
        raise ValueError("사고유형을 다시 선택해 주세요")
    return value


def validate_facts(value):
    if not isinstance(value, dict) or set(value) - set(FACTS):
        raise ValueError("확인 사실 항목을 다시 선택해 주세요")
    if any(v not in FACTS[k][1] for k, v in value.items()):
        raise ValueError("확인 사실 값을 다시 선택해 주세요")
    return {k: v for k, v in value.items() if v != "unknown"}


def _chart_candidate(chart, values, *, pattern_unknown=False):
    checks = []
    if pattern_unknown:
        checks.append({"fact": "pattern", "label": FACTS["pattern"][0], "status": "미상"})
    for key, expected, label in chart["conditions"]:
        actual = values[key]
        checks.append({"fact": key, "label": label, "status": "미상" if actual == "unknown" else "부합" if actual == expected else "불일치"})
    status = "비적용 가능" if any(c["status"] == "불일치" for c in checks) else "추가 확인 필요" if any(c["status"] == "미상" for c in checks) else "조건상 후보"
    return {"chart_no": chart["no"], "name": chart["name"], "status": status,
            "conditions": checks, "source_url": chart["url"], "checked_at": CHECKED}


def accident_text_candidates(analysis):
    """Broaden the AI search when the rules could not identify any collision pattern."""
    values = {fact["key"]: fact["value"] for fact in analysis["facts"]}
    if analysis["candidates"] or values["pattern"] != "unknown":
        return []
    candidates = [_chart_candidate(chart, values, pattern_unknown=True) for chart in CHARTS]
    return [row for row in candidates if row["status"] != "비적용 가능"]


def analyze(statement="", place="", overrides=None, files=None, selected_chart_no=""):
    validate_chart_no(selected_chart_no)
    text = f"{place} {statement}".lower()
    values = {key: "unknown" for key in FACTS}
    def found(key, value, *terms):
        if any(term in text for term in terms):
            values[key] = value
    found("setting", "signal_intersection", "신호등 있는 교차로", "신호 교차로", "신호기가 있는 교차로")
    found("setting", "general_road", "일반도로", "일반 도로")
    found("setting", "parking_lot", "주차장", "주차 구획", "주차구획")
    found("setting", "highway", "고속도로")
    matches = []
    if "직진" in text and "좌회전" in text:
        matches.append("straight_left")
    if any(term in text for term in ("추돌", "뒤에서 들이받", "후방 충돌")):
        matches.append("rear_end")
    if any(term in text for term in ("주차구획에서 출차", "주차 구획에서 출차")):
        matches.append("parking_exit")
    if any(term in text for term in ("진로변경", "차로 변경", "차선 변경")):
        matches.append("lane_change")
    if len(matches) == 1:
        values["pattern"] = matches[0]
    found("lead_state", "after_prior_accident", "앞선 사고 후 정차", "선행 사고 후 정차")
    found("lead_state", "moving_or_just_stopped", "주행 중인 앞차", "막 정지한 앞차")
    found("lead_state", "roadside_parked", "노변 주차", "노변 정차")
    found("parking_motion", "exiting_stall", "주차구획에서 출차", "주차 구획에서 출차")
    found("lane_timing", "simultaneous", "동시에 차로 변경", "동시에 진로변경")
    found("lane_timing", "completed", "차로 변경을 완료", "진로변경을 완료")
    found("left_lane", "right_straight_only", "우측 직진 전용 차로", "오른쪽 직진 전용 차로")
    found("straight_signal", "green", "직진차 녹색 신호", "직진 신호는 녹색")
    found("left_signal", "red", "좌회전차 적색 신호", "좌회전 신호는 적색")
    overrides = validate_facts(overrides or {})
    values.update(overrides)
    candidates = []
    for chart in CHARTS:
        if chart["pattern"] not in ([values["pattern"]] if "pattern" in overrides or len(matches) <= 1 else matches):
            continue
        candidates.append(_chart_candidate(chart, values))
    candidates.sort(key=lambda c: (c["status"] == "비적용 가능", c["status"] != "조건상 후보"))
    active = [c for c in candidates if c["status"] != "비적용 가능"]
    relevant = {"pattern"} | {check["fact"] for c in candidates for check in c["conditions"]}
    selected = next((chart for chart in CHARTS if chart["no"] == selected_chart_no), None)
    if selected:
        relevant.update(key for key, _, _ in selected["conditions"])
    if not candidates:
        relevant.add("setting")
    facts = [{"key": key, "label": label, "value": values[key], "display": options[values[key]],
              "options": options, "relevant": key in relevant,
              "source": "사용자 확인" if key in overrides else "입력 문장 단서" if values[key] != "unknown" else "확인 안 됨"}
             for key, (label, options) in FACTS.items()]
    needed = list(dict.fromkeys(check["fact"] for c in active for check in c["conditions"] if check["status"] == "미상"))
    if values["pattern"] == "unknown" and not matches:
        needed = ["pattern", "setting"]
    questions = [{"fact": key, "label": FACTS[key][0], "question": QUESTIONS[key]}
                 for key in needed if values[key] == "unknown"]
    if selected:
        recommendation_keys = list(dict.fromkeys(["pattern"] + [key for key, _, _ in selected["conditions"]]))
    elif selected_chart_no == OTHER:
        recommendation_keys = []
    else:
        recommendation_keys = []
    grouped = {}
    for key in recommendation_keys:
        for code, reason in MATERIALS[key]:
            row = grouped.setdefault(code, {"id": code, "fact": [], "evidence_code": code,
                                            "name": EVIDENCE[code], "reason": [],
                                            "files": [f for f in (files or []) if f["evidence_code"] == code]})
            if FACTS[key][0] not in row["fact"]:
                row["fact"].append(FACTS[key][0])
            if reason not in row["reason"]:
                row["reason"].append(reason)
    if selected_chart_no == OTHER:
        for code, reason in [("E01", "충돌 전후의 진행 모습을 확인"), ("E03", "주변 영상 확보 가능성을 확인"),
                             ("E05", "현장과 차량 파손 위치를 확인"), ("E24", "당사자 경위를 기록"),
                             ("E29", "사고 위치를 특정"), ("E16", "수리 손해 자료를 대조")]:
            grouped[code] = {"id": code, "fact": ["기초 사고 사실"], "evidence_code": code,
                             "name": EVIDENCE[code], "reason": [reason],
                             "files": [f for f in (files or []) if f["evidence_code"] == code]}
    if selected_chart_no and "E16" not in grouped:
        grouped["E16"] = {"id": "E16", "fact": ["사고 후"], "evidence_code": "E16",
                          "name": EVIDENCE["E16"], "reason": ["수리 항목과 금액을 원본과 대조"],
                          "files": [f for f in (files or []) if f["evidence_code"] == "E16"]}
    recommendations = [{**row, "fact": ", ".join(row["fact"]), "reason": "; ".join(row["reason"])}
                       for row in grouped.values()]
    unusual = any(term in text for term in ("회전교차로", "전동킥보드", "개인형 이동장치"))
    status = "비정형 기준 검토" if unusual else "복합 사고 검토" if len(matches) > 1 and "pattern" not in overrides else "정보 부족" if values["pattern"] == "unknown" else "기준 후보 없음" if not active else "추가 확인 필요" if needed else "담당자 검토 필요"
    if selected_chart_no == OTHER:
        status = "담당자 검토 필요"
    elif selected_chart_no:
        selected_candidate = next((c for c in candidates if c["chart_no"] == selected_chart_no), None)
        status = "선택 유형 재검토 필요" if not selected_candidate or selected_candidate["status"] == "비적용 가능" else "조건상 후보 · 담당자 검토" if selected_candidate["status"] == "조건상 후보" else "추가 확인 필요"
    return {"status": status,
            "facts": facts, "candidates": candidates[:3], "questions": questions,
            "selected_chart_no": selected_chart_no,
            "selected_chart": next((option for option in chart_options() if option["chart_no"] == selected_chart_no), None),
            "selection_options": chart_options(), "recommendations": recommendations,
            "extra_files": [file for file in (files or []) if file["evidence_code"] == "E99"],
            "unrecommended_files": [file for file in (files or [])
                                    if file["evidence_code"] not in {row["evidence_code"] for row in recommendations}
                                    and file["evidence_code"] != "E99"],
            "result_summary": official_result(selected_chart_no) if selected else None,
            "source_url": SOURCE, "checked_at": CHECKED,
            "scope_note": "공식 도표 일부만 색인한 시범 기능입니다. 도표 원문과 개정 여부를 확인한 뒤 적용 여부를 판단해 주세요. 추천 자료는 공식 필수 제출 목록이 아닙니다."}
