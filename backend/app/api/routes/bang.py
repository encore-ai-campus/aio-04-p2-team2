"""Workspace, demo and legacy AI endpoints."""
import hashlib

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..session import current_user
from ...services import calc, llm, saved_ai
from ...data.ratio_data import find_ratio, RATIO_TABLE, SOURCE_NAME
from ...db.repo import get_case, list_cases
from ...db.store import read_case_file, get_case_input, get_created_case, list_case_files, shared_case
from ...services.created_case import case_view
from ...data.types_data import TYPES, EVIDENCE, FRAGILE, WHERE

router = APIRouter()

NOTICE = "자료 정리·대조 도구입니다. 법률 자문이 아니며, 최종 판단은 변호사 또는 당사자가 합니다."

def _type(k):
    for t in TYPES:
        if t[0] == k:
            return t
    raise HTTPException(404, "없는 유형입니다")

def _check(type_id, c):
    code, name, focus, core = _type(type_id)
    emap = c.get("evidence_map", {})
    rows = []
    for e in core:
        st, src = emap.get(e, ("없음", ""))
        rows.append({"no": e, "name": EVIDENCE[e], "status": st, "source": src,
                     "fragile": e in FRAGILE, "where": WHERE.get(e, "")})
    have = sum(1 for r in rows if r["status"] == "있음")
    return {"type": {"id": code, "name": name, "focus": focus}, "rows": rows, "have": have, "total": len(rows)}

@router.get("/api/types")
def types():
    return [{"id": t[0], "name": t[1], "focus": t[2], "core": len(t[3])} for t in TYPES]

@router.get("/api/cases")
def cases(request: Request):
    return {"cases": list_cases(current_user(request)["id"])}


@router.get("/api/cases/{case_id}/dashboard")
def dashboard(case_id: str):
    created = get_created_case(case_id)
    if created:
        view = case_view(created)
        return {"notice": NOTICE,
                "case": {"id": created["id"], "title": created["title"],
                         "accident_date": created["accident_date"], "documents": len(view["files"])},
                "status": view["status"], "checks": view["checks"], "calc": view["calc"],
                "default_type": view["type_check"], "empty": view["status"] == "자료 없음"}
    c = get_case(case_id)
    if not c:
        raise HTTPException(404, "사건이 없습니다")
    est = c["estimate"]
    recount = calc.sum_amounts(est["items"])
    gap_min = calc.time_gap_minutes(c["times"]["statement"]["hhmmss"], c["times"]["video"]["hhmmss"])
    photo_days = calc.days_before(c["photo"]["date"], c["accident_date"])
    diff = est["doc_total"] - recount
    if photo_days > 0:
        photo_head = f"{photo_days}일 앞섬"
    elif photo_days == 0:
        photo_head = "사고일과 같음"
    else:
        photo_head = f"{-photo_days}일 뒤"
    checks = [
        {"title": "사고 시각", "badge": "미확정", "headline": f"{gap_min}분 차이",
         "body": f"진술·접수는 {c['times']['statement']['text']}, 영상 시계는 {c['times']['video']['hhmmss']}",
         "source": c["times"]["statement"]["source"] + ", " + c["times"]["video"]["source"]},
        {"title": "견적서 합계", "badge": "불일치" if diff else "미확정", "headline": f"{abs(diff):,}원 차이" if diff else "차이 없음",
         "body": f"문서 합계란 {est['doc_total']:,}원, 항목 합계 {recount:,}원", "source": est["source"]},
        {"title": "사진 촬영일", "badge": "미확정", "headline": photo_head,
         "body": f"사진 {c['photo']['date']}, 사고일 {c['accident_date']}", "source": c["photo"]["source"]},
        {"title": "을 쪽 자료", "badge": "미제출", "headline": "미제출",
         "body": "을의 진술과 을 쪽 자료가 없음", "source": "올라온 자료 6개 안에 없음"},
    ]
    return {"notice": NOTICE, "case": {"id": c["id"], "title": c["title"], "accident_date": c["accident_date"],
            "documents": len(c["documents"])},
            "status": "미확인", "checks": checks,
            "calc": {"doc_total": est["doc_total"], "recount": recount, "diff": est["doc_total"]-recount,
                     "diff_text": "문서가 많음" if diff > 0 else ("문서가 적음" if diff < 0 else "차이 없음"),
                     "items": est["items"], "note": "계산은 프로그램(calc.py)이 했습니다."},
            "default_type": _check(c.get("default_type", "교통-01"), c)}

class TypePick(BaseModel):
    type_id: str

@router.post("/api/cases/{case_id}/type-check")
def type_check(case_id: str, body: TypePick):
    created = get_created_case(case_id)
    if created:
        view = case_view(created)
        evidence = {f["evidence_code"]: ("있음", f["name"]) for f in view["files"]}
        if view["input"].get("statement"):
            evidence.setdefault("E24", ("확인 필요", "입력한 사고 경위 · 원본 미제출"))
        if view["input"].get("place"):
            evidence.setdefault("E29", ("확인 필요", "입력한 사고 장소 · 위치 자료 미제출"))
        if view["files"]:
            evidence["E30"] = ("있음", "업로드 원본 SHA-256")
        return _check(body.type_id, {"evidence_map": evidence})
    c = get_case(case_id)
    if not c:
        raise HTTPException(404, "사건이 없습니다")
    return _check(body.type_id, c)

@router.get("/api/cases/{case_id}/ratio")
def ratio(case_id: str):
    if get_created_case(case_id):
        raise HTTPException(404, "신규 사건은 기준표 세부 유형과 아직 연결되지 않아 추정 비율을 제시할 수 없습니다")
    if not get_case(case_id):
        raise HTTPException(404, "사건이 없습니다")
    r = find_ratio(case_id)
    if not r:
        raise HTTPException(404, "이 사건의 추정 비율 유형이 아직 없습니다")
    return {**r, "label": "추정", "status": "미확정",
            "note": "기준표의 기본 비율입니다. 수정요소는 반영하지 않았습니다. 사건의 결과를 예측하지 않습니다. 최종 판단은 변호사 또는 당사자가 합니다."}

CM_BRANCHES = ["사고 전", "직접 행위", "충돌", "사고 후 손해"]
CM_CHAIN = ["N-01", "N-02", "N-03", "N-05", "N-06"]  # 앞뒤 검사를 하는 연결 순서

def _causemap(c):
    """근인맵 노드. 원문 인용은 자료 본문(DOC_TEXTS)에 실제로 있는지 문자열로 확인하고, 없으면 '확인 불가'로 둔다."""
    st, est, acc = c["times"]["statement"], c["estimate"], c["accident_date"]
    t_acc = f"{acc}T{st['hhmmss'][:5]}"
    shown = f"{acc} {st['hhmmss'][:5]}경"
    recount = calc.sum_amounts(est["items"])
    diff = est["doc_total"] - recount
    names = {d["no"]: f"{d['no']} {d['name']}" for d in c["documents"]}
    fm = dict(doc_total=f"{est['doc_total']:,}", recount=f"{recount:,}", diff=f"{abs(diff):,}")
    texts = c.get("doc_texts", {})
    defs = []
    for n in c["nodes"]:
        k = n["kind"]
        if k == "acc":
            tm, sh, tl = t_acc, shown, 2
        elif k == "est":
            tm = est.get("date"); sh = tm or "시각 미상"; tl = 4 if tm else None
        elif k == "lit":
            tm, sh, tl = n["time"], n["shown"], None
        else:
            tm, sh, tl = None, "시각 미상", None
        defs.append(dict(id=n["id"], branch=n["branch"], label=n["label"].format(**fm), time=tm, shown=sh, tl_no=tl,
                         said_by=n["said_by"], ev=n["ev"], src=[(no, q.format(**fm)) for no, q in n["src"]]))
    nodes, prev = [], None
    for d in defs:
        srcs = [{"doc": names.get(no, no), "quote": q, "ok": q in texts.get(no, "")} for no, q in d["src"]]
        state = "미제출" if not srcs else ("미확정" if all(s["ok"] for s in srcs) else "확인 불가")
        order = "해당 없음"
        if d["id"] in CM_CHAIN:
            order = "첫 노드" if prev is None else calc.link_order(prev["time"], d["time"])
            prev = d
        nodes.append({"id": d["id"], "branch": d["branch"], "label": d["label"], "time": d["shown"], "said_by": d["said_by"],
                      "evidence": [{"no": e, "name": EVIDENCE[e], "status": c.get("evidence_map", {}).get(e, ("없음", ""))[0]} for e in d["ev"]],
                      "sources": srcs, "state": state, "tl_no": d["tl_no"], "order": order,
                      "none_note": "올라온 자료 6개 안에 없음" if not srcs else ""})
    heads = c.get("heads", [])
    return {"branches": CM_BRANCHES, "nodes": nodes, "heads": heads,
            "heads_text": ", ".join(f"{h['n']} {h['a']}°" for h in heads), "heads_basis": c.get("heads_basis", ""),
            "notice": "자료로 정리한 연결이며 책임 판단이 아닙니다.",
            "note": "노드 상태: 미확정은 사람이 확인하기 전, 미제출은 뒷받침 자료가 올라오지 않은 상태(0이 아님). 순서 검사는 프로그램이 했습니다."}

@router.get("/api/cases/{case_id}/causemap")
def causemap(case_id: str):
    created = get_created_case(case_id)
    if created:
        return case_view(created)["causemap"]
    c = get_case(case_id)
    if not c:
        raise HTTPException(404, "사건이 없습니다")
    return _causemap(c)

@router.get("/api/cases/{case_id}/seal")
def seal(case_id: str):
    created = get_created_case(case_id)
    if created:
        return {"rows": [{"no": f["id"], "name": f["name"], "hash": f["sha256"], "note": "업로드한 원본 파일의 SHA-256"}
                         for f in list_case_files(case_id)], "note": "업로드 당시 원본 바이트에서 계산한 SHA-256입니다."}
    c = get_case(case_id)
    if not c:
        raise HTTPException(404, "사건 없음")
    rows = []
    for d in c["documents"]:
        t = c.get("doc_texts", {}).get(d["no"])
        if d["no"] == "06":
            rows.append({"no": d["no"], "name": d["name"], "hash": None, "note": "봉인 기록 문서입니다(해시를 만드는 자료가 아님)."})
        elif t is None:
            rows.append({"no": d["no"], "name": d["name"], "hash": None, "note": "시연 자료에 원본 파일이 없어 해시를 만들지 않았습니다(미제출)."})
        else:
            rows.append({"no": d["no"], "name": d["name"], "hash": hashlib.sha256(t.encode("utf-8")).hexdigest(), "note": "프로그램이 계산한 SHA-256입니다."})
    return {"rows": rows, "note": "시연용입니다. 실제 서비스는 올린 파일 원본의 해시를 만들고 변경 이력을 남깁니다(미구현)."}

@router.get("/api/cases/{case_id}/timeline")
def timeline(case_id: str):
    """타임밴드 항목과 간격. 간격(분·일)은 calc.py가 계산한다. 항목은 모두 사람 확인 전(미확정)."""
    created = get_created_case(case_id)
    if created:
        view = case_view(created)
        return {"items": [{**item, "quote": "사용자 입력", "quote_ok": False, "node_ids": []} for item in view["timeline"]],
                "gaps": view["timeline_gaps"], "status": view["status"], "note": "입력된 시간 항목입니다. 원본과 대조해 주세요."}
    c = get_case(case_id)
    if not c:
        raise HTTPException(404, "사건이 없습니다")
    st, vd, ph, est, acc = c["times"]["statement"], c["times"]["video"], c["photo"], c["estimate"], c["accident_date"]
    NOQ = "시연 자료에 본문이 없어 원문 인용 확인 불가"
    items = [
        {"no": 1, "when": ph["date"], "clock": "", "title": "현장 사진 촬영일", "source": ph["source"], "quote": NOQ, "quote_ok": False},
        {"no": 2, "when": acc, "clock": st["hhmmss"][:5] + "경", "title": "사고 시각(진술·접수)", "source": st["source"],
         "quote": st.get("quote", NOQ), "quote_ok": "quote" in st},
        {"no": 3, "when": "날짜 미기재", "clock": vd["hhmmss"] + " (영상 시계)", "title": "영상 시계 시각", "source": vd["source"], "quote": NOQ, "quote_ok": False},
    ]
    if est.get("date"):
        items.append({"no": 4, "when": est["date"], "clock": "", "title": "수리 견적일", "source": est["source"],
                      "quote": est.get("date_quote", NOQ), "quote_ok": "date_quote" in est})
    gaps = [
        {"after": 1, "text": f"{abs(calc.days_before(ph['date'], acc))}일", "basis": "사진 촬영일과 사고일"},
        {"after": 2, "text": f"{calc.time_gap_minutes(st['hhmmss'], vd['hhmmss'])}분", "basis": "진술·접수 시각과 영상 시계"},
    ]
    if est.get("date"):
        gaps.append({"after": 3, "text": f"{calc.days_between(acc, est['date'])}일", "basis": "사고일과 견적일"})
    nodes = _causemap(c)["nodes"]
    for i in items:
        i["node_ids"] = [n["id"] for n in nodes if n["tl_no"] == i["no"]]
    return {"items": items, "gaps": gaps, "status": "미확정",
            "note": "자료로 정리한 시간 순서이며 책임 판단이 아닙니다. 순서는 원인을 뜻하지 않습니다. 간격은 프로그램(calc.py)이 계산했습니다."}

# 마방: 글 목록은 서버 메모리에만 둔다(서버를 끄면 사라진다). 글쓴이는 저장하지 않는다(익명).
BANG_SECTIONS = ["와글와글", "자료공유", "Q&A", "기타"]
BANG_MAX_TEXT, BANG_MAX_POSTS = 500, 200
_BANG = {
    "와글와글": ["자유롭게 이야기하는 칸입니다. 글쓴이는 표시하지 않습니다."],
    "자료공유": ["도움이 되는 자료의 이름과 얻는 곳을 적는 칸입니다."],
    "Q&A": ["묻고 답하는 칸입니다. 법률 자문이 아니며, 판단은 변호사와 당사자가 합니다."],
    "기타": ["위 세 칸에 맞지 않는 글을 쓰는 칸입니다."],
}
_BANG_POSTS = {s: [{"text": t, "label": "예시 글", "at": ""} for t in ts] for s, ts in _BANG.items()}
_CASE_BANG_POSTS = {}


@router.get("/api/shared/{token}/bang/{section}")
def shared_bang_list(token: str, section: str):
    record = shared_case(token)
    if not record or section not in BANG_SECTIONS:
        raise HTTPException(404, "공유 링크 또는 게시판이 없습니다")
    posts = _CASE_BANG_POSTS.get(record["id"], {}).get(section, [])
    return {"section": section, "posts": list(reversed(posts))}

def _bang(section):
    if section not in BANG_SECTIONS:
        raise HTTPException(404, "없는 칸입니다")
    return _BANG_POSTS[section]

class BangPost(BaseModel):
    text: str


def _case_bang(case_id: str, section: str):
    if section not in BANG_SECTIONS:
        raise HTTPException(404, "없는 칸입니다")
    if not get_created_case(case_id) and not get_case(case_id):
        raise HTTPException(404, "사건이 없습니다")
    return _CASE_BANG_POSTS.setdefault(case_id, {s: [] for s in BANG_SECTIONS})[section]


@router.get("/api/cases/{case_id}/bang")
def case_bang_sections(case_id: str):
    if not get_created_case(case_id) and not get_case(case_id):
        raise HTTPException(404, "사건이 없습니다")
    return {"sections": BANG_SECTIONS, "max_text": BANG_MAX_TEXT,
            "notice": "이 사건의 글만 표시합니다. 시연판이라 서버를 끄면 글이 사라집니다. 실제 사건 자료와 개인정보는 쓰지 마십시오."}


@router.get("/api/cases/{case_id}/bang/{section}")
def case_bang_list(case_id: str, section: str):
    return {"section": section, "posts": list(reversed(_case_bang(case_id, section)))}


@router.post("/api/cases/{case_id}/bang/{section}")
def case_bang_post(case_id: str, section: str, body: BangPost):
    posts = _case_bang(case_id, section)
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "글이 비어 있습니다")
    if len(text) > BANG_MAX_TEXT:
        raise HTTPException(400, f"글은 {BANG_MAX_TEXT}자까지 쓸 수 있습니다")
    if len(posts) >= BANG_MAX_POSTS:
        raise HTTPException(400, "이 칸이 가득 찼습니다")
    from datetime import datetime
    posts.append({"text": text, "label": "새 글", "at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    return {"section": section, "posts": list(reversed(posts))}

@router.get("/api/bang")
def bang_sections():
    return {"sections": BANG_SECTIONS, "max_text": BANG_MAX_TEXT,
            "notice": "시연판입니다. 실제 사건 자료와 개인정보는 쓰지 마십시오. 글쓴이는 표시하지 않으며, 서버를 끄면 글이 사라집니다."}

@router.get("/api/bang/{section}")
def bang_list(section: str):
    return {"section": section, "posts": list(reversed(_bang(section)))}

@router.post("/api/bang/{section}")
def bang_post(section: str, body: BangPost):
    posts = _bang(section)
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "글이 비어 있습니다")
    if len(text) > BANG_MAX_TEXT:
        raise HTTPException(400, f"글은 {BANG_MAX_TEXT}자까지 쓸 수 있습니다")
    if len(posts) >= BANG_MAX_POSTS:
        raise HTTPException(400, "이 칸이 가득 찼습니다")
    from datetime import datetime
    posts.append({"text": text, "label": "새 글", "at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    return {"section": section, "posts": list(reversed(posts))}

@router.get("/api/ai/ping")
def ai_ping():
    """OpenAI 키 시험. 사건 자료를 보내지 않고, 키 값도 돌려주지 않는다."""
    try:
        return llm.check_key()
    except llm.LlmNotConfigured as e:
        raise HTTPException(503, str(e))

class ReadReq(BaseModel):
    doc_no: str


def _case_for_ai(case_id: str):
    c = get_case(case_id)
    if c:
        return c
    if get_created_case(case_id):
        docs, texts = [], {}
        statement = get_case_input(case_id).get("statement")
        if statement:
            docs.append({"no": "input", "name": "입력한 사고 경위"})
            texts["input"] = statement
        for record in list_case_files(case_id):
            if record["mime"] == "text/plain":
                docs.append({"no": record["id"], "name": record["name"]})
                texts[record["id"]] = read_case_file(case_id, record["id"]).decode("utf-8-sig")[:20000]
        if not docs:
            raise HTTPException(409, "사고 경위를 입력하거나 UTF-8 TXT 파일을 올려 주세요")
        return {"kind": "created", "documents": docs, "doc_texts": texts}
    raise HTTPException(404, "사건이 없습니다")

@router.post("/api/cases/{case_id}/ai/read")
def ai_read(case_id: str, body: ReadReq):
    c = _case_for_ai(case_id)
    doc = next((d for d in c["documents"] if d["no"] == body.doc_no), None)
    text = c.get("doc_texts", {}).get(body.doc_no)
    if not doc or not text:
        raise HTTPException(404, "이 자료는 아직 글로 읽을 수 없습니다(시험은 01, 03번만)")
    saved = False
    try:
        res = llm.read_document(text)
    except (llm.LlmNotConfigured, llm.LlmError) as error:
        if c.get("kind") == "created":
            raise HTTPException(503, f"AI 읽기를 사용할 수 없습니다: {error}") from error
        res = {"items": saved_ai.read_items(c, body.doc_no), "rejected": 0, "model": "저장된 결과"}
        saved = True
    source = f"{doc['no']} {doc['name']}"
    return {"doc": source, "model": res["model"], "status": "미확정", "saved": saved,
            "items": [{**i, "source": source} for i in res["items"]], "rejected": res["rejected"],
            "note": (saved_ai.TAG if saved else "") + "AI가 읽은 초안입니다. 원문 인용이 없는 항목은 서버가 버렸습니다. 사람이 [맞음]을 눌러야 확정됩니다. 날짜·금액 계산은 프로그램이 합니다."}

class TypeReq(BaseModel):
    doc_no: str = "01"

@router.post("/api/cases/{case_id}/ai/type")
def ai_type(case_id: str, body: TypeReq):
    c = _case_for_ai(case_id)
    doc = next((d for d in c["documents"] if d["no"] == body.doc_no), None)
    text = c.get("doc_texts", {}).get(body.doc_no)
    if not doc or not text:
        raise HTTPException(404, "이 자료는 아직 글로 읽을 수 없습니다(시험은 01, 03번만)")
    saved = False
    try:
        res = llm.propose_types(text, TYPES)
    except (llm.LlmNotConfigured, llm.LlmError) as error:
        if c.get("kind") == "created":
            raise HTTPException(503, f"AI 유형 제안을 사용할 수 없습니다: {error}") from error
        res = {"candidates": saved_ai.type_candidates(c), "rejected": 0, "rejected_items": [], "model": "저장된 결과"}
        saved = True
    source = f"{doc['no']} {doc['name']}"
    return {"doc": source, "model": res["model"], "status": "미확정", "saved": saved,
            "candidates": [{**i, "source": source} for i in res["candidates"]], "rejected": res["rejected"], "rejected_items": res.get("rejected_items", []),
            "note": (saved_ai.TAG if saved else "") + "AI가 제안한 사고 유형입니다. 순서는 점수나 확률이 아닙니다. 원문 인용이 없거나 목록에 없는 유형은 서버가 버렸습니다. 유형은 사람이 [이 유형으로 확인]을 눌러야 확정됩니다."}

@router.post("/api/cases/{case_id}/ai/ratio")
def ai_ratio(case_id: str, body: TypeReq):
    """A7: AI가 비율 숫자를 제시한다(대표님 결정 2026-12-07). 사람이 [맞음]을 눌러야 확정된다."""
    c = _case_for_ai(case_id)
    doc = next((d for d in c["documents"] if d["no"] == body.doc_no), None)
    text = c.get("doc_texts", {}).get(body.doc_no)
    if not doc or not text:
        raise HTTPException(404, "이 자료는 아직 글로 읽을 수 없습니다(시험은 01, 03번만)")
    if not c.get("ratio_type"):
        return {"doc": f"{doc['no']} {doc['name']}", "model": "—", "status": "미확정", "label": "추정", "candidate": None, "saved": False,
                "why": "이 사건에 맞는 기준표 항목을 아직 확인하지 못했습니다(미확인). 사람이 기준표에서 직접 찾아야 합니다.",
                "source": SOURCE_NAME, "note": "비율을 제시하지 않았습니다. 승패와 결과를 예측하지 않습니다. 최종 판단은 변호사 또는 당사자가 합니다."}
    saved = False
    try:
        res = llm.propose_ratio(text, RATIO_TABLE)
    except (llm.LlmNotConfigured, llm.LlmError):
        res = {"candidate": saved_ai.ratio_candidate(c, case_id, doc["name"]), "why": None, "model": "저장된 결과"}
        saved = True
    ref = find_ratio(case_id)
    cand = res["candidate"]
    if cand and not saved:
        cand["same_as_lookup"] = bool(ref and cand["gap"] == ref["gap"] and cand["eul"] == ref["eul"])
    return {"doc": f"{doc['no']} {doc['name']}", "model": res["model"], "status": "미확정", "label": "추정",
            "candidate": cand, "why": res["why"], "source": SOURCE_NAME, "saved": saved,
            "note": (saved_ai.TAG if saved else "") + "AI가 제시한 추정 비율입니다. 기준표의 기본 비율이며 수정요소는 반영하지 않았습니다. 사건의 결과를 예측하지 않습니다. 사람이 [맞음]을 눌러야 확정되고, 최종 판단은 변호사 또는 당사자가 합니다."}

