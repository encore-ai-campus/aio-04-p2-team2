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


# 예전 구조로 만든 사건 표를 알아보는 표시. 하나라도 있으면 서버가 켜질 때 사건 데이터를 한 번 초기화한다
# (로그인 표 auth_users·auth_sessions·auth_social_links는 남긴다). 새 구조는 이 표·칸을 만들지 않는다.
OLD_CASE_TABLES = ("case_number_counters", "bang_post_shares", "bang_post_reports", "bang_comment_reports")
OLD_CASE_COLUMNS = (("bang_posts", "deleted_at"), ("case_files", "storage_path"))
# 초기화할 때 지우는 표. 참조하는 표가 앞에 온다(SQLite는 외래키 연쇄 삭제가 꺼져 있다).
CASE_TABLES = ("bang_comment_reports", "bang_post_reports", "bang_post_shares",
               "bang_attachments", "bang_comments", "bang_posts",
               "share_links", "case_analysis", "case_node_reviews", "case_estimates", "case_files", "case_inputs",
               "case_number_counters", "case_number_daily", "created_cases")
# 초기화를 마쳤다는 표시 표. 있으면 다시는 지우지 않는다(예전 코드가 옛 표·칸을 다시 만들어도 그대로 둔다).
RESET_DONE_TABLE = "case_data_reset"
RESET_NOTICE = "사건 표가 예전 구조라 사건 데이터를 초기화하고 새 구조로 만들었습니다(로그인 정보는 그대로)"
