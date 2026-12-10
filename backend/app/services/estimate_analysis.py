"""Extract a cautious draft from UTF-8 estimate text and validate human-reviewed amounts."""

import re
from io import BytesIO
from datetime import date
from pypdf import PdfReader

DATE = re.compile(r"(?<!\d)(20\d{2})\s*(?:[-./]|년)\s*(\d{1,2})\s*(?:[-./]|월)\s*(\d{1,2})(?!\d)")
DATE_LABEL = re.compile(r"(견적|작성|발행)(일|날짜)|((접수|사고|발생|입고|출고|등록|만료)(일|날짜)|생년월일|유효기간)")


def _estimate_date(text):
    """견적일·작성일·발행일 옆 날짜를 먼저 고르고, 없으면 접수일·사고일 같은 말이 붙지 않은 첫 날짜."""
    # shortcut: 날짜 바로 앞 15글자의 말만 본다. 제목이 여러 칸 나란한 표는 틀릴 수 있어 사용자가 확인한다.
    plain, end = "", 0
    for match in DATE.finditer(text):
        before = re.sub(r"\s", "", text[end:match.start()])[-15:]
        end = match.end()
        try:
            found = date(*map(int, match.groups())).isoformat()
        except ValueError:
            continue
        labels = list(DATE_LABEL.finditer(before))
        if not labels:
            plain = plain or found
        elif labels[-1].group(1):  # 날짜에 가장 가까운 말이 견적·작성·발행
            return found
    return plain


def extract_draft(name: str, content: bytes):
    draft = {"estimate_date": "", "document_total": None, "items": [], "extraction_note": ""}
    if name.lower().endswith(".txt"):
        text = content.decode("utf-8-sig")
        source = "TXT"
    elif name.lower().endswith(".pdf"):
        try:
            reader = PdfReader(BytesIO(content), strict=False)
            text = "\n".join(page.extract_text() or "" for page in reader.pages[:20])
        except Exception:
            text = ""
        source = "PDF"
    else:
        draft["extraction_note"] = "사진은 자동으로 읽지 않습니다. 'AI 스캔'을 누르거나 원본을 보며 직접 입력해 주세요."
        return draft
    if not text.strip():
        draft["extraction_note"] = f"{source}에서 문자를 읽지 못했습니다. 스캔본이면 'AI 스캔'을 누르거나 직접 입력해 주세요."
        return draft
    draft["estimate_date"] = _estimate_date(text)
    for line in text.splitlines():
        match = re.match(r"^\s*(.+?)[\s:：₩]+(\d[\d,]*)\s*원?\s*$", line)
        if not match or any(d.end() >= match.end(2) > d.start() for d in DATE.finditer(line)):  # 날짜의 끝 숫자는 돈이 아니다
            continue
        label, raw = match.groups()
        amount = int(raw.replace(",", ""))
        compact = re.sub(r"\s", "", label)  # "합 계"처럼 띄어 쓴 말도 알아본다
        # 돈이 아닌 숫자와, 항목을 다시 더한 줄은 항목이 아니다.
        if amount > 10**12 or re.search(r"소계|공급가|차량번호|차대번호|등록번호|접수번호|계좌|연식|주행거리|연락처|전화", compact):
            continue
        label = re.sub(r"(\s+\d{1,3})?\s+\d{1,3}(,\d{3})+\s*원?$", "", label)  # 항목명 뒤의 수량·단가
        if re.search(r"합계|총액|총계|total", compact, re.IGNORECASE):
            draft["document_total"] = amount
        elif len(draft["items"]) < 50 and len(label.strip()) <= 100:
            draft["items"].append({"name": label.strip(), "amount": amount})
    draft["extraction_note"] = f"{source}에서 찾은 결과입니다. 원본과 대조한 뒤 확인 저장해 주세요."
    return draft


def validate_review(body):
    if not isinstance(body, dict) or set(body) - {"estimate_date", "document_total", "items"}:
        raise ValueError("견적 확인 항목을 다시 확인해 주세요")
    raw_date = body.get("estimate_date", "") or ""
    if not isinstance(raw_date, str):
        raise ValueError("견적일 형식이 올바르지 않습니다")
    try:
        if raw_date and date.fromisoformat(raw_date).isoformat() != raw_date:
            raise ValueError
    except ValueError as error:
        raise ValueError("견적일은 YYYY-MM-DD 형식이어야 합니다") from error
    total = body.get("document_total")
    if total == "":
        total = None
    if total is not None and (isinstance(total, bool) or not isinstance(total, int) or not 0 <= total <= 10**12):
        raise ValueError("문서 합계는 0 이상의 정수여야 합니다")
    items = body.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise ValueError("견적 항목을 1~50개 입력해 주세요")
    cleaned = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not 1 <= len(item["name"].strip()) <= 100:
            raise ValueError("견적 항목명을 입력해 주세요")
        amount = item.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, int) or not 0 <= amount <= 10**12:
            raise ValueError("견적 금액은 0 이상의 정수여야 합니다")
        cleaned.append({"name": item["name"].strip(), "amount": amount})
    return {"estimate_date": raw_date, "document_total": total, "items": cleaned}
