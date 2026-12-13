"""Read accident documents and validate the fields proposed by the model."""

import re
from datetime import datetime
from io import BytesIO
from unicodedata import normalize

from pypdf import PdfReader

from ..db.case_record import validate_accident_date
from . import llm
from .created_case import validate_input


DOCUMENT_TYPES = {"statement", "insurance_receipt", "police_confirmation"}
EXTRACTABLE_FIELDS = ("accident_date", "accident_time", "place")
_DATE_IN_QUOTE = re.compile(r"(?<!\d)(\d{4})(?:[-./]|년)(\d{1,2})(?:[-./]|월)(\d{1,2})(?!\d)")


def _document_source(content: bytes) -> tuple[str, str]:
    if content.startswith(b"%PDF-"):
        try:
            reader = PdfReader(BytesIO(content))
            page_count = len(reader.pages)
        except Exception as error:
            raise ValueError("PDF를 열 수 없습니다. 파일과 잠금 상태를 확인해 주세요") from error
        if not 1 <= page_count <= 20:
            raise ValueError("PDF는 1~20쪽까지 읽을 수 있습니다")
        try:
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
        except Exception:
            pages = []
        return ("\n".join(pages) if pages and all(pages) else "", "application/pdf")
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "", "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "", "image/jpeg"
    try:
        text = content.decode("utf-8-sig").strip()
    except UnicodeDecodeError as error:
        raise ValueError("PDF, PNG, JPG 또는 UTF-8 TXT를 선택해 주세요") from error
    if not text or "\x00" in text:
        raise ValueError("읽을 수 있는 PDF, PNG, JPG 또는 UTF-8 TXT를 선택해 주세요")
    return text, "text/plain"


def _normalized(text: str) -> str:
    return "".join(normalize("NFC", text).split())


def validated_fields(fields: dict, names, source: str) -> dict:
    """Check the quote against local text when available, then validate each value."""
    if not isinstance(fields, dict):
        return {}
    result = {}
    source = _normalized(source)
    for name in names:
        field = fields.get(name)
        if not isinstance(field, dict):
            continue
        value, quote = field.get("value"), field.get("quote")
        if not isinstance(value, str) or not isinstance(quote, str):
            continue
        value, quote = value.strip(), _normalized(quote)
        if not value or not quote or (source and quote not in source):
            continue
        if name in ("place", "statement") and _normalized(value) not in quote:
            continue
        try:
            if name == "accident_date":
                clean = validate_accident_date(value) if name == "accident_date" else validate_input({name: value})[name]
                target = tuple(map(int, clean.split("-")))
                if not any(tuple(map(int, match)) == target for match in _DATE_IN_QUOTE.findall(quote)):
                    continue
            else:
                clean = validate_input({name: value})[name]
                if name == "accident_time":
                    hours, minutes = map(int, clean.split(":"))
                    if not any((int(h), int(m)) == (hours, minutes)
                               for h, m in re.findall(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", quote)):
                        continue
        except ValueError:
            continue
        result[name] = datetime.strptime(clean, "%H:%M").strftime("%H:%M") if name.endswith("_time") else clean
    return result


def document_draft(content: bytes) -> dict:
    text, mime = _document_source(content)
    if len(text) > 30000:
        raise ValueError("텍스트가 30,000자를 넘습니다. 사고 관련 부분만 보내 주세요")
    data = llm.extract_document_fields(text, content, mime)
    kind = data.get("document_type")
    if not isinstance(kind, str) or kind not in DOCUMENT_TYPES:
        return {"document_type": "unknown", "input": {}}
    names = (*EXTRACTABLE_FIELDS, "statement") if kind == "statement" else EXTRACTABLE_FIELDS
    proposed = validated_fields(data.get("fields"), names, text)
    quotes = {name: data["fields"][name]["quote"] for name in proposed if name == "accident_time"}
    return {"document_type": kind, "input": proposed, "quotes": quotes}
