"""A4 과실비율 추정 에이전트: 기준표 기본 비율에 수정요소 후보를 붙여 AI 추정 숫자를 낸다.

2026-12-10 대표님 결정: AI 숫자도 화면에 보여 주고, 기준표 숫자와 나란히 두어 대조한다(12-07 결정과 같음).
순서: AI → 형식 검사(Pydantic) → 수정요소마다 인용 검증 → AI 계산 검사(프로그램이 기본 비율 ± 남은 수정요소를 셈해
      AI 숫자와 같은지 대조). 키가 없으면 AI 숫자를 만들지 않는다(규칙으로 숫자를 지어내지 않는다).
"""

import hashlib
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from ..services import analysis_llm
from ..services.quote_check import keep_verified, norm

SOURCE_NAME = "사고 경위(입력)"

# 이 에이전트만 공통 규칙 2번(과실 판단 금지) 대신 "기준표 범위의 참고 추정"을 쓴다.
RULES = (
    "너는 교통사고 자료를 정리하는 보조 도구다. 다음을 지킨다. "
    "1) 입력 글에 있는 사실만 쓴다. 추측하지 않는다. "
    "2) 손해보험협회 과실비율 인정기준의 기본 비율과 수정요소 범위 안에서 참고 추정만 한다. 최종 판단이 아니다. "
    "3) 근거 문구(quote)는 사고 경위에서 한 글자도 바꾸지 않고 그대로 복사한다. 근거 문장이 없는 수정요소는 넣지 않는다. "
    "4) 정해진 JSON 한 개로만 답한다."
)
SYSTEM = (
    "주어진 도표의 기본 비율(A:B)에서 출발해, 사고 경위에 근거 문장이 있는 수정요소만 적용한 추정 비율을 낸다. "
    "side는 수정요소가 붙는 차(A 또는 B), factor는 인정기준의 수정요소 이름(30자 이내, 예: 현저한 과실, 진로변경 신호불이행), "
    "delta는 그 차의 비율에 더하는 값(5의 배수, -30~30). A에 +10이면 B는 -10이다. a+b는 100이다.\n"
    'JSON: {"a":0,"b":100,"adjustments":[{"side":"B","factor":"","delta":10,"quote":""}]}'
)


class AiAdjustment(BaseModel):
    side: Literal["A", "B"]
    factor: str = Field(min_length=1, max_length=30)
    delta: int = Field(ge=-30, le=30)
    quote: str = Field(min_length=2, max_length=400)

    @model_validator(mode="after")
    def _step(self):
        if self.delta == 0 or self.delta % 5:
            raise ValueError("delta는 0이 아닌 5의 배수")
        return self


class AiRatio(BaseModel):
    a: int = Field(ge=0, le=100)
    b: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _sum(self):
        if self.a + self.b != 100:
            raise ValueError("a+b는 100")
        return self


def recount(base_a, adjustments):
    """기본 비율 A에 수정요소를 더한 A 비율(0~100). B = 100 - A. 프로그램 계산."""
    a = base_a + sum(row["delta"] if row["side"] == "A" else -row["delta"] for row in adjustments)
    return max(0, min(100, a))


def adjustment_id(row):
    return "R-" + hashlib.sha256(f"{row['side']}|{row['factor']}|{norm(row['quote'])}".encode()).hexdigest()[:8]


def run(base, statement):
    """base는 ratio_table.base_ratio()의 "기본 비율" 결과. 돌려주는 값: {method, note, ai, adjustments, dropped, check}."""
    if base.get("status") != "기본 비율":
        raise ValueError("[자료 추천]에서 기준표가 있는 사고 유형(도표)을 먼저 골라 주세요.")
    if not statement or not statement.strip():
        raise ValueError("사고 경위를 먼저 입력해 주세요.")
    user = (f"도표 {base['current_no']} {base['title']} (인정기준 {base['page']}쪽)\n"
            f"A: {base['a_role']} / B: {base['b_role']} / 기본 비율 A{base['a']} : B{base['b']}\n\n사고 경위:\n{statement}")
    try:
        answer = analysis_llm.ask_json(SYSTEM, user, rules=RULES)
    except (analysis_llm.LlmNotConfigured, analysis_llm.LlmError) as error:
        reason = "AI 키가 없어" if isinstance(error, analysis_llm.LlmNotConfigured) else "AI 호출이 실패해"
        return {"method": "없음", "note": f"{reason} AI 추정 숫자를 만들지 않았습니다. 기준표 기본 비율만 보여 줍니다.",
                "ai": None, "adjustments": [], "dropped": 0, "check": None}
    dropped = 0
    try:
        ai = AiRatio.model_validate(answer).model_dump()
    except (ValidationError, ValueError, TypeError):
        ai, dropped = None, 1
    valid = []
    for row in answer.get("adjustments", []) if isinstance(answer.get("adjustments"), list) else []:
        try:
            valid.append(AiAdjustment.model_validate(row).model_dump())
        except (ValidationError, ValueError, TypeError):
            dropped += 1
    kept, bad_quote = keep_verified(valid, {SOURCE_NAME: statement})
    dropped += len(bad_quote)
    rows, seen = [], set()
    for row in kept:
        row["id"] = adjustment_id(row)
        if row["id"] not in seen:
            seen.add(row["id"])
            rows.append(row)
    program_a = recount(base["a"], rows)
    check = None
    if ai:
        same = ai["a"] == program_a
        check = {"program_a": program_a, "program_b": 100 - program_a, "same": same,
                 "text": "AI 계산 검사 결과, AI 숫자가 맞습니다(기본 비율 ± 남은 수정요소)." if same else
                         "AI 계산 검사 결과, AI 숫자가 다릅니다. 사건 자료에 없는 수정요소가 빠졌거나 AI가 계산을 틀렸을 수 있습니다. AI 계산 검사 값을 기준으로 확인해 주세요."}
    note = "AI가 기준표 기본 비율에 수정요소 후보를 붙여 낸 참고 추정입니다. 확정 비율이 아닙니다. 수정요소마다 사건 자료와 대조한 뒤 확인해 주세요."
    return {"method": "AI", "note": note, "ai": ai, "adjustments": rows, "dropped": dropped, "check": check}
