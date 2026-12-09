"""날짜·금액 계산은 이 파일(프로그램)이 한다. AI의 계산을 쓰지 않는다."""
from datetime import date, datetime

def sum_amounts(items):
    return sum(i["amount"] for i in items)

def time_gap_minutes(a_hhmmss: str, b_hhmmss: str) -> int:
    fmt = "%H:%M:%S"
    d = datetime.strptime(b_hhmmss, fmt) - datetime.strptime(a_hhmmss, fmt)
    return round(abs(d.total_seconds()) / 60)

def link_order(earlier, later) -> str:
    """근인맵 앞뒤 검사. 두 시각(ISO 문자열) 중 하나라도 없으면 '시각 미상'."""
    if not earlier or not later:
        return "시각 미상"
    return "순서 맞음" if datetime.fromisoformat(earlier) <= datetime.fromisoformat(later) else "앞뒤 불일치"

def days_between(earlier_iso: str, later_iso: str) -> int:
    return (date.fromisoformat(later_iso) - date.fromisoformat(earlier_iso)).days

def days_before(photo_iso: str, accident_iso: str) -> int:
    return (date.fromisoformat(accident_iso) - date.fromisoformat(photo_iso)).days
