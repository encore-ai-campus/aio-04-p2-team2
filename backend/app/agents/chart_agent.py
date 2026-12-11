"""도표 후보 에이전트: 사고 경위를 읽고 기준표 도표 후보를 세 가지 답(있음 / 준용 / 없음) 중 하나로 낸다.

설계: 팀미팅용_new/DMA_도표후보에이전트_설계_2026-12-10.md (2026-12-10 대표님 결정 "세 가지로 설계").
- 숫자는 쓰지 않는다. 숫자는 사람이 도표를 확인한 뒤 ratio_table이 기준표 표에서 꺼낸다.
- 순서: 프로그램이 기준표 전체 표에서 30건 이내로 좁힘 → AI가 그 안에서 고름 → 형식 검사(Pydantic)
        → 좁힌 목록 밖 번호는 버림 → 인용 검증 → "무엇이 다른가" 판단 낱말 검사.
- 키가 없으면 [자료 추천]에서 고른 도표만 "있음" 후보로 둔다. 규칙으로 도표를 짐작하지 않는다.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from ..services import analysis_llm
from ..services.quote_check import find_source
from ..services.ratio_table import TABLE, book_rows
from ..services.wording_check import find_banned

SOURCE_NAME = "사고 경위(입력)"
MAX_LIST = 30
MAX_CANDIDATES = 3
REASONS = ["단독 사고", "동물 충돌", "도로 시설 문제", "차량 결함 주장", "상대 미상", "그 외"]

SYSTEM = (
    "사고 경위를 읽고 아래 목록에서 기준표 도표 후보를 고른다. 비율 숫자는 쓰지 않는다. "
    "result는 셋 중 하나다. 있음: 목록의 도표가 사고와 맞는다(후보 최대 3개). "
    "준용: 딱 맞는 도표는 없지만 비슷한 도표를 빌려 쓸 수 있다(differs에 무엇이 다른지 60자 이내). "
    f"없음: 차끼리 또는 차와 자전거의 사고가 아니거나 맞는 도표가 없다(reason_kind는 {', '.join(REASONS)} 중 하나). "
    "chart는 목록의 번호를 그대로 쓴다. quote는 사고 경위에서 근거 문장을 그대로 복사한다.\n"
    'JSON: {"result":"있음","candidates":[{"chart":"차43-2","quote":"","differs":""}],"reason_kind":"","quote":""}'
)

# 좁히기에 쓰는 낱말 묶음: (사고 경위에서 찾을 말, 도표 제목·분류·역할에서 찾을 말, 점수).
# 진술서는 "차선을 바꾸다", 기준표는 "진로변경"처럼 같은 일을 다른 말로 쓰므로 묶어서 맞춘다.
CONCEPTS = [
    (r"차선을?\s*바꾸|차로를?\s*바꾸|진로\s*변경|끼어들|(?:차로|차선)로\s*들어", r"진로\s*변경|차로\s*변경|끼어들", 3),
    (r"추돌|뒤를\s*들이받|뒤에서\s*(?:들이받|부딪)", r"추돌", 3),
    (r"유턴", r"유턴", 3),
    (r"좌회전", r"좌회전", 2),
    (r"우회전", r"우회전", 2),
    (r"녹색|황색|적색|신호", r"녹색|황색|적색|신호", 2),
    (r"중앙선", r"중앙선", 2),
    (r"주차장|주차|출차", r"주차|출차", 2),
    (r"문을?\s*열", r"문\s*열림", 3),
    (r"회전\s*교차로", r"회전", 3),
    (r"고속도로|자동차\s*전용", r"고속도로", 2),
    (r"갓길", r"갓길", 1),
    (r"낙하|떨어진|떨어져", r"낙하", 3),
    (r"합류|차로가?\s*줄", r"합류|차로\s*감소", 3),
    (r"앞지르|추월", r"앞지르기|추월", 3),
    (r"일시\s*정지", r"일시정지", 2),
    (r"비보호", r"비보호", 2),
    (r"긴급|구급차|소방차|순찰차", r"긴급", 3),
    (r"횡단보도", r"횡단보도", 2),
    (r"직진", r"직진", 1),
    (r"정차|멈추|멈춰|정지", r"정차|정지", 1),
    (r"선두|앞차|앞에\s*있던", r"선행|앞차", 1),
    (r"뒤따르|뒤차|뒤에서", r"후행|뒤차", 1),
]
BIKE = re.compile(r"자전거|킥보드|개인형\s*이동장치|전동\s*휠|PM\b")


class AiCandidate(BaseModel):
    chart: str = Field(min_length=2, max_length=20)
    quote: str = Field(min_length=2, max_length=400)
    differs: str = Field(default="", max_length=60)


class AiAnswer(BaseModel):
    result: Literal["있음", "준용", "없음"]
    candidates: list[AiCandidate] = Field(default_factory=list, max_length=6)
    reason_kind: str = ""
    quote: str = ""


def current_no(app_chart_no):
    """[자료 추천]의 앱 도표 번호(예: 245)를 기준표 지금 번호(차42-1)로 바꾼다."""
    if app_chart_no in TABLE:
        return TABLE[app_chart_no]["current"]
    return app_chart_no if app_chart_no in book_rows() else ""


def narrow(statement, selected=""):
    """기준표 전체 표에서 사고 경위와 낱말 묶음이 많이 겹치는 도표를 30건 이내로 고른다(프로그램, AI 아님)."""
    rows = list(book_rows().values())
    kind = "자전거" if BIKE.search(statement) else "자동차"
    pool = [r for r in rows if r["kind"] == kind and r["a"] is not None]
    found = [(re.compile(chart_words), weight) for said, chart_words, weight in CONCEPTS if re.search(said, statement)]

    def score(row):
        text = " ".join((row["title"], row["group"], row["a_role"], row["b_role"], row.get("variant", "")))
        return sum(weight for pattern, weight in found if pattern.search(text))

    ranked = sorted(pool, key=lambda r: -score(r))  # sorted는 같은 점수끼리 책 순서를 지킨다
    picked = [r for r in ranked if score(r) > 0][:MAX_LIST] or ranked[:MAX_LIST]
    if selected and selected in book_rows() and all(r["chart"] != selected for r in picked):
        picked = [book_rows()[selected]] + picked[:MAX_LIST - 1]
    return picked, kind


def _line(row):
    variant = f" ({row['variant']})" if row.get("variant") else ""
    return f"{row['chart']} | {row['group']} | {row['title']}{variant} | A {row['a_role']} / B {row['b_role']}"


def _card(row, quote, differs, by):
    return {"chart": row["chart"], "title": row["title"], "variant": row.get("variant", ""), "page": row["page"],
            "group": row["group"], "a_role": row["a_role"], "b_role": row["b_role"],
            "quote": quote, "differs": differs, "by": by}


def run(statement, selected_app_chart=""):
    """돌려주는 값: {method, note, result, candidates, reason_kind, quote, dropped, narrowed, kind}.
    result는 있음/준용/없음, 또는 키가 없을 때 "도표 미선택", 검사에서 다 버렸을 때 "확인 필요"."""
    if not statement or not statement.strip():
        raise ValueError("사고 경위를 먼저 입력해 주세요.")
    selected = current_no(selected_app_chart)
    listed, kind = narrow(statement, selected)
    allowed = {row["chart"]: row for row in listed}
    try:
        raw = analysis_llm.ask_json(SYSTEM, "도표 목록(번호 | 분류 | 제목 | 역할):\n" + "\n".join(_line(r) for r in listed)
                                    + f"\n\n사고 경위:\n{statement}")
    except (analysis_llm.LlmNotConfigured, analysis_llm.LlmError) as error:
        reason = "AI 키가 없어" if isinstance(error, analysis_llm.LlmNotConfigured) else "AI 호출이 실패해"
        if selected:
            card = _card(book_rows()[selected], "", "", "[자료 추천]에서 고른 도표")
            return {"method": "규칙 기반", "result": "있음", "candidates": [card], "reason_kind": "", "quote": "", "dropped": 0,
                    "narrowed": len(listed), "kind": kind,
                    "note": f"{reason} [자료 추천]에서 고른 도표를 후보로 두었습니다. 규칙으로 도표를 짐작하지 않습니다."}
        return {"method": "규칙 기반", "result": "도표 미선택", "candidates": [], "reason_kind": "", "quote": "", "dropped": 0,
                "narrowed": len(listed), "kind": kind,
                "note": f"{reason} 도표 후보를 만들지 않았습니다. [자료 추천]에서 사고 유형을 골라 주세요."}

    sources = {SOURCE_NAME: statement}
    try:
        answer = AiAnswer.model_validate(raw)
    except (ValidationError, ValueError, TypeError):
        return {"method": "AI", "result": "확인 필요", "candidates": [], "reason_kind": "", "quote": "", "dropped": 1,
                "narrowed": len(listed), "kind": kind, "note": "AI 답의 형식이 맞지 않아 버렸습니다. 담당자가 기준표를 직접 확인해 주세요."}
    dropped, cards = 0, []
    if answer.result in ("있음", "준용"):
        for cand in answer.candidates:
            row = allowed.get(cand.chart.strip())
            differs = cand.differs.strip() if answer.result == "준용" else ""
            if (not row or not find_source(cand.quote, sources) or (answer.result == "준용" and not differs)
                    or find_banned(differs) or any(c["chart"] == row["chart"] for c in cards)):
                dropped += 1
                continue
            cards.append(_card(row, cand.quote, differs, "AI"))
        cards = cards[:MAX_CANDIDATES]
        result = answer.result if cards else "확인 필요"
        reason_kind, quote = "", ""
    else:
        ok = answer.reason_kind in REASONS and find_source(answer.quote, sources)
        result, reason_kind, quote = ("없음", answer.reason_kind, answer.quote) if ok else ("확인 필요", "", "")
        dropped += 0 if ok else 1
    note = {"있음": "AI가 사고 경위와 맞는 기준표 도표 후보를 골랐습니다. 사건 자료와 대조한 뒤 도표를 확인해 주세요.",
            "준용": "딱 맞는 도표가 없어 AI가 비슷한 도표를 빌려 쓰는(준용) 후보를 골랐습니다. 무엇이 다른지 보고 확인해 주세요.",
            "없음": "AI는 기준표에 맞는 도표가 없다고 보았습니다. 비율 숫자를 만들지 않고 담당자 검토로 넘깁니다.",
            "확인 필요": "AI 답이 검사(목록 밖 번호, 사건 자료에 없는 인용, 판단 낱말)에서 모두 걸러졌습니다. 담당자가 기준표를 직접 확인해 주세요."}[result]
    return {"method": "AI", "result": result, "candidates": cards, "reason_kind": reason_kind, "quote": quote,
            "dropped": dropped, "narrowed": len(listed), "kind": kind, "note": note}
