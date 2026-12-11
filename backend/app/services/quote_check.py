"""인용 검증기 (분석 담당 파일).

AI가 "사건 자료 인용"이라고 낸 문구가 실제 사건 자료(사고 경위, 업로드한 글 자료)에 있는지 글자로 확인한다.
띄어쓰기·줄바꿈 차이만 무시하고, 글자가 하나라도 다르면 인용으로 인정하지 않는다.
"""

import re


def norm(text):
    """띄어쓰기·줄바꿈을 지운 비교용 글자열."""
    return re.sub(r"\s+", "", text or "")


def find_source(quote, sources):
    """인용이 들어 있는 사건 자료 이름을 돌려준다. sources는 {사건 자료 이름: 사건 자료 글}. 없으면 None."""
    target = norm(quote)
    if not target:
        return None
    for name, text in sources.items():
        if target in norm(text):
            return name
    return None


def keep_verified(rows, sources, field="quote"):
    """rows 가운데 인용이 사건 자료에 있는 것만 남긴다.

    남긴 행에는 "source"(사건 자료 이름)를 붙인다. 돌려주는 값: (남긴 행, 버린 행).
    """
    kept, dropped = [], []
    for row in rows:
        quote = row.get(field) if isinstance(row, dict) else None
        name = find_source(quote, sources) if isinstance(quote, str) else None
        if name is None:
            dropped.append(row)
        else:
            kept.append({**row, field: quote.strip(), "source": name})
    return kept, dropped
