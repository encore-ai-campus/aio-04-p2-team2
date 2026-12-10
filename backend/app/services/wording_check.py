"""금지어 검사 (분석 담당 파일).

이 앱은 원인·책임·과실을 판단하지 않는다. AI가 직접 쓴 글(이유, 항목 이름, 요약)에
판단 낱말이 들어 있으면 그 행을 버린다.
사건 자료 인용(quote)은 사용자가 쓴 글 그대로이므로 검사하지 않는다.
"""

BANNED = (
    "과실", "책임", "잘못", "귀책", "가해", "유죄", "무죄", "위법", "불법",
    "승소", "패소", "배상해야", "보상해야", "탓",
)


def find_banned(text):
    """글에 들어 있는 금지어 목록."""
    if not isinstance(text, str):
        return []
    return [word for word in BANNED if word in text]


def keep_clean(rows, fields):
    """rows 가운데 fields(AI가 쓴 칸)에 금지어가 없는 행만 남긴다. 돌려주는 값: (남긴 행, 버린 행)."""
    kept, dropped = [], []
    for row in rows:
        hit = [word for field in fields for word in find_banned(row.get(field) if isinstance(row, dict) else None)]
        (dropped if hit else kept).append(row)
    return kept, dropped
