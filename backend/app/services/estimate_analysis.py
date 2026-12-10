"""Extract a cautious draft from UTF-8 estimate text and validate human-reviewed amounts."""

import re
from io import BytesIO
from datetime import date
from pypdf import PdfReader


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
        draft["extraction_note"] = "사진은 자동으로 읽지 않습니다. 'AI로 읽기'를 누르거나 원본을 보며 직접 입력해 주세요."
        return draft
    if not text.strip():
        draft["extraction_note"] = f"{source}에서 문자를 읽지 못했습니다. 스캔본이면 'AI로 읽기'를 누르거나 직접 입력해 주세요."
        return draft
    date_match = re.search(r"\b(20\d{2})[-./](\d{1,2})[-./](\d{1,2})\b", text)
    if date_match:
        try:
            draft["estimate_date"] = date(*map(int, date_match.groups())).isoformat()
        except ValueError:
            pass
    for line in text.splitlines():
        match = re.match(r"^\s*(.+?)\s+([\d,]+)\s*원?\s*$", line)
        if not match:
            continue
        label, raw = match.groups()
        amount = int(raw.replace(",", ""))
        if amount > 10**12:
            continue
        if re.search(r"합계|총액|총계|total", label, re.IGNORECASE):
            draft["document_total"] = amount
        elif len(draft["items"]) < 50 and len(label.strip()) <= 100:
            draft["items"].append({"name": label.strip(), "amount": amount})
    draft["extraction_note"] = f"{source}에서 찾은 초안입니다. 원본과 대조한 뒤 확인 저장해 주세요."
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
