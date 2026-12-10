"""사고 그림 에이전트: 사고 경위에서 갑·을 차의 진행 방위와 움직임을 사건 자료 인용과 함께 뽑는다.

그림은 그리지 않는다. 그림은 services/scene_layout.py가 기준표 도표 구도와 이 값으로 프로그램이 그린다.
순서: AI(없으면 낱말 규칙) → 형식 검사(Pydantic) → 인용 검증. 근거는 지금은 사고 경위 글만(사진·영상은 키가 생긴 뒤).
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from ..services import analysis_llm
from ..services.quote_check import keep_verified

SOURCE_NAME = "사고 경위(입력)"
HEADINGS = ["북", "북동", "동", "남동", "남", "남서", "서", "북서"]
MOVES = ["직진", "좌회전", "우회전", "진로변경", "후진", "정차", "출차"]

SYSTEM = (
    "사고 경위에서 충돌 직전 갑 차와 을 차의 진행 방위와 움직임을 뽑는다. 글쓴이(나, 제 차)는 갑, 상대 차는 을이다. "
    f"heading은 {', '.join(HEADINGS)}, 미상 중 하나. 글에 방위(북쪽, 남향 등)가 없으면 미상이다. 추측하지 않는다. "
    f"move는 {', '.join(MOVES)}, 미상 중 하나. quote는 그 근거 문장을 그대로 복사한다.\n"
    'JSON: {"vehicles":[{"party":"갑","heading":"북","move":"직진","quote":""}]}'
)


class AiVehicle(BaseModel):
    party: Literal["갑", "을"]
    heading: Literal["북", "북동", "동", "남동", "남", "남서", "서", "북서", "미상"]
    move: Literal["직진", "좌회전", "우회전", "진로변경", "후진", "정차", "출차", "미상"]
    quote: str = Field(min_length=2, max_length=400)


_DIR = re.compile(r"(북동|북서|남동|남서|북|남|동|서)\s*(?:쪽|향|방향|으로)")
_MOVE = [("좌회전", r"좌회전"), ("우회전", r"우회전"), ("진로변경", r"진로\s*변경|차로\s*변경|차선\s*변경|끼어들"),
         ("후진", r"후진"), ("출차", r"출차|빠져나오|나오던"), ("정차", r"정차|멈춰|서\s*있|주차"), ("직진", r"직진")]
_OTHER = re.compile(r"상대|을\s*차|그\s*차|좌회전\s*차량|우회전\s*차량|뒤\s*차|앞\s*차|SUV|트럭|버스|택시")


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?。])\s+|\n+", text) if s.strip()]


def rule_rows(statement):
    """낱말 규칙: 문장마다 방위·움직임 낱말을 찾는다. 상대를 가리키는 낱말이 있으면 을, 없으면 갑."""
    found = {}
    for sentence in _sentences(statement):
        party = "을" if _OTHER.search(sentence) else "갑"
        direction = _DIR.search(sentence)
        move = next((name for name, pattern in _MOVE if re.search(pattern, sentence)), "미상")
        if not direction and move == "미상":
            continue
        row = found.setdefault(party, {"party": party, "heading": "미상", "move": "미상", "quote": sentence})
        if direction and row["heading"] == "미상":
            row["heading"], row["quote"] = direction.group(1), sentence
        if move != "미상" and row["move"] == "미상":
            row["move"] = move
    return list(found.values())


def run(statement):
    """돌려주는 값: {method, note, vehicles, dropped}. vehicles는 갑·을 많아야 하나씩."""
    if not statement or not statement.strip():
        raise ValueError("사고 경위를 먼저 입력해 주세요.")
    try:
        answer = analysis_llm.ask_json(SYSTEM, f"사고 경위:\n{statement}")
        raw, method = answer.get("vehicles", []), "AI"
        note = "AI가 사고 경위에서 차의 방위와 움직임을 뽑았습니다. 그림의 도로 모양과 배치는 기준표 도표 구도를 따릅니다."
    except (analysis_llm.LlmNotConfigured, analysis_llm.LlmError) as error:
        raw, method = rule_rows(statement), "규칙 기반"
        reason = "AI 키가 없어" if isinstance(error, analysis_llm.LlmNotConfigured) else "AI 호출이 실패해"
        note = f"{reason} 방위·움직임 낱말 규칙으로 뽑았습니다. 그림의 도로 모양과 배치는 기준표 도표 구도를 따릅니다."
    valid, dropped = [], 0
    for row in raw if isinstance(raw, list) else []:
        try:
            valid.append(AiVehicle.model_validate(row).model_dump())
        except (ValidationError, ValueError, TypeError):
            dropped += 1
    kept, bad = keep_verified(valid, {SOURCE_NAME: statement})
    dropped += len(bad)
    vehicles, seen = [], set()
    for row in kept:
        if row["party"] in seen:
            continue
        seen.add(row["party"])
        vehicles.append({key: row[key] for key in ("party", "heading", "move", "quote")} | {"doc": SOURCE_NAME})
    return {"method": method, "note": note, "vehicles": vehicles, "dropped": dropped}
