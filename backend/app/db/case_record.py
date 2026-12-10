from datetime import date


def validate_accident_date(value: str) -> str:
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
    except (TypeError, ValueError) as error:
        raise ValueError("사고일을 YYYY-MM-DD 형식으로 입력해 주세요") from error
    if parsed > date.today():
        raise ValueError("사고일은 미래일 수 없습니다")
    return value
