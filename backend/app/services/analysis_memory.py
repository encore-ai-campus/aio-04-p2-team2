"""[분석 결과] AI 결과와 사람 확인 기록을 DB(case_analysis 표)에 둔다 (분석 담당 파일).

사건·종류(timeband, causemap, scene, ratio_ai ...)마다 한 줄에 아래를 저장한다. 서버를 다시 켜도 남는다.
  draft     지금 결과
  previous  바로 앞 결과 1회분([다시 만들기] 비교·[이전으로], draft_compare.py)
  confirmed [사건 자료와 맞음]을 누른 항목 id
  rejected  [사건 자료와 다름]을 누른 항목 id
  changed   확인했던 줄의 글이 바뀐 것 {항목 id: {"before": 이전 글, "was": 이전 상태}}
마지막 [AI 결과 만들기]·[다시 만들기]·[이전으로]의 진행 보고는 kind "last_run"의 draft에 둔다.

한 화면을 그릴 때 같은 기록을 줄마다 여러 번 읽으므로, 읽은 기록은 잠깐(CACHE_SECONDS) 메모리에 두고 쓴다.
쓸 때는 DB와 메모리를 함께 바꾼다. 같은 DB를 쓰는 다른 서버의 변경은 길어야 CACHE_SECONDS 뒤에 보인다.
"""

import time
from threading import Lock

from ..db import store

CACHE_SECONDS = 5
LAST_RUN = "last_run"
RESULT_POSITION = "result_position"

_lock = Lock()
_cache = {}  # (case_id, kind) -> (읽은 시각, 기록)


def _empty():
    return {"draft": None, "previous": None, "confirmed": [], "rejected": [], "changed": {}}


def _load(case_id, kind):
    key = (case_id, kind)
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]
    record = {**_empty(), **(store.get_case_analysis(case_id, kind) or {})}
    with _lock:
        _cache[key] = (time.monotonic(), record)
    return record


def _update(case_id, kind, change):
    """기록을 읽어 change(record)로 고친 뒤 DB와 메모리에 쓴다."""
    record = {**_load(case_id, kind)}
    change(record)
    store.save_case_analysis(case_id, kind, record)
    with _lock:
        _cache[(case_id, kind)] = (time.monotonic(), record)


def save_draft(case_id, kind, draft):
    _update(case_id, kind, lambda record: record.update(draft=draft))


def get_draft(case_id, kind):
    return _load(case_id, kind)["draft"]


def save_last_run(case_id, steps):
    save_draft(case_id, LAST_RUN, steps)


def get_last_run(case_id):
    return get_draft(case_id, LAST_RUN)


def showing_previous(case_id):
    """Whether the visible analysis is the older of the two swappable results."""
    return bool(get_draft(case_id, RESULT_POSITION))


def set_showing_previous(case_id, value):
    save_draft(case_id, RESULT_POSITION, bool(value))


def save_previous(case_id, kind, draft):
    _update(case_id, kind, lambda record: record.update(previous=draft))


def get_previous(case_id, kind):
    return _load(case_id, kind)["previous"]


def set_confirmed(case_id, kind, ids):
    _update(case_id, kind, lambda record: record.update(confirmed=sorted(ids)))


def _judge(record, item_id, add, remove):
    record[add] = sorted(set(record[add]) | {item_id})
    record[remove] = sorted(set(record[remove]) - {item_id})
    record["changed"] = {key: value for key, value in record["changed"].items() if key != item_id}


def confirm(case_id, kind, item_id):
    """[사건 자료와 맞음]. [다름]을 눌렀던 줄이면 그 표시는 지운다."""
    _update(case_id, kind, lambda record: _judge(record, item_id, "confirmed", "rejected"))


def reject(case_id, kind, item_id):
    """[사건 자료와 다름]. [맞음]을 눌렀던 줄이면 그 표시는 지운다."""
    _update(case_id, kind, lambda record: _judge(record, item_id, "rejected", "confirmed"))


def set_rejected(case_id, kind, ids):
    _update(case_id, kind, lambda record: record.update(rejected=sorted(ids)))


def rejected_ids(case_id, kind):
    return set(_load(case_id, kind)["rejected"])


def set_changed(case_id, kind, changed):
    _update(case_id, kind, lambda record: record.update(changed=dict(changed)))


def changed_rows(case_id, kind):
    return dict(_load(case_id, kind)["changed"])


def state(case_id, kind, item_id):
    """줄 상태: 사용자 확인 / 사건 자료와 다름 / 미확정."""
    record = _load(case_id, kind)
    if item_id in record["confirmed"]:
        return "사용자 확인"
    if item_id in record["rejected"]:
        return "사건 자료와 다름"
    return "미확정"


def confirmed_ids(case_id, kind):
    return set(_load(case_id, kind)["confirmed"])


def clear():
    """시험용: 저장한 분석 기록을 모두 지운다."""
    with _lock:
        _cache.clear()
    store.clear_case_analysis()
