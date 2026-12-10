"""A3 근인 후보 에이전트: 사고 경위 문장을 4가지 가지(사고 전·사고 직전·충돌·사고 후)로 나눠 [근인맵] 결과를 만든다.

순서: AI(없으면 기존 낱말 규칙) → 형식 검사(Pydantic) → 인용 검증 → 금지어 검사
      → 증빙 번호는 정해진 목록(types_data.EVIDENCE) 안의 것만 → 올린 파일과 연결 → 문장 순서로 정렬.
원인·책임은 판단하지 않는다. 가지는 "언제 있었던 일인가"로만 나눈다.
"""

import hashlib
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from ..data.types_data import EVIDENCE
from ..services import analysis_llm
from ..services.causemap_analysis import build_nodes
from ..services.quote_check import keep_verified, norm
from ..services.wording_check import keep_clean

BRANCHES = ["사고 전", "사고 직전", "충돌", "사고 후"]
KEY = {"사고 전": "BEF", "사고 직전": "ACT", "충돌": "HIT", "사고 후": "LOSS"}
SOURCE_NAME = "사고 경위"
MAX_NODES = 16

SYSTEM = (
    "사고 경위 글의 문장을 시간 단계로 나눈다. 가지는 넷 중 하나: "
    "사고 전(그때의 상황: 장소·신호·차로·정차), 사고 직전(부딪히기 바로 앞 각 차의 움직임: 직진·좌회전·차로 변경·급제동), "
    "충돌(차와 차가 닿은 순간), 사고 후(파손·부상·수리·사진·신고 등 사고 뒤의 일). 원인이나 책임을 판단하지 않는다. "
    "label은 그 문장의 사실을 25자 이내 명사형으로 줄인다(예: 갑 차 교차로 직진). "
    "quote는 사고 경위에서 그 문장을 그대로 복사한다. "
    "evidence는 그 사실을 확인할 수 있는 자료 번호를 아래 목록에서만 최대 3개 고른다.\n"
    'JSON: {"nodes":[{"branch":"","label":"","quote":"","evidence":["E01"]}]}. 최대 16개.\n자료 번호 목록:\n'
    + "\n".join(f"{code} {name}" for code, name in EVIDENCE.items())
)


class AiNode(BaseModel):
    """AI 답 한 줄의 규칙표. 어긋나면 그 줄만 버린다."""
    branch: Literal["사고 전", "사고 직전", "충돌", "사고 후"]
    label: str = Field(min_length=1, max_length=40)
    quote: str = Field(min_length=2, max_length=400)
    evidence: list[str] = Field(default_factory=list, max_length=5)


def _evidence_rows(codes, files):
    """증빙 번호를 올린 파일과 잇는다. 목록 밖 번호는 버린다."""
    rows = []
    for code in dict.fromkeys(codes):
        if code not in EVIDENCE:
            continue
        linked = [f for f in files if f["evidence_code"] == code]
        if linked:
            rows += [{"no": code, "name": f["title"] or f["name"], "status": "업로드 · 내용 대조 전", "file_id": f["id"]} for f in linked]
        else:
            rows.append({"no": code, "name": EVIDENCE[code], "status": "확인 필요"})
    return rows


def _node(branch, label, quote, codes, files, time, statement):
    node_id = "AI-" + KEY[branch] + "-" + hashlib.sha256(f"{branch}|{norm(quote)}".encode()).hexdigest()[:8]
    return {"id": node_id, "branch": branch, "label": label, "time": time, "said_by": "사용자 입력",
            "sources": [{"doc": SOURCE_NAME, "quote": quote, "ok": True}],
            "evidence": _evidence_rows(codes, files), "tl_no": None, "order": "문장 순서", "none_note": "",
            "_pos": norm(statement).find(norm(quote))}


def _rule_rows(statement, accident_date, statement_time, files):
    """기존 낱말 규칙(causemap_analysis.build_nodes)을 같은 모양으로 바꾼다."""
    rows = []
    for node in build_nodes(statement, accident_date, statement_time, files):
        if node["said_by"] != "사용자 입력":
            continue  # 견적 확인값 노드는 기존 근인맵에 그대로 있다
        rows.append({"branch": node["branch"], "label": node["label"][:40], "quote": node["sources"][0]["quote"],
                     "evidence": [row["no"] for row in node["evidence"]]})
    return rows


def run(statement, accident_date, statement_time, files):
    """결과를 만든다. 돌려주는 값: {method, note, nodes, dropped}."""
    if not statement or not statement.strip():
        raise ValueError("사고 경위를 먼저 입력해 주세요.")
    sources = {SOURCE_NAME: statement}
    try:
        answer = analysis_llm.ask_json(SYSTEM, f"사고 경위:\n{statement}")
        raw, method = answer.get("nodes", []), "AI"
        note = "AI가 사고 경위 문장을 시간 단계로 나눴습니다. 원인이나 책임 판단이 아닙니다. 사건 자료와 대조한 뒤 확인해 주세요."
    except (analysis_llm.LlmNotConfigured, analysis_llm.LlmError) as error:
        raw, method = _rule_rows(statement, accident_date, statement_time, files), "규칙 기반"
        reason = "AI 키가 없어" if isinstance(error, analysis_llm.LlmNotConfigured) else "AI 호출이 실패해"
        note = f"{reason} 낱말 규칙으로 나눴습니다(기존 사고 경위 맵과 같은 방식). 사건 자료와 대조한 뒤 확인해 주세요."
    valid, dropped = [], 0
    for row in raw if isinstance(raw, list) else []:
        try:
            valid.append(AiNode.model_validate(row).model_dump())
        except (ValidationError, ValueError, TypeError):
            dropped += 1
    verified, bad_quote = keep_verified(valid, sources)
    # 규칙 기반의 label은 사용자 문장 그대로라 금지어 검사를 하지 않는다. AI가 쓴 label만 검사한다.
    clean, bad_word = keep_clean(verified, ["label"]) if method == "AI" else (verified, [])
    dropped += len(bad_quote) + len(bad_word)
    time = f"{accident_date} {statement_time}" if statement_time else "시각 미상"
    nodes, seen = [], set()
    for row in clean:
        node = _node(row["branch"], row["label"].strip(), row["quote"], row["evidence"], files, time, statement)
        if node["id"] in seen:
            continue
        seen.add(node["id"])
        nodes.append(node)
    nodes.sort(key=lambda n: (n["_pos"], BRANCHES.index(n["branch"])))
    for node in nodes:
        node.pop("_pos")
    return {"method": method, "note": note, "nodes": nodes[:MAX_NODES], "dropped": dropped}
