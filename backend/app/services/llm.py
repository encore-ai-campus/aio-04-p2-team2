"""외부 LLM(OpenAI) 호출 자리.
AI는 정리·초안만 하고, 날짜와 금액 계산은 calc.py가 한다.
키는 환경변수 LLM_API_KEY로만 읽고 코드·문서·화면·로그에 쓰지 않는다.
지금 단계: 키가 통하는지만 확인한다(check_key). 사건 자료는 보내지 않는다."""
import os, json, re
import httpx

OPENAI_BASE = "https://api.openai.com/v1"

MODEL = os.getenv("LLM_MODEL", "gpt-4.1-mini")
KINDS = ["날짜", "시각", "금액", "장소", "말한 사람"]

class LlmNotConfigured(Exception):
    pass

class LlmError(Exception):
    pass

def check_key() -> dict:
    """키 시험. 모델 목록 요청 1번(사건 자료 없음). 키 값은 돌려주지 않는다."""
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise LlmNotConfigured("LLM_API_KEY가 없습니다.")
    try:
        r = httpx.get(f"{OPENAI_BASE}/models", headers={"Authorization": f"Bearer {key}"}, timeout=15)
    except httpx.HTTPError as e:
        return {"ok": False, "status": None, "message": f"OpenAI에 연결하지 못했습니다: {type(e).__name__}"}
    if r.status_code != 200:
        return {"ok": False, "status": r.status_code, "message": "OpenAI가 키를 받아들이지 않았습니다(상태 코드만 표시)."}
    ids = sorted(m.get("id", "") for m in r.json().get("data", []))
    return {"ok": True, "status": 200, "model_count": len(ids), "sample": ids[:15]}

def _norm(t: str) -> str:
    return re.sub(r"\s+", "", t)

def read_document(text: str) -> dict:
    """A1 자료 읽기. 글 자료에서 날짜·시각·금액·장소·말한 사람을 뽑는다.
    원문 인용이 없거나 원문에 없는 항목은 서버가 버린다. 계산·판단은 시키지 않는다."""
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise LlmNotConfigured("LLM_API_KEY가 없습니다.")
    system = (
        "너는 분쟁 자료를 정리하는 도우미다. 주어진 글에 적힌 것만 뽑는다. 글에 없는 내용은 쓰지 않는다. "
        "계산하지 않는다. 누구의 잘못인지, 이길지 질지 판단하지 않는다. "
        "항목 종류는 날짜, 시각, 금액, 장소, 말한 사람 다섯 가지뿐이다. "
        '반드시 JSON 한 개로만 답한다: {"items":[{"kind":"날짜|시각|금액|장소|말한 사람","value":"뽑은 값","quote":"글에서 그대로 복사한 원문"}]}. '
        "quote는 글에 있는 문장 조각을 한 글자도 바꾸지 말고 그대로 복사한다."
    )
    try:
        r = httpx.post(f"{OPENAI_BASE}/chat/completions",
                       headers={"Authorization": f"Bearer {key}"},
                       json={"model": MODEL, "response_format": {"type": "json_object"},
                             "messages": [{"role": "system", "content": system},
                                          {"role": "user", "content": text}]},
                       timeout=60)
    except httpx.HTTPError as e:
        raise LlmError(f"OpenAI에 연결하지 못했습니다: {type(e).__name__}")
    if r.status_code != 200:
        raise LlmError(f"OpenAI 호출 실패(상태 코드 {r.status_code})")
    try:
        raw = json.loads(r.json()["choices"][0]["message"]["content"]).get("items", [])
    except (KeyError, ValueError, TypeError):
        raise LlmError("AI 답을 읽지 못했습니다.")
    src = _norm(text)
    ok, rejected = [], 0
    for it in raw:
        kind, value, quote = (it.get("kind") or ""), (it.get("value") or ""), (it.get("quote") or "")
        if kind in KINDS and value and quote and _norm(quote) in src:
            ok.append({"kind": kind, "value": value, "quote": quote})
        else:
            rejected += 1
    return {"items": ok, "rejected": rejected, "model": MODEL}


def propose_types(text: str, types: list) -> dict:
    """A2 유형 제안. 글 자료를 읽고 사고 유형 후보를 최대 3개 제안한다(순서일 뿐 점수·확률 아님).
    후보마다 글에서 그대로 복사한 원문 인용을 요구한다. 유형 번호가 목록에 없거나 인용이 원문에 없으면 서버가 버린다.
    누구의 잘못인지, 결과가 어떻게 될지는 판단하지 않는다. 확정은 사람이 한다."""
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise LlmNotConfigured("LLM_API_KEY가 없습니다.")
    listing = "\n".join(f"{t[0]} {t[1]} (다툼의 중심: {t[2]})" for t in types)
    system = (
        "너는 분쟁 자료를 정리하는 도우미다. 아래 사고 유형 목록 중에서, 주어진 글의 내용과 맞아 보이는 유형 후보를 최대 3개 고른다. "
        "목록에 없는 유형은 쓰지 않는다. 누구의 잘못인지, 이길지 질지, 과실 비율은 판단하지 않는다. 글에 없는 사실은 쓰지 않는다. "
        '반드시 JSON 한 개로만 답한다: {"candidates":[{"type_id":"목록의 유형 번호","reason":"글의 어떤 내용 때문에 이 유형 후보인지 한 문장. 글쓴이의 주장은 사실처럼 단정하지 말고 글에는 ~라고 적혀 있다 형태로만 쓴다. 누가 잘못했는지는 쓰지 않는다","quote":"글에서 그대로 복사한 원문"}]}. '
        "quote는 글에 있는 문장 조각을 한 글자도 바꾸지 말고 그대로 복사한다. 가장 맞아 보이는 것부터 순서대로 적는다.\n\n사고 유형 목록:\n" + listing
    )
    try:
        r = httpx.post(f"{OPENAI_BASE}/chat/completions",
                       headers={"Authorization": f"Bearer {key}"},
                       json={"model": MODEL, "response_format": {"type": "json_object"},
                             "messages": [{"role": "system", "content": system},
                                          {"role": "user", "content": text}]},
                       timeout=60)
    except httpx.HTTPError as e:
        raise LlmError(f"OpenAI에 연결하지 못했습니다: {type(e).__name__}")
    if r.status_code != 200:
        raise LlmError(f"OpenAI 호출 실패(상태 코드 {r.status_code})")
    try:
        raw = json.loads(r.json()["choices"][0]["message"]["content"]).get("candidates", [])
    except (KeyError, ValueError, TypeError):
        raise LlmError("AI 답을 읽지 못했습니다.")
    names = {t[0]: t[1] for t in types}
    src = _norm(text)
    ok, rejected, seen, rejected_items = [], 0, set(), []
    for it in raw:
        tid, reason, quote = (it.get("type_id") or ""), (it.get("reason") or ""), (it.get("quote") or "")
        why = None
        if tid not in names:
            why = "유형 번호가 목록에 없음"
        elif tid in seen:
            why = "같은 유형이 두 번 나옴"
        elif not reason or not quote:
            why = "이유 또는 원문 인용이 비어 있음"
        elif _norm(quote) not in src:
            why = "원문 인용이 자료 글에 그대로 없음"
        elif len(ok) >= 3:
            why = "후보가 3개를 넘음"
        if why is None:
            seen.add(tid)
            ok.append({"type_id": tid, "type_name": names[tid], "reason": reason, "quote": quote})
        else:
            rejected += 1
            rejected_items.append({"type_id": tid, "why": why, "quote": quote})
    return {"candidates": ok, "rejected": rejected, "rejected_items": rejected_items, "model": MODEL}


def propose_charts(text: str, candidates: list) -> dict:
    """Suggest only prefiltered chart numbers, with an exact quote from the incident text."""
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise LlmNotConfigured("LLM_API_KEY가 없습니다.")
    allowed = {row["chart_no"]: row for row in candidates if row["status"] != "비적용 가능"}
    if not allowed:
        return {"suggestions": [], "model": MODEL}
    listing = "\n".join(f"{no} {row['name']} (조건 상태: {row['status']})" for no, row in allowed.items())
    system = (
        "교통사고 설명에서 아래 구조화된 도표 후보만 검토한다. 적용 조건이 미상인 도표는 확정하지 않는다. "
        "글에 없는 사실, 과실비율, 책임 판단은 만들지 않는다. 근거 문구는 입력 글에서 그대로 복사한다. "
        'JSON 한 개로 답한다: {"suggestions":[{"chart_no":"도표 번호","reason":"한 문장 이유",'
        '"quote":"입력 글의 그대로인 문구"}]}. 적합한 후보가 없으면 빈 배열로 답한다. 최대 3개.\n후보:\n' + listing
    )
    try:
        response = httpx.post(f"{OPENAI_BASE}/chat/completions",
                              headers={"Authorization": f"Bearer {key}"},
                              json={"model": MODEL, "response_format": {"type": "json_object"},
                                    "messages": [{"role": "system", "content": system},
                                                 {"role": "user", "content": text}]}, timeout=60)
    except httpx.HTTPError as error:
        raise LlmError(f"OpenAI에 연결하지 못했습니다: {type(error).__name__}") from error
    if response.status_code != 200:
        raise LlmError(f"OpenAI 호출 실패(상태 코드 {response.status_code})")
    try:
        rows = json.loads(response.json()["choices"][0]["message"]["content"])["suggestions"]
    except (KeyError, ValueError, TypeError) as error:
        raise LlmError("AI 답을 읽지 못했습니다") from error
    if not isinstance(rows, list):
        raise LlmError("AI 답 형식이 올바르지 않습니다")
    suggestions, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        no, reason, quote = row.get("chart_no"), row.get("reason"), row.get("quote")
        if no in allowed and no not in seen and isinstance(reason, str) and reason.strip() and isinstance(quote, str) and quote.strip() and _norm(quote) in _norm(text):
            suggestions.append({"chart_no": no, "name": allowed[no]["name"], "status": allowed[no]["status"],
                                "reason": reason.strip(), "quote": quote.strip()})
            seen.add(no)
        if len(suggestions) == 3:
            break
    return {"suggestions": suggestions, "model": MODEL}


def propose_ratio(text: str, table: dict) -> dict:
    """A7 추정 비율 제시. 글 자료와 기준표 항목을 보고 AI가 비율 숫자 하나를 제시한다(대표님 결정 2026-12-07).
    서버가 검사한다: 유형 번호가 표에 있고, 사실 인용이 원문에 있고, 두 숫자가 0~100이며 합이 100이어야 한다.
    AI가 낸 숫자가 기준표 값과 다르면 버리지 않고 '기준표와 다름'으로 표시한다. 계산·승패 예측은 시키지 않는다."""
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise LlmNotConfigured("LLM_API_KEY가 없습니다.")
    listing = "\n".join(
        f"{no} | {t['situation']} | A={t['a']} 과실 {t['ratio_a']}, B={t['b']} 과실 {t['ratio_b']} | 인정기준 인쇄 쪽 {t['page']}"
        for no, t in table.items())
    system = (
        "너는 분쟁 자료를 정리하는 도우미다. 아래 기준표 항목 중에서 주어진 글의 사고에 맞는 항목 하나를 골라, 그 항목의 과실비율 숫자를 제시한다. "
        "기준표에 없는 항목은 쓰지 않는다. 글에 없는 사실은 쓰지 않는다. 사건의 결과(승패, 합의금)는 예측하지 않는다. 계산하지 않는다. "
        "글쓴이의 주장은 사실처럼 단정하지 말고 글에는 ~라고 적혀 있다 형태로만 쓴다. "
        '반드시 JSON 한 개로만 답한다: {"type_no":"기준표의 유형 번호","gap_is":"a 또는 b (글을 쓴 갑이 기준표의 A에 해당하면 a, B에 해당하면 b)",'
        '"ratio_a":A의 과실 숫자,"ratio_b":B의 과실 숫자,"reason":"이 항목을 고른 이유 한 문장","fact_quote":"글에서 그대로 복사한 원문"}. '
        "fact_quote는 글에 있는 문장 조각을 한 글자도 바꾸지 말고 그대로 복사한다.\n\n기준표:\n" + listing
    )
    try:
        r = httpx.post(f"{OPENAI_BASE}/chat/completions",
                       headers={"Authorization": f"Bearer {key}"},
                       json={"model": MODEL, "response_format": {"type": "json_object"},
                             "messages": [{"role": "system", "content": system},
                                          {"role": "user", "content": text}]},
                       timeout=60)
    except httpx.HTTPError as e:
        raise LlmError(f"OpenAI에 연결하지 못했습니다: {type(e).__name__}")
    if r.status_code != 200:
        raise LlmError(f"OpenAI 호출 실패(상태 코드 {r.status_code})")
    try:
        it = json.loads(r.json()["choices"][0]["message"]["content"])
    except (KeyError, ValueError, TypeError):
        raise LlmError("AI 답을 읽지 못했습니다.")
    no, gap_is = (it.get("type_no") or ""), (it.get("gap_is") or "").lower()
    reason, quote = (it.get("reason") or ""), (it.get("fact_quote") or "")
    try:
        ra, rb = int(it.get("ratio_a")), int(it.get("ratio_b"))
    except (TypeError, ValueError):
        ra = rb = None
    why = None
    if no not in table:
        why = "유형 번호가 기준표에 없음"
    elif gap_is not in ("a", "b"):
        why = "갑이 A인지 B인지 답이 없음"
    elif ra is None or not (0 <= ra <= 100 and 0 <= rb <= 100 and ra + rb == 100):
        why = "비율 숫자가 0~100이 아니거나 합이 100이 아님"
    elif not reason or not quote:
        why = "이유 또는 원문 인용이 비어 있음"
    elif _norm(quote) not in _norm(text):
        why = "원문 인용이 자료 글에 그대로 없음"
    if why:
        return {"candidate": None, "why": why, "model": MODEL, "raw_quote": quote}
    t = table[no]
    gap, eul = (ra, rb) if gap_is == "a" else (rb, ra)
    same = (ra == t["ratio_a"] and rb == t["ratio_b"])
    return {"candidate": {"type_no": no, "situation": t["situation"], "gap": gap, "eul": eul, "gap_is": gap_is,
                           "reason": reason, "quote": quote, "page": t["page"], "matches_table": same},
            "why": None, "model": MODEL}
