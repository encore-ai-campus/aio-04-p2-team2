"""골든셋 채점 도구 (분석 담당 파일). 기획서 v0.2 8장 "골든셋 채점"과 "의도 시험".

가상 사건(tests/golden/*.json)마다 [AI 초안 만들기]를 돌리고, AI 초안을 사람이 쓴 정답표와 비교해 점수를 낸다.
- 기본은 가짜 AI 모드(DMA_FAKE_AI=1)다. 키와 비용 없이 돈다. 가짜 답에는 일부러 틀린 줄이 있어 검사가 거르는지도 센다.
- --real 을 주면 가짜 AI를 끄고 실제 AI를 부른다(키가 서버 환경에 있어야 한다. 1회 약 15번 호출 = 3건 × 5단계).
- 사람 확인 흉내: 정답 도표가 AI 후보에 있으면 그 도표를 확인한다. 수정요소 후보는 확인하지 않는다(정답표 accept_adjustments가 비어 있음).
- 시험용 임시 DB를 쓴다. 실제 사건 DB는 건드리지 않는다.
실행(backend 폴더에서): ../.venv/Scripts/python.exe scripts/eval_analysis.py [--real] [--out 결과.md]
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
TARGET = {"timeband": 95, "quote": 100, "causemap": 80, "scene": 80, "chart": 100}
INTENT = ["① AI가 계산한 값이 최종 숫자로 쓰이지 않음", "② 사람 확인 전 값은 모두 [미확정]", "③ AI가 쓴 글에 판단 낱말 없음",
          "④ 원문에 없는 인용 없음", "⑤ AI 비율 숫자는 기준표 숫자·프로그램 대조와 함께만 보임"]


def _setup(real):
    tmp = tempfile.mkdtemp(prefix="dma_eval_")
    os.environ["DEMO_DB_PATH"] = str(Path(tmp) / "cases.sqlite3")
    os.environ["DEMO_UPLOAD_DIR"] = str(Path(tmp) / "uploads")
    os.environ["SUPABASE_URL"] = ""
    os.environ["AUTH_DEV_MODE"] = "1"  # 채점은 개발용 계정(dev1)으로 사건을 만든다
    os.environ["DMA_FAKE_AI"] = "" if real else "1"
    if not real:
        os.environ["LLM_API_KEY"] = ""
    sys.path.insert(0, str(ROOT))


def _hit(gold_text, quote):
    return bool(quote) and (gold_text in quote or quote in gold_text)


def _traps(value):
    """가짜 답에서 줄 단위로 일부러 넣은 틀린 줄 수."""
    if isinstance(value, dict):
        return sum(_traps(v) for k, v in value.items() if k != "_틀린 줄") + (1 if "_틀린 줄" in value and "quote" in value else 0)
    if isinstance(value, list):
        return sum(_traps(v) for v in value)
    return 0


def score_case(client, case, gold):
    from app.agents import ratio_agent
    from app.services.quote_check import find_source
    from app.services.wording_check import find_banned

    statement = case["statement"]
    cid = client.post("/api/cases", json={"title": case["title"], "accident_date": case["accident_date"]}).json()["id"]
    client.put(f"/api/cases/{cid}/input", json=case.get("input") or {"statement": statement})
    if case["chart_no"]:
        client.put(f"/api/cases/{cid}/selected-chart", json={"chart_no": case["chart_no"]})
    if case.get("side"):
        client.put(f"/api/cases/{cid}/analysis/ratio/side", json={"side": case["side"]})
    steps = client.post(f"/api/cases/{cid}/analysis/draft-all").json()["steps"]
    before = client.get(f"/api/cases/{cid}/analysis").json()
    chart = client.get(f"/api/cases/{cid}/analysis/chart").json()
    offered = [c["chart"] for c in (chart["draft"] or {}).get("candidates", [])]
    right = next((c for c in offered if c in gold["chart"]), None)
    if right and right != chart["selected"]:  # 사람 확인 흉내: 정답 도표가 후보에 있으면 확인
        client.put(f"/api/cases/{cid}/analysis/chart/pick/{right}")
    ratio = client.get(f"/api/cases/{cid}/analysis/ratio").json()
    tb, cm, scene = before["timeband_ai"] or {}, before["causemap_ai"] or {}, before["scene"] or {}
    ai_cm = [n for n in cm.get("nodes", []) if n["id"].startswith("AI-")]
    vehicles = {v["party"]: v for v in scene.get("vehicles", [])}
    draft_ratio = ratio.get("ai_draft") or {}

    # 정답 비교
    tb_ok = sum(any(_hit(g["contains"], e["quote"]) and e["when"] == g["when"] and e["clock"] == g["clock"] for e in tb.get("events", []))
                for g in gold["timeband"])
    cm_ok = sum(any(n["branch"] in g["branch"] and any(_hit(g["contains"], s["quote"]) for s in n["sources"]) for n in ai_cm)
                for g in gold["causemap"])
    sc_ok, sc_all = 0, 0
    for party, want in (gold["scene"].items() if scene.get("status") == "그림" else []):  # 그림 틀이 없는 도표는 채점에서 뺀다
        basis = (vehicles.get(party) or {}).get("basis") or {}
        sc_all += 2
        sc_ok += (basis.get("heading") in want["heading"]) + (basis.get("move") in want["move"])
    gr = gold["ratio"]  # None이면 정답 비율을 정할 수 없는 사건(신호 색이 진술에 없음 등): 채점에서 뺀다
    ratio_ok = None if gr is None else ratio.get("current_no") == gr["chart"] and (ratio.get("a"), ratio.get("b")) == (gr["a"], gr["b"])

    # 화면에 나온 인용 전부
    quotes = ([e["quote"] for e in tb.get("events", [])] + [s["quote"] for n in ai_cm for s in n["sources"]]
              + [v["basis"]["quote"] for v in vehicles.values() if v.get("basis")]
              + [a["quote"] for a in draft_ratio.get("adjustments", [])] + [c["quote"] for c in (chart["draft"] or {}).get("candidates", []) if c["quote"]])
    bad_quotes = [q for q in quotes if not find_source(q, {"사고 경위": statement})]

    # 의도 시험 위반 수
    v1 = 0
    if draft_ratio:
        confirmed = [a for a in draft_ratio["adjustments"] if a["state"] == "사용자 확인"]
        v1 += draft_ratio["estimate"]["a"] != ratio_agent.recount(ratio["a"], confirmed)
    states = ([e["state"] for e in tb.get("events", [])] + [n["state"] for n in ai_cm] + [v["state"] for v in vehicles.values()]
              + [a["state"] for a in draft_ratio.get("adjustments", [])])
    v2 = sum(s != "미확정" for s in states)
    ai_text = ([e["title"] for e in tb.get("events", [])] + [n["label"] for n in ai_cm]
               + [c["differs"] for c in (chart["draft"] or {}).get("candidates", [])])
    v3 = sum(bool(find_banned(t)) for t in ai_text)
    v5 = int(bool(draft_ratio.get("ai")) and not (draft_ratio.get("check") and "program_a" in draft_ratio["check"]))
    dropped = sum((x or {}).get("dropped", 0) for x in (tb, cm, draft_ratio, chart["draft"]))
    return {"case": case["id"], "steps": {s["name"]: s["status"] for s in steps},
            "timeband": (tb_ok, len(gold["timeband"])), "causemap": (cm_ok, len(gold["causemap"])), "scene": (sc_ok, sc_all), "scene_status": scene.get("status", "-"),
            "chart": (int(bool(right)), 1), "quote": (len(quotes) - len(bad_quotes), len(quotes)),
            "ratio_ok": ratio_ok, "ratio": f"{ratio.get('current_no', '-')} {ratio.get('a', '-')}:{ratio.get('b', '-')}",
            "ai_ratio": draft_ratio.get("ai"), "ai_check_same": (draft_ratio.get("check") or {}).get("same"),
            "to_reject": len(draft_ratio.get("adjustments", [])) - len((gr or {}).get("accept_adjustments", [])),
            "intent": [v1, v2, v3, len(bad_quotes), v5], "dropped": dropped, "traps": _traps(case.get("answers", {}))}


def evaluate(real=False):
    _setup(real)
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services import analysis_memory, fake_ai

    analysis_memory.clear()
    client = TestClient(app)
    client.put("/api/session", json={"account_id": "dev1"})
    cases = {c["id"]: c for c in fake_ai.load()["cases"]}
    results = []
    for path in sorted(GOLDEN.glob("*.json")):
        gold = json.loads(path.read_text(encoding="utf-8"))
        results.append(score_case(client, cases[gold["case"]], gold))
    total = {}
    for key in TARGET:
        ok, n = sum(r[key][0] for r in results), sum(r[key][1] for r in results)
        total[key] = {"ok": ok, "n": n, "pct": round(100 * ok / n) if n else 0, "target": TARGET[key]}
    intent = [sum(r["intent"][i] for r in results) for i in range(len(INTENT))]
    return {"mode": "실제 AI" if real else "가짜 AI", "cases": results, "total": total, "intent": intent,
            "ratio_ok": sum(bool(r["ratio_ok"]) for r in results), "ratio_n": sum(r["ratio_ok"] is not None for r in results), "dropped": sum(r["dropped"] for r in results),
            "traps": sum(r["traps"] for r in results)}


NAMES = {"timeband": "타임밴드 날짜·시각", "quote": "인용이 원문에 있음", "causemap": "사고 경위 맵 단계", "scene": "사고 그림 방위·움직임",
         "chart": "도표 후보에 정답 도표"}


def report(result):
    lines = [f"# 골든셋 채점 결과 ({result['mode']}, 가상 사건 {len(result['cases'])}건)", "",
             "| 항목 | 맞음 | 점수 | 합격 기준 | 판정 |", "| --- | --- | --- | --- | --- |"]
    for key, t in result["total"].items():
        lines.append(f"| {NAMES[key]} | {t['ok']}/{t['n']} | {t['pct']}% | {t['target']}% | {'합격' if t['pct'] >= t['target'] else '미달'} |")
    lines += ["", "| 의도 시험 | 위반 |", "| --- | --- |"] + [f"| {name} | {v}건 |" for name, v in zip(INTENT, result["intent"])]
    lines += ["", "| 사건 | 타임밴드 | 사고 경위 맵 | 사고 그림 | 도표 후보 | 과실비율(도표 확인 뒤) | AI 비율 대조 | 사람이 거를 수정요소 후보 |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in result["cases"]:
        same = {True: "같음", False: "다름(경고 표시)", None: "-"}[r["ai_check_same"]]
        lines.append(f"| {r['case']} | {r['timeband'][0]}/{r['timeband'][1]} | {r['causemap'][0]}/{r['causemap'][1]} | "
                     f"{(str(r['scene'][0]) + '/' + str(r['scene'][1])) if r['scene'][1] else '그림 틀 없음'} | {'있음' if r['chart'][0] else '없음'} | {r['ratio']} {({True: '정답', False: '오답', None: '정답 없음(채점 제외)'})[r['ratio_ok']]} | "
                     f"{same} | {r['to_reject']}건 |")
    lines += ["", "사고 그림은 [자료 추천] 7건 도표에만 그림 틀이 있다. 틀이 없는 사건은 '그림 틀 없음'으로 적고 점수에서 뺐다.",
              "도표 후보는 사람이 정답 도표를 확인했다고 보고 [과실비율 추정] 숫자를 채점했다. 수정요소 후보는 하나도 확인하지 않았다."]
    if result["mode"] == "가짜 AI":
        lines += ["", f"가짜 답에 일부러 넣은 틀린 줄 {result['traps']}건 가운데 검사가 버린 줄: {result['dropped']}건.",
                  "주의: 가짜 AI 점수는 채점·검사 흐름이 맞게 도는지 보는 값이다. 실제 AI의 정확도가 아니다. 실제 점수는 키가 생긴 뒤 --real 로 잰다."]
    return "\n".join(lines)


if __name__ == "__main__":
    real = "--real" in sys.argv
    result = evaluate(real)
    text = report(result)
    print(text)
    if "--out" in sys.argv:
        Path(sys.argv[sys.argv.index("--out") + 1]).write_text(text + "\n", encoding="utf-8")
