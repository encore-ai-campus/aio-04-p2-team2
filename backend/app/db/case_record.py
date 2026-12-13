from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

# 사건번호: 데이터를 만든 날(한국 시간)-그날의 순번 5자리. 예) 20261213-00001, 다음 날은 20261214-00001부터 다시 센다.
# 사고일을 고쳐도 번호는 바뀌지 않는다.
KST = ZoneInfo("Asia/Seoul")


def created_day(created_at) -> str:
    """만든 시각(UTC ISO 문자열 또는 datetime) → 한국 날짜 'YYYY-MM-DD'."""
    moment = datetime.fromisoformat(created_at) if isinstance(created_at, str) else created_at
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(KST).date().isoformat()


def case_number(day: str, sequence: int) -> str:
    return f"{day.replace('-', '')}-{sequence:05d}"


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
