"""A1 정리·연표 에이전트: 자료에서 날짜·시각이 적힌 사건을 찾아 [타임밴드] 결과를 만든다.

순서: 사건 자료 모으기 → AI(없으면 규칙 기반) → 형식 검사(Pydantic) → 인용 검증 → 금지어 검사
      → 날짜·시각이 인용에 실제로 적혀 있는지 프로그램 확인 → 정렬.
AI는 날짜를 계산하거나 추측하지 않는다. 인용에 적혀 있지 않은 날짜는 "추정 시점"으로, 시각은 지운다.
"""

import hashlib
import re
from datetime import date, datetime
from io import BytesIO

from pydantic import BaseModel, Field, ValidationError, field_validator
from pypdf import PdfReader

from ..services import analysis_llm
from ..services.quote_check import keep_verified, norm
from ..services.wording_check import keep_clean

MAX_SOURCES = 10
MAX_CHARS = 6000
MAX_EVENTS = 20
STATEMENT_NAME = "사고 경위(입력)"
PM_WORDS = ("오후", "저녁", "밤")  # 이 말이 붙은 1~11시는 오후로 본다(낮 12시는 그대로)

SYSTEM = (
    "아래 자료들에서 날짜나 시각이 글로 적힌 사건만 찾는다. 날짜·시각이 없는 문장은 고르지 않는다. "
    "date는 글에 적힌 날짜를 YYYY-MM-DD로 옮기고, 연도가 없으면 사고일의 연도를 쓴다. 글에 날짜가 없으면 빈칸. "
    "time은 글에 적힌 시각을 24시간 HH:MM으로 옮긴다. 없으면 빈칸. "
    "title은 무슨 일인지 20자 이내 명사형(예: 교차로 충돌, 사진 촬영, 수리 견적). "
    "quote는 그 날짜·시각이 들어 있는 문장을 자료에서 그대로 복사한다. doc는 [자료: 이름]의 이름. "
    'JSON: {"events":[{"date":"","time":"","title":"","quote":"","doc":""}]}. 최대 20개.'
)


class AiEvent(BaseModel):
    """AI 답 한 줄의 규칙표. 어긋나면 그 줄만 버린다."""
    date: str = ""
    time: str = ""
    title: str = Field(min_length=1, max_length=40)
    quote: str = Field(min_length=2, max_length=400)
    doc: str = ""

    @field_validator("date")
    @classmethod
    def real_date(cls, value):
        value = value.strip()
        if value:
            date.fromisoformat(value)  # 틀린 날짜는 ValueError → 검사 실패
        return value

    @field_validator("time")
    @classmethod
    def real_time(cls, value):
        value = value.strip()
        if value:
            datetime.strptime(value, "%H:%M")
        return value


# ---------- 사건 자료 모으기 ----------

def text_of(name, content):
    """TXT·글자 PDF에서 글을 꺼낸다. 사진·스캔본은 빈 글(OCR 없음)."""
    lower = name.lower()
    try:
        if lower.endswith(".txt"):
            return content.decode("utf-8-sig", errors="replace")
        if lower.endswith(".pdf"):
            reader = PdfReader(BytesIO(content), strict=False)
            return "\n".join(page.extract_text() or "" for page in reader.pages[:20])
    except Exception:
        return ""
    return ""


def collect_sources(statement, files, read_file):
    """{자료 이름: 글}. read_file(file_id) -> bytes."""
    sources = {}
    if statement and statement.strip():
        sources[STATEMENT_NAME] = statement.strip()[:MAX_CHARS]
    for file in files[:MAX_SOURCES]:
        text = text_of(file["name"], read_file(file["id"])).strip()
        if text:
            sources[file["title"] or file["name"]] = text[:MAX_CHARS]
    return sources


def sources_fingerprint(accident_date, statement, files):
    """자료가 바뀌었는지 알아보는 지문. 사고일·사고 경위·업로드 파일 해시로 만든다."""
    parts = [accident_date, statement or ""] + sorted(file["sha256"] for file in files)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


# ---------- 프로그램 확인: 날짜·시각이 인용에 실제로 적혀 있나 ----------

def date_written(quote, iso):
    y, m, d = iso.split("-")
    mi, di = int(m), int(d)
    q = norm(quote)
    patterns = (iso, f"{y}.{m}.{d}", f"{y}.{mi}.{di}", f"{y}/{mi}/{di}", f"{y}년{mi}월{di}일",
                f"{mi}월{di}일", f"{m}월{d}일", f"{mi}/{di}", f"{m}/{d}", f"{mi}.{di}.")
    return any(p in q for p in patterns)


def time_written(quote, hhmm):
    h, mi = map(int, hhmm.split(":"))
    q = norm(quote)
    patterns = [f"{h:02}:{mi:02}", f"{h}:{mi:02}", f"{h}시{mi}분", f"{h}시{mi:02}분"]
    if mi == 0:
        patterns.append(f"{h}시")
    if h > 12:
        h12 = h - 12
        for word in PM_WORDS:
            patterns += [f"{word}{h12}시{mi}분", f"{word}{h12}시{mi:02}분", f"{word}{h12}:{mi:02}"] + ([f"{word}{h12}시"] if mi == 0 else [])
    return any(p in q for p in patterns)


# ---------- 규칙 기반 (키가 없거나 AI가 실패할 때) ----------

_DATE = re.compile(r"(20\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})|(\d{1,2})\s*월\s*(\d{1,2})\s*일")
_TIME = re.compile(r"(\d{1,2}):(\d{2})|(오전|오후|아침|새벽|낮|저녁|밤)?\s*(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분)?")


def _sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.!?。])\s+|\n+", text) if part.strip()]


def rule_events(sources, accident_date):
    year = int(accident_date[:4])
    rows = []
    for doc, text in sources.items():
        for sentence in _sentences(text):
            d, t = _DATE.search(sentence), _TIME.search(sentence)
            if not d and not t:
                continue
            iso = ""
            if d:
                try:
                    if d.group(1):
                        iso = date(int(d.group(1)), int(d.group(2)), int(d.group(3))).isoformat()
                    else:
                        iso = date(year, int(d.group(4)), int(d.group(5))).isoformat()
                except ValueError:
                    iso = ""
            hhmm = ""
            if t:
                if t.group(1):
                    h, mi = int(t.group(1)), int(t.group(2))
                else:
                    h, mi = int(t.group(4)), int(t.group(5) or 0)
                    if t.group(3) in PM_WORDS and h < 12:
                        h += 12
                if 0 <= h < 24 and 0 <= mi < 60:
                    hhmm = f"{h:02}:{mi:02}"
            if iso or hhmm:
                # 규칙은 사건 이름을 지을 수 없으므로 같은 이름을 붙이고, 내용은 인용으로 보여 준다.
                rows.append({"date": iso, "time": hhmm, "title": "자료에 적힌 시점", "quote": sentence, "doc": doc})
    return rows


# ---------- 에이전트 실행 ----------

def _clean_rows(raw_rows, sources):
    """형식 검사 → 인용 검증 → 금지어 검사. 돌려주는 값: (남은 행, 버린 이유별 개수)."""
    valid, dropped = [], 0
    for row in raw_rows if isinstance(raw_rows, list) else []:
        try:
            valid.append(AiEvent.model_validate(row).model_dump())
        except (ValidationError, ValueError, TypeError):
            dropped += 1
    verified, bad_quote = keep_verified(valid, sources)
    clean, bad_word = keep_clean(verified, ["title"])
    return clean, {"사건 자료에 없는 인용": len(bad_quote), "형식 오류": dropped, "판단 낱말": len(bad_word)}


def _finish(rows, accident_date):
    """날짜·시각 확인, 중복 제거, 번호 붙이기, 정렬."""
    events, seen = [], set()
    for row in rows:
        iso, hhmm, quote = row["date"], row["time"], row["quote"]
        if hhmm and not time_written(quote, hhmm):
            hhmm = ""  # 인용에 없는 시각은 지운다
        certain = bool(iso) and date_written(quote, iso)
        key = (iso, hhmm, norm(quote))
        if key in seen or not (iso or hhmm):
            continue
        seen.add(key)
        event_id = "T-" + hashlib.sha256("|".join([row["source"], quote, iso, hhmm]).encode()).hexdigest()[:10]
        events.append({"id": event_id, "when": iso if certain else (iso or "날짜 미상"), "clock": hhmm,
                       "title": row["title"].strip(), "doc": row["source"], "quote": quote,
                       "certainty": "적힌 날짜" if certain else "추정 시점"})
    certain_rows = sorted((e for e in events if e["certainty"] == "적힌 날짜"), key=lambda e: (e["when"], e["clock"] or "99:99"))
    guessed = sorted((e for e in events if e["certainty"] != "적힌 날짜"), key=lambda e: (e["when"], e["clock"] or "99:99"))
    return (certain_rows + guessed)[:MAX_EVENTS]


def run(accident_date, sources):
    """결과를 만든다. 돌려주는 값: {method, note, events, dropped, drop_reasons}.
    note는 AI가 아니라 프로그램이 결과 개수를 보고 고르는 고정 문장이다."""
    if not sources:
        raise ValueError("읽을 자료가 없습니다. 사고 경위를 입력하거나 TXT·PDF 자료를 올려 주세요.")
    listing = "\n\n".join(f"[자료: {name}]\n{text}" for name, text in sources.items())
    user = f"사고일: {accident_date}\n\n{listing}"
    try:
        answer = analysis_llm.ask_json(SYSTEM, user)
        raw, method, who = answer.get("events", []), "AI", "AI가"
    except (analysis_llm.LlmNotConfigured, analysis_llm.LlmError) as error:
        raw, method = rule_events(sources, accident_date), "규칙 기반"
        reason = "AI 키가 없어" if isinstance(error, analysis_llm.LlmNotConfigured) else "AI 호출이 실패해"
        who = f"{reason} 날짜·시각 글자 규칙으로"
    rows, reasons = _clean_rows(raw, sources)
    events = _finish(rows, accident_date)
    dropped = sum(reasons.values())
    # 버린 줄·찾지 못함 문장은 화면에 쓰지 않는다(12-10 결정). 남은 시점이 있을 때만 안내 문장을 둔다.
    note = f"{who} 자료에서 {len(events)}건을 찾았습니다. 대조 후 확인해 주세요." if events else ""
    return {"method": method, "note": note, "events": events, "dropped": dropped, "drop_reasons": reasons}
