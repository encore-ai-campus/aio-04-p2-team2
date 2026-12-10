"""[분석 결과] 탭의 AI 호출 (분석 담당 파일).

llm.py(사고 유형 추천, 견적서 읽기)는 다른 담당이 쓰므로 고치지 않고, 모델 이름과 오류 종류만 같이 쓴다.
- 키는 환경변수 LLM_API_KEY로만 읽는다. 키 값은 오류 글·로그·화면에 넣지 않는다.
- AI는 정리·결과만 한다. 계산은 calc.py, 인용 확인은 quote_check.py, 판단 낱말 검사는 wording_check.py.
"""

import json
import os

import httpx

from .llm import MODEL, OPENAI_BASE, LlmError, LlmNotConfigured
from . import fake_ai

__all__ = ["ask_json", "LlmError", "LlmNotConfigured", "COMMON_RULES"]

# 모든 분석 에이전트의 시스템 지시 앞에 붙이는 공통 규칙
COMMON_RULES = (
    "너는 교통사고 자료를 정리하는 보조 도구다. 다음을 지킨다. "
    "1) 입력 글에 있는 사실만 쓴다. 추측하지 않는다. "
    "2) 원인·책임·과실을 판단하지 않는다. "
    "3) 날짜 간격·금액 합계 같은 계산을 하지 않는다. "
    "4) 근거 문구(quote)는 입력 글에서 한 글자도 바꾸지 않고 그대로 복사한다. "
    "5) 정해진 JSON 한 개로만 답한다."
)


def ask_json(system, user, timeout=60, rules=COMMON_RULES):
    """OpenAI에 한 번 묻고 JSON(dict)을 돌려준다. rules는 시스템 지시 앞에 붙는 규칙(기본은 공통 규칙).

    키가 없으면 LlmNotConfigured, 연결·상태 코드·JSON 형식 문제는 LlmError.
    """
    if fake_ai.on():  # 시험 서버의 가짜 AI 모드: 미리 써 둔 답을 돌려준다. 키를 쓰지 않는다.
        return fake_ai.answer(system, user)
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise LlmNotConfigured("LLM_API_KEY가 없습니다.")
    try:
        response = httpx.post(f"{OPENAI_BASE}/chat/completions",
                              headers={"Authorization": f"Bearer {key}"},
                              json={"model": MODEL, "temperature": 0,
                                    "response_format": {"type": "json_object"},
                                    "messages": [{"role": "system", "content": rules +"\n" + system},
                                                 {"role": "user", "content": user}]},
                              timeout=timeout)
    except httpx.HTTPError as error:
        raise LlmError(f"OpenAI에 연결하지 못했습니다: {type(error).__name__}") from error
    if response.status_code != 200:
        raise LlmError(f"OpenAI 호출 실패(상태 코드 {response.status_code})")
    try:
        answer = json.loads(response.json()["choices"][0]["message"]["content"])
    except (KeyError, IndexError, ValueError, TypeError) as error:
        raise LlmError("AI 답을 읽지 못했습니다") from error
    if not isinstance(answer, dict):
        raise LlmError("AI 답 형식이 올바르지 않습니다")
    return answer
