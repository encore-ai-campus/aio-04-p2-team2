"""가짜 AI 모드 시연용 가상 사건 4건을 로그인 계정에 만든다. 실제 사건 자료가 아니다.

사용: (backend 폴더에서) ../.venv/Scripts/python.exe scripts/seed_fake_demo.py 닉네임 [팀샘플_닉네임]
- 먼저 앱 화면에서 이메일 로그인과 닉네임 확정을 마친 계정이어야 한다.
- 팀 샘플 교통-01은 두 번째 닉네임 계정에, 나머지 3건은 첫 번째 닉네임 계정에 만든다.
  두 번째 닉네임을 생략하면 4건 모두 첫 번째 계정에 만든다.
- 저장 위치는 루트 .env를 따른다(DMA_LOCAL_DB=1이면 로컬 SQLite, 아니면 SUPABASE_URL DB).
- 사건 자료는 app/data/fake_ai_answers.json에서 읽는다. 만든 뒤 서버를 DMA_FAKE_AI=1로 켜서 본다.
앱을 이 프로세스 안에서 돌려 API로 만든다. 그 계정의 임시 세션을 잠깐 만들고 끝나면 지운다.
DB 접속 정보(.env)를 가진 사람만 돌릴 수 있다.
"""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
ANSWERS = BACKEND / "app" / "data" / "fake_ai_answers.json"
TEAM_SAMPLE = "교통-01"


def _sign_in(auth_store, nickname):
    user = auth_store.user_by_nickname(nickname)
    if not user:
        sys.exit(f"닉네임 '{nickname}' 계정이 없습니다. 앱에서 이메일 로그인과 닉네임 확정을 먼저 해 주세요.")
    identity = {"id": user["id"], "email": user["email"], "email_confirmed_at": "seed",
                "identities": [{"provider": "email"}]}
    access = f"seed-{user['id']}"
    token = auth_store.create_supabase_session(identity, {"access_token": access, "refresh_token": access})
    return user, token, identity


def main(argv):
    if not argv or len(argv) > 2:
        sys.exit(__doc__)
    sys.path.insert(0, str(BACKEND))
    from dotenv import load_dotenv

    load_dotenv(BACKEND.parent / ".env")
    os.environ["DMA_FAKE_AI"] = "1"  # 만드는 동안 실제 AI를 부르지 않는다
    from fastapi.testclient import TestClient

    from app.api.session import AUTH_COOKIE
    from app.db import auth_store
    from app.main import app

    owner_name = argv[0]
    sample_name = argv[1] if len(argv) > 1 else owner_name
    accounts = {name: _sign_in(auth_store, name) for name in {owner_name, sample_name}}
    identities = {f"seed-{user['id']}": identity for user, _, identity in accounts.values()}
    data = json.loads(ANSWERS.read_text(encoding="utf-8"))
    try:
        # 이 프로세스 안에서만, 방금 만든 임시 세션 토큰을 Supabase 확인 없이 통과시킨다
        with patch("app.services.supabase_auth.user", side_effect=lambda access: identities[access]), \
             TestClient(app) as client:
            for case in data["cases"]:
                name = sample_name if case["id"] == TEAM_SAMPLE else owner_name
                client.cookies.set(AUTH_COOKIE, accounts[name][1])
                made = client.post("/api/cases", json={"title": case["title"], "accident_date": case["accident_date"]})
                made.raise_for_status()
                case_id = made.json()["id"]
                # 팀 샘플(교통-01)처럼 입력값 전체가 있으면 그대로 넣는다(견적 항목·사진 날짜 등). 없으면 사고 경위만.
                client.put(f"/api/cases/{case_id}/input", json=case.get("input") or {"statement": case["statement"]}).raise_for_status()
                if case["chart_no"]:
                    client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": case["chart_no"]}).raise_for_status()
                if case["side"]:
                    client.put(f"/api/cases/{case_id}/analysis/ratio/side", json={"side": case["side"]}).raise_for_status()
                print(case["id"], "->", case_id, name)
    finally:
        for _, token, _ in accounts.values():
            auth_store.delete_session(token)


if __name__ == "__main__":
    main(sys.argv[1:])
