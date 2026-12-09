"""저장된 결과. AI(OpenAI)를 부를 수 없을 때(키 없음, 연결 실패, 호출 실패) 화면이 비지 않도록 미리 만든 결과를 돌려준다.
AI가 한 것이 아니라 사건 자료(demo_data.py)에서 프로그램이 만든 시연용 결과이며, 화면에 "저장된 결과"로 표시한다.
날짜·금액은 자료에 적힌 글자를 그대로 옮기고, 계산하지 않는다."""
import re
from ..data.types_data import TYPES
from ..data.ratio_data import RATIO_TABLE, find_ratio

TAG = "저장된 결과입니다. AI가 방금 한 것이 아니라 미리 만들어 둔 시연용 결과입니다. "

def _find(text, pat):
    m = re.search(pat, text)
    return m.group(0) if m else None

def read_items(c, doc_no):
    """A1 자료 읽기 대체. 자료 글에서 정해진 모양의 글자만 그대로 옮긴다."""
    text = c["doc_texts"][doc_no]
    items = []
    def add(kind, value, quote=None):
        if value and (quote or value) in text:
            items.append({"kind": kind, "value": value, "quote": quote or value})
    if doc_no == "01":
        add("날짜", _find(text, r"\d{4}년 \d{1,2}월 \d{1,2}일"))
        add("시각", _find(text, r"(오전|오후) \d{1,2}시 \d{1,2}분경"))
        add("장소", c["saved"]["place_quote"])
        add("말한 사람", "갑(가상 운전자)", "작성자: 갑(가상 운전자)")
    elif doc_no == "03":
        add("날짜", _find(text, r"\d{4}-\d{2}-\d{2}"), _find(text, r"견적일: \d{4}-\d{2}-\d{2}"))
        for m in re.finditer(r"^(?!합계).*? [\d,]+원$", text, re.M):
            add("금액", _find(m.group(0), r"[\d,]+원"), m.group(0))
        add("금액", _find(text, r"[\d,]+원\Z"), _find(text, r"합계 [\d,]+원"))
    return items

def type_candidates(c):
    """A2 유형 제안 대체. 사건에 정해 둔 유형 하나를 후보로 보여 준다."""
    tid = c["default_type"]
    name = next(t[1] for t in TYPES if t[0] == tid)
    q = c["saved"]["type_quote"]
    return [{"type_id": tid, "type_name": name, "quote": q,
             "reason": f"자료에 \"{q}\"라고 적혀 있어 이 유형의 후보입니다. 확정은 사람이 합니다."}]

def ratio_candidate(c, case_id, doc_label):
    """A7 추정 비율 대체. 사건에 배정한 기준표 유형의 기본 비율을 그대로 보여 준다."""
    r = find_ratio(case_id)
    t = RATIO_TABLE[r["type_no"]]
    q = c["saved"]["ratio_quote"]
    return {"type_no": r["type_no"], "situation": t["situation"], "gap": r["gap"], "eul": r["eul"],
            "gap_is": c["ratio_type"]["gap_is"], "page": t["page"], "quote": q,
            "reason": f"자료에 \"{q}\"라고 적혀 있어 기준표 {r['type_no']}의 상황과 맞아 보입니다.",
            "matches_table": True, "same_as_lookup": True}
