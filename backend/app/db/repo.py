"""시연 사건 자료와 신규 사건 목록을 읽는다."""
from ..data.demo_data import CASES
from .store import list_created_cases

def get_case(case_id: str) -> dict:
    return CASES.get(case_id)

def list_cases(owner_id: str) -> list:
    created = [{**c, "kind": "created"} for c in list_created_cases(owner_id)]
    demo = [{"id": c["id"], "title": c["title"], "accident_date": c["accident_date"],
             "default_type": c.get("default_type"), "kind": "demo"} for c in CASES.values()]
    return created + demo
