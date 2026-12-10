"""[분석 결과] 이전 결과와 새 결과 비교 (분석 담당 파일). AI 없이 프로그램이 한다.

자료가 추가·수정·교체된 뒤 [다시 만들기]를 누르면 결과 5개가 바뀐다. 실제 사건에서는 바뀌는 것이 보통이다.
- 다시 만들 때 바로 앞 결과 1회분을 "이전 결과"로 남긴다(analysis_memory).
- 결과마다 줄을 글로 바꿔 두 결과를 맞대어 "새로 생김 / 없어짐"을 센다. 줄이 조금 바뀌면 없어짐 1건 + 새로 생김 1건으로 보인다.
- 사람이 확인한 줄([사건 자료와 맞음]·[사건 자료와 다름])은 새 결과에도 글자 그대로 있을 때만 그 상태를 유지한다.
  같은 줄인데 글이 달라졌으면 다시 [미확정]으로 두고, 이전 글과 이전 상태를 남겨 화면에 나란히 보인다.
"""

from collections import Counter

from . import analysis_memory as memory


def _quote(row):
    if row.get("quote"):
        return row["quote"]
    sources = row.get("sources") or []
    return sources[0].get("quote", "") if sources else ""


def _text(*parts):
    return " ".join(str(p) for p in parts if p not in (None, ""))


# 종류별로 초안의 줄을 (id, 글) 목록으로 바꾼다. 종류 이름은 analysis_result.py·chart_candidate.py의 저장 이름과 같다.
ROWS = {
    "timeband": lambda d: [(e["id"], _text(e["when"], e["clock"], e["title"], f"“{e['quote']}”")) for e in d["events"]],
    "causemap": lambda d: [(n["id"], _text(f"[{n['branch']}]", n["label"], f"“{_quote(n)}”")) for n in d["nodes"]],
    "scene": lambda d: [(v["party"], _text(f"{v['party']}:", "방위", v["heading"], "·", v["move"])) for v in d["vehicles"]],
    "chart_candidates": lambda d: [("결과", f"결과: {d['result']}")] + [(c["chart"], _text(c["chart"], c.get("title", ""))) for c in d["candidates"]],
    "ratio_ai": lambda d: ([("AI 추정", f"AI 추정 {d['ai']['a']}:{d['ai']['b']}")] if d.get("ai") else [])
                          + [(r["id"], _text(r["side"], r["factor"], f"{r['delta']:+d}", f"“{r['quote']}”")) for r in d["adjustments"]],
}


def rows(kind, draft):
    return ROWS[kind](draft) if draft and kind in ROWS else []


def compare(kind, old, new):
    """이전 결과가 없으면 None. 있으면 {same, added, removed, text}."""
    if old is None or new is None or kind not in ROWS:
        return None
    before, after = Counter(t for _, t in rows(kind, old)), Counter(t for _, t in rows(kind, new))
    added, removed = list((after - before).elements()), list((before - after).elements())
    same = not added and not removed
    text = "이전 결과와 같습니다." if same else f"이전 결과와 다릅니다: 새로 생김 {len(added)}건, 없어짐 {len(removed)}건."
    return {"same": same, "added": added, "removed": removed, "text": text}


def compare_saved(case_id, kind):
    return compare(kind, memory.get_previous(case_id, kind), memory.get_draft(case_id, kind))


def replace(case_id, kind, new):
    """새 결과를 저장한다. 앞 결과는 이전 결과로 남기고, 글자 그대로 남은 줄만 확인을 유지한다."""
    old = memory.get_draft(case_id, kind)
    memory.save_draft(case_id, kind, new)
    if old is None:
        return
    memory.save_previous(case_id, kind, old)
    before, after = dict(rows(kind, old)), dict(rows(kind, new))
    kept = {row_id for row_id, text in after.items() if before.get(row_id) == text}
    confirmed, rejected = memory.confirmed_ids(case_id, kind), memory.rejected_ids(case_id, kind)
    changed = {row_id: {"before": before[row_id], "was": "사용자 확인" if row_id in confirmed else "사건 자료와 다름"}
               for row_id in (confirmed | rejected) if row_id in after and row_id in before and row_id not in kept}
    memory.set_confirmed(case_id, kind, confirmed & kept)
    memory.set_rejected(case_id, kind, rejected & kept)
    memory.set_changed(case_id, kind, changed)


def mark(case_id, kind, row):
    """화면에 보낼 줄에 상태와(글이 바뀐 줄이면) 이전 글을 붙인다."""
    row = {**row, "state": memory.state(case_id, kind, row["id"])}
    changed = memory.changed_rows(case_id, kind).get(row["id"])
    if changed and row["state"] == "미확정":
        row["changed"] = changed
    return row


def restore(case_id, kind):
    """[이전으로]: 바로 앞 결과로 되돌린다. 지금 결과는 이전 결과 자리로 간다(한 번 더 누르면 다시 돌아옴).
    확인은 replace와 같이 글자 그대로 남은 줄만 유지한다. 이전 결과가 없으면 False."""
    old = memory.get_previous(case_id, kind)
    if old is None:
        return False
    replace(case_id, kind, old)
    return True
