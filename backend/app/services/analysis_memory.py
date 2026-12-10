"""[분석 결과] AI 결과와 사람 확인 기록을 서버 메모리에 둔다 (분석 담당 파일).

2일 일정(v0.2 기획서)에서는 DB 칸을 만들지 않는다. 서버를 다시 켜면 이 기록은 사라진다.
나중에 DB 저장으로 바꿀 때 이 파일의 함수 이름은 그대로 두고 속만 바꾼다.
"""

from threading import Lock

_lock = Lock()
_drafts = {}     # (case_id, 종류) -> 초안 dict
_confirmed = {}  # (case_id, 종류) -> 확인한 항목 id 집합
_previous = {}   # (case_id, 종류) -> 바로 앞 초안 1회분 (다시 만들기 비교용, draft_compare.py)


def save_draft(case_id, kind, draft):
    with _lock:
        _drafts[(case_id, kind)] = draft


def get_draft(case_id, kind):
    with _lock:
        return _drafts.get((case_id, kind))


def save_previous(case_id, kind, draft):
    with _lock:
        _previous[(case_id, kind)] = draft


def get_previous(case_id, kind):
    with _lock:
        return _previous.get((case_id, kind))


def set_confirmed(case_id, kind, ids):
    with _lock:
        _confirmed[(case_id, kind)] = set(ids)


def confirm(case_id, kind, item_id):
    with _lock:
        _confirmed.setdefault((case_id, kind), set()).add(item_id)


def confirmed_ids(case_id, kind):
    with _lock:
        return set(_confirmed.get((case_id, kind), set()))


def clear():
    """시험용: 메모리를 비운다."""
    with _lock:
        _drafts.clear()
        _confirmed.clear()
        _previous.clear()
