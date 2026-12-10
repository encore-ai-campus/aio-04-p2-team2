"""[계산표·추정 손해액] 사건 자료 대조와 추정 손해액 표 (분석 담당 파일).

견적서 항목 뽑기는 [자료 추천]의 "AI로 읽기"(llm.read_estimate)와 사람 확인이 한다. 여기서는 AI를 쓰지 않는다.
- 사건 자료 대조: 확인 저장된 항목명·금액이 견적서 글에 실제로 적혀 있는지 글자로 찾는다.
- 추정 손해액: 이번 범위는 수리비 한 줄. 금액은 calc.py 재계산값. 인정액이나 확정 손해액이 아니다.
"""

from .quote_check import norm

NOT_IN_SCOPE = ("대차료", "휴차료", "치료비")


def amount_written(text, amount):
    """금액이 글에 적혀 있나: 320,000 / 320000 / 32만 / 32만원."""
    t = norm(text)
    forms = {f"{amount:,}", str(amount)}
    if amount and amount % 10000 == 0:
        forms.add(f"{amount // 10000:,}만")
    return any(form in t for form in forms)


def check_items(calc_result, source_text):
    """calc(analysis_view 결과)의 항목마다 사건 자료 대조 결과를 붙인다. source_text가 없으면 대조할 수 없다."""
    if not calc_result:
        return None
    has_text = bool(source_text and source_text.strip())
    rows = []
    for item in calc_result["items"]:
        if not has_text:
            state = "사건 자료 글 없음"
        elif amount_written(source_text, item["amount"]) and norm(item["name"]) in norm(source_text):
            state = "사건 자료에 있음"
        elif amount_written(source_text, item["amount"]):
            state = "금액만 있음"
        else:
            state = "사건 자료에서 못 찾음"
        rows.append({"name": item["name"], "amount": item["amount"], "state": state})
    total = calc_result["doc_total"]
    total_state = ("미입력" if total is None else "사건 자료 글 없음" if not has_text
                   else "사건 자료에 있음" if amount_written(source_text, total) else "사건 자료에서 못 찾음")
    found = sum(row["state"] == "사건 자료에 있음" for row in rows)
    if not has_text:
        note = ("직접 입력한 값이거나 사진·스캔 원본이라 글자로 대조할 수 없습니다. 원본을 눈으로 대조해 주세요."
                if calc_result["source_file_id"] else "직접 입력한 값이라 대조할 원본 글이 없습니다.")
    else:
        note = f"항목 {len(rows)}개 중 {found}개를 사건 자료에서 글자로 찾았습니다. 못 찾은 항목은 원본을 눈으로 확인해 주세요."
    return {"items": rows, "doc_total": total, "doc_total_state": total_state, "found": found, "total": len(rows), "note": note}


def damage_table(calc_result):
    """추정 손해액 표. 이번 범위는 수리비만이고, 나머지 항목은 "이번 범위 밖"으로 보여 준다."""
    rows = [{"name": "수리비", "amount": calc_result["recount"] if calc_result else None,
             "basis": "확인한 견적 항목의 프로그램 재계산" if calc_result else "확인된 견적 없음",
             "state": "프로그램 계산" if calc_result else "자료 없음"}]
    rows += [{"name": name, "amount": None, "basis": "이번 범위 밖(팀 미팅 뒤)", "state": "미작성"} for name in NOT_IN_SCOPE]
    return {"rows": rows, "sum": rows[0]["amount"],
            "notice": "추정 손해액은 확인한 자료의 합계이며 인정액이나 확정 손해액이 아닙니다."}
