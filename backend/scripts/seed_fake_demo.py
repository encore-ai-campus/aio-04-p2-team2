"""가짜 AI 모드 시연용 가상 사건 4건을 켜져 있는 시험 서버에 만든다. 실제 사건 자료가 아니다.

사용: (backend 폴더에서) ../.venv/Scripts/python.exe scripts/seed_fake_demo.py http://127.0.0.1:8001
개발용 계정 dev1(테스트 사용자 1)로 만든다. 사건 자료는 app/data/fake_ai_answers.json에서 읽는다.
"""

import json
import sys
from pathlib import Path

import httpx

ANSWERS = Path(__file__).resolve().parents[1] / "app" / "data" / "fake_ai_answers.json"


def main(base):
    data = json.loads(ANSWERS.read_text(encoding="utf-8"))
    with httpx.Client(base_url=base, timeout=20) as client:
        client.put("/api/session", json={"account_id": "dev1"}).raise_for_status()
        for case in data["cases"]:
            case_id = client.post("/api/cases", json={"title": case["title"], "accident_date": case["accident_date"]}).json()["id"]
            # 팀 샘플(교통-01)처럼 입력값 전체가 있으면 그대로 넣는다(견적 항목·사진 날짜 등). 없으면 사고 경위만.
            client.put(f"/api/cases/{case_id}/input", json=case.get("input") or {"statement": case["statement"]}).raise_for_status()
            if case["chart_no"]:
                client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": case["chart_no"]}).raise_for_status()
            if case["side"]:
                client.put(f"/api/cases/{case_id}/analysis/ratio/side", json={"side": case["side"]}).raise_for_status()
            print(case["id"], "->", case_id)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001")
