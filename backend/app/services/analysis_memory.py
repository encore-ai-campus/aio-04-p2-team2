"""[분석 결과] AI 결과와 사람 확인 기록을 서버 메모리에 둔다 (분석 담당 파일).

2일 일정(v0.2 기획서)에서는 DB 칸을 만들지 않는다. 서버를 다시 켜면 이 기록은 사라진다.
나중에 DB 저장으로 바꿀 때 이 파일의 함수 이름은 그대로 두고 속만 바꾼다.
"""

from threading import Lock

_lock = Lock()
_drafts = {}     # (case_id, 종류) -> 초안 dict
_confirmed = {}  # (case_id, 종류) -> 확인한 항목 id 집합
_previous = {}   # (case_id, 종류) -> 바로 앞 초안 1회분 (다시 만들기 비교용, draft_compare.py)
_rejected = {}   # (case_id, 종류) -> [사건 자료와 다름]을 누른 항목 id 집합
_changed = {}    # (case_id, 종류) -> {항목 id: {"before": 이전 글, "was": 이전 상태}} 확인했던 줄의 글이 바뀐 것
_last_run = {}   # case_id -> 마지막 [AI 결과 만들기]·[다시 만들기]·[이전으로]의 진행 보고 (탭을 옮겨도 남게)


def save_draft(case_id, kind, draft):
    with _lock:
        _drafts[(case_id, kind)] = draft


def get_draft(case_id, kind):
    with _lock:
        return _drafts.get((case_id, kind))


def save_last_run(case_id, steps):
    with _lock:
        _last_run[case_id] = steps


def get_last_run(case_id):
    with _lock:
        return _last_run.get(case_id)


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
    """[사건 자료와 맞음]. [다름]을 눌렀던 줄이면 그 표시는 지운다."""
    with _lock:
        _confirmed.setdefault((case_id, kind), set()).add(item_id)
        _rejected.get((case_id, kind), set()).discard(item_id)
        _changed.get((case_id, kind), {}).pop(item_id, None)


def reject(case_id, kind, item_id):
    """[사건 자료와 다름]. [맞음]을 눌렀던 줄이면 그 표시는 지운다."""
    with _lock:
        _rejected.setdefault((case_id, kind), set()).add(item_id)
        _confirmed.get((case_id, kind), set()).discard(item_id)
        _changed.get((case_id, kind), {}).pop(item_id, None)


def set_rejected(case_id, kind, ids):
    with _lock:
        _rejected[(case_id, kind)] = set(ids)


def rejected_ids(case_id, kind):
    with _lock:
        return set(_rejected.get((case_id, kind), set()))


def set_changed(case_id, kind, changed):
    with _lock:
        _changed[(case_id, kind)] = dict(changed)


def changed_rows(case_id, kind):
    with _lock:
        return dict(_changed.get((case_id, kind), {}))


def state(case_id, kind, item_id):
    """줄 상태: 사용자 확인 / 사건 자료와 다름 / 미확정."""
    if item_id in confirmed_ids(case_id, kind):
        return "사용자 확인"
    if item_id in rejected_ids(case_id, kind):
        return "사건 자료와 다름"
    return "미확정"


def confirmed_ids(case_id, kind):
    with _lock:
        return set(_confirmed.get((case_id, kind), set()))


def clear():
    """시험용: 메모리를 비운다."""
    with _lock:
        _drafts.clear()
        _confirmed.clear()
        _previous.clear()
        _rejected.clear()
        _changed.clear()
        _last_run.clear()
