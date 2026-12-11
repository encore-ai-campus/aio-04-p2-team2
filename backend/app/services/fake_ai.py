"""가짜 AI 모드 (분석 담당 파일). API 키가 생기기 전에 AI 화면을 시험·시연하려고 둔다.

- 켜는 법: 서버를 켤 때 환경변수 DMA_FAKE_AI=1. 시험 서버에서만 켠다. 꺼져 있으면 이 파일은 쓰이지 않는다.
- 하는 일: 실제 AI를 부르지 않고, data/fake_ai_answers.json에 미리 써 둔 답을 돌려준다.
  답 뒤의 검사(형식, 인용 검증, 금지어, 대조)는 실제 AI 답과 똑같이 돈다.
- 미리 써 둔 답은 가상 사건 4건(가상-001, 교통-02, 교통-03, 교통-01 팀 샘플)뿐이다. 사고 경위 글의 고유 문구로 사건을 알아본다.
  다른 사건이면 LlmError를 내서 각 에이전트가 규칙 기반으로 넘어간다.
- 자료가 바뀌면 답도 바뀌게 하는 시험 장치(when_added): 질문 글에 정해 둔 문구(예: 올린 견적서의 "견적일: 2026-11-19")가
  있으면 미리 써 둔 줄을 더한다. 실제 사건에서 [다시 만들기] 뒤 결과가 달라지는 경우를 시험하려는 것이다.
- 답에는 일부러 틀린 줄도 넣어 두었다(사건 자료에 없는 인용, 판단 낱말, 계산이 틀린 숫자). 검사가 버리는 모습을 보여 주려는 것이다.
"""

import copy
import json
import os
from pathlib import Path

from .llm import LlmError

ANSWERS = Path(__file__).resolve().parents[1] / "data" / "fake_ai_answers.json"

# 에이전트 시스템 지시에만 있는 문구로 어느 에이전트의 질문인지 알아본다.
AGENTS = [("timeband", "날짜나 시각이 글로 적힌"), ("causemap", "시간 단계로 나눈다"),
          ("scene", "진행 방위와 움직임"), ("ratio", "추정 비율을 낸다"),
          ("chart", "기준표 도표 후보를 고른다")]


def on():
    return os.getenv("DMA_FAKE_AI") == "1"


def load():
    return json.loads(ANSWERS.read_text(encoding="utf-8"))


def answer(system, user):
    data = load()
    agent = next((name for name, mark in AGENTS if mark in system), None)
    case = next((c for c in data["cases"] if c["mark"] in user), None)
    if not agent or not case or agent not in case["answers"]:
        raise LlmError("가짜 AI 모드: 이 사건에는 미리 써 둔 답이 없습니다")
    result = copy.deepcopy(case["answers"][agent])
    for extra in case.get("when_added", []):
        if extra["contains"] in user:
            for key, rows in extra["add"].get(agent, {}).items():
                result[key] = result.get(key, []) + rows
    return result
