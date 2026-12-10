"""Build source-quoted, reviewable event nodes without inferring liability."""

import hashlib
import re


KEYWORDS = {
    "사고 전": ("신호", "정차", "주차", "대기", "교차로", "차로"),
    "직접 행위": ("직진", "좌회전", "우회전", "진로변경", "차로 변경", "출차", "후진", "주행"),
    "충돌": ("충돌", "접촉", "추돌", "들이받", "부딪"),
    "사고 후 손해": ("파손", "손상", "수리", "부상", "다쳤"),
}

EVIDENCE_CODES = {
    "사고 전": {"E01", "E03", "E05", "E06", "E22"},
    "직접 행위": {"E01", "E03", "E05", "E24"},
    "충돌": {"E01", "E03", "E05", "E24"},
    "사고 후 손해": {"E05", "E16", "E18"},
}


def build_nodes(statement, accident_date, statement_time, files, estimate=None, reviews=None):
    reviews = reviews or {}
    sentences = [part.strip() for part in re.split(r"(?<=[.!?。])\s*|[\n;]+", statement) if part.strip()]
    counters = {branch: 0 for branch in KEYWORDS}
    nodes = []
    for quote in sentences[:12]:
        branches = [branch for branch, terms in KEYWORDS.items() if any(term in quote for term in terms)]
        if not branches:
            branches = ["직접 행위"]
        for branch in branches:
            if len(nodes) >= 24:
                break
            counters[branch] += 1
            key = {"사고 전": "BEF", "직접 행위": "ACT", "충돌": "HIT", "사고 후 손해": "LOSS"}[branch]
            linked = [f for f in files if f["evidence_code"] in EVIDENCE_CODES[branch]]
            evidence = [{"no": f["evidence_code"], "name": f["title"] or f["name"],
                         "status": "업로드 · 내용 대조 전", "file_id": f["id"]} for f in linked]
            if branch == "직접 행위" and not any(f["evidence_code"] == "E24" for f in linked):
                evidence.append({"no": "E24", "name": "사고 경위 원본", "status": "확인 필요"})
            fingerprint = hashlib.sha256((quote + "|" + "|".join(sorted(f["sha256"] for f in linked))).encode()).hexdigest()
            node_id = f"N-{key}-{counters[branch]}"
            nodes.append({"id": node_id, "branch": branch, "label": quote,
                          "time": f"{accident_date} {statement_time}" if statement_time else "시각 미상",
                          "said_by": "사용자 입력", "sources": [{"doc": "사고 경위", "quote": quote, "ok": True}],
                          "evidence": evidence,
                          "state": "사용자 확인" if reviews.get(node_id) == fingerprint else "미확정",
                          "fingerprint": fingerprint, "tl_no": None, "order": "문장 순서", "none_note": ""})
    if estimate:
        counters["사고 후 손해"] += 1
        file = next((f for f in files if f["id"] == estimate.get("file_id")), None)
        label = f"확인한 수리 항목 합계 {sum(i['amount'] for i in estimate['items']):,}원"
        fingerprint = hashlib.sha256((label + "|" + (file["sha256"] if file else "legacy")).encode()).hexdigest()
        node_id = f"N-LOSS-{counters['사고 후 손해']}"
        nodes.append({"id": node_id, "branch": "사고 후 손해", "label": label,
                      "time": estimate.get("estimate_date") or "시각 미상", "said_by": "견적 확인값",
                      "sources": [{"doc": (file["title"] or file["name"]) if file else "기존 견적 입력",
                                   "quote": "", "ok": False, "derived": True}],
                      "evidence": [{"no": "E16", "name": file["title"] or file["name"],
                                    "status": "업로드 · 내용 대조 전", "file_id": file["id"]}] if file else [],
                      "state": "사용자 확인" if reviews.get(node_id) == fingerprint else "미확정",
                      "fingerprint": fingerprint, "tl_no": None, "order": "해당 없음", "none_note": ""})
    return nodes
