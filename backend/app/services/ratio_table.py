"""[과실비율 추정] 기준표 기본 비율 (분석 담당 파일).

출처: 손해보험협회 「자동차사고 과실비율 인정기준」(2023.6, 230630_자동차사고 과실비율 인정기준_최종.pdf).
숫자는 AI가 만들지 않는다. 아래 표는 2026-12-10에 PDF의 도표 쪽에서 직접 옮겼다. 쪽은 책에 인쇄된 쪽(PDF 쪽 = 인쇄 쪽 + 1).
팀 앱의 도표 번호(chart_analysis.CHARTS) 가운데 245·253·255·252-2는 책의 옛(舊) 번호라 지금 번호를 함께 적는다.
기본 비율만 쓰고 수정요소는 반영하지 않는다(수정요소 후보는 팀 미팅 뒤 AI 단계).
"""

import json
from functools import lru_cache
from pathlib import Path

BOOK = "손해보험협회 「자동차사고 과실비율 인정기준」(2023.6)"
BOOK_FILE = Path(__file__).resolve().parents[1] / "data" / "ratio_book.json"


@lru_cache(maxsize=1)
def book_rows():
    """기준표 전체 표(tools/extract_ratio_book.py가 PDF에서 뽑음). 도표 번호 -> 줄. (가)(나) 경우는 "차12-1(가)" 꼴."""
    return {row["chart"]: row for row in json.loads(BOOK_FILE.read_text(encoding="utf-8"))["rows"]}
NOTICE = "과실비율 인정기준(2023.6) 도표에 따른 참고 추정이며, 법률 판단이나 확정 비율이 아닙니다."

# 팀 앱 도표 번호 -> 기준표 내용
TABLE = {
    "차3-6": {"current": "차3-6", "title": "녹색직진 대 적색좌회전", "page": 198,
              "a": "녹색 직진", "b": "적색 좌회전", "ratio": (0, 100)},
    "차11-2": {"current": "차11-2", "title": "직진 노면표시 차로에서 좌회전 사고(신호 있음)", "page": 252,
               "a": "직진(직진·좌회전 노면표시차로)", "b": "좌회전(직진 노면표시차로)", "ratio": (0, 100)},
    "245": {"current": "차42-1", "title": "차로 주·정차 중 재추돌(2차) 사고(고속도로등 포함)", "page": 355,
            "a": "뒤차(추돌차)", "b": "앞차(사고로 주정차 중)", "ratio": (80, 20)},
    "253": {"current": "차41-1", "title": "양 차량 주행 중 후방 추돌(앞차량 정지 직후 포함)", "page": 351,
            "a": "뒤차(후행) 추돌", "b": "앞차(선행) 직진", "ratio": (100, 0)},
    "255": {"current": "차42-2", "title": "일반 도로 가장자리(갓길 포함) 주·정차", "page": 360,
            "a": "주·정차", "b": "추돌차", "ratio": (0, 100)},
    "차51-1": {"current": "차51-1", "title": "통로주행 대 주차구획 출차", "page": 425,
               "a": "통로주행차", "b": "주차구획에서 출차", "ratio": (30, 70)},
    "252-2": {"current": "차43-3", "title": "좌우 동시 차로 변경(진로 변경) 사고", "page": 377,
              "a": "진로변경", "b": "진로변경", "ratio": (50, 50)},
}


def base_ratio(chart_no, our_side=""):
    """고른 도표의 기본 비율. our_side는 사람이 고른 갑의 자리("A" 또는 "B"). 없으면 A:B로만 보여 준다."""
    if not chart_no:
        return {"status": "도표 미선택", "message": "[자료 추천]에서 사고 유형(도표)을 먼저 골라 주세요."}
    row = TABLE.get(chart_no)
    if row:
        a, b = row["ratio"]
        found = {"current_no": row["current"], "title": row["title"], "page": row["page"], "a_role": row["a"], "b_role": row["b"]}
    else:
        book = book_rows().get(chart_no)
        if not book or book["a"] is None:
            return {"status": "기준표 없음", "chart_no": chart_no,
                    "message": "이 사고 유형은 기준표 기본 비율을 찾지 못했습니다. 담당자가 기준표를 직접 확인해 주세요."}
        a, b = book["a"], book["b"]
        title = book["title"] + (f" — {book['variant']}" if book.get("variant") else "")
        found = {"current_no": chart_no, "title": title, "page": book["page"], "a_role": book["a_role"], "b_role": book["b_role"]}
    result = {"status": "기본 비율", "chart_no": chart_no, **found, "book": BOOK, "a": a, "b": b,
              "our_side": our_side if our_side in ("A", "B") else "", "adjustments": [],
              "adjust_note": "수정요소(현저한 과실, 중대한 과실 등)는 아직 반영하지 않았습니다. 팀 미팅 뒤 AI 후보 → 사람 확인 단계로 만듭니다."}
    if result["our_side"]:
        result["gap"], result["eul"] = (a, b) if our_side == "A" else (b, a)
    return result
