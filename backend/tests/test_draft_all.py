"""[AI 초안 만들기] 한 번에 실행 시험. 키 없이 규칙 기반으로 돈다."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))
os.environ["LLM_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.agents import timeband_agent  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analysis_memory  # noqa: E402
from tests.login_helper import login  # noqa: E402


class DraftAllTest(unittest.TestCase):
    def setUp(self):
        analysis_memory.clear()
        self.client = TestClient(app)
        login(self.client)
        self.case_id = self.client.post("/api/cases", json={"title": "한 번에", "accident_date": "2026-12-05"}).json()["id"]
        self.url = f"/api/cases/{self.case_id}/analysis/draft-all"

    def test_no_statement_skips_both(self):
        steps = self.client.post(self.url).json()["steps"]
        self.assertEqual([(s["key"], s["status"]) for s in steps],
                         [("timeband", "건너뜀"), ("causemap", "건너뜀"), ("scene", "건너뜀"), ("chart_candidates", "건너뜀"),
                          ("ratio_ai", "건너뜀")])

    def test_runs_both_in_button_order(self):
        self.client.put(f"/api/cases/{self.case_id}/input", json={
            "statement": "2026-12-05 08:40 교차로에서 직진하던 중 좌회전 차량과 부딪쳤습니다. 이후 경찰에 신고했습니다."})
        steps = self.client.post(self.url).json()["steps"]
        self.assertEqual([(s["name"], s["status"]) for s in steps],
                         [("타임밴드", "완료"), ("사고 경위 맵", "완료"), ("사고 그림", "완료"), ("도표 후보", "완료"),
                          ("과실비율 추정", "건너뜀")])
        self.assertTrue(all(s.get("method") != "AI" for s in steps))  # 키가 없으므로 규칙 기반
        self.assertIn("사고 유형", steps[3]["message"])  # 도표를 고르지 않아 도표 후보 없음
        self.assertIn("사고 유형", steps[4]["message"])
        self.client.put(f"/api/cases/{self.case_id}/selected-chart", json={"chart_no": "차3-6"})
        steps = self.client.post(self.url).json()["steps"]
        self.assertIn("도표 후보 1건", steps[3]["message"])  # 키가 없으면 [자료 추천] 도표만 후보
        self.assertEqual(steps[4]["status"], "건너뜀")
        self.assertIn("AI 키가 없어", steps[4]["message"])  # 키 없이 숫자를 지어내지 않는다
        view = self.client.get(f"/api/cases/{self.case_id}/analysis").json()
        self.assertTrue(view["timeband_ai"]["total"] >= 1 and view["causemap_ai"]["total"] >= 1)
        self.assertEqual(view["timeband_ai"]["confirmed"] + view["causemap_ai"]["confirmed"], 0)

    def test_last_run_report_stays_for_reopened_screen(self):
        # 탭을 옮겼다 돌아와 화면을 다시 열어도 마지막 진행 보고가 남는다.
        base = f"/api/cases/{self.case_id}/analysis"
        self.assertIsNone(self.client.get(base).json()["last_run"])
        self.client.put(f"/api/cases/{self.case_id}/input", json={"statement": "2026-12-05 08:40 교차로에서 부딪쳤습니다."})
        steps = self.client.post(self.url).json()["steps"]
        self.assertEqual(self.client.get(base).json()["last_run"], steps)
        steps = self.client.post(f"{base}/restore-previous").json()["steps"]  # [이전으로]도 진행 보고를 바꾼다
        self.assertEqual(self.client.get(base).json()["last_run"], steps)

    def test_shared_map_exposes_generated_draft_for_read_only_view(self):
        self.client.put(f"/api/cases/{self.case_id}/input", json={"statement": "교차로에서 직진하다 좌회전 차량과 충돌했습니다."})
        self.assertEqual(self.client.post(self.url).status_code, 200)
        token = self.client.post(f"/api/cases/{self.case_id}/share-links", json={"label": "검토자"}).json()["token"]
        response = TestClient(app).get(f"/api/shared/{token}/analysis/map")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["causemap_ai"]["nodes"])
        self.assertIn("scene", response.json())

    def test_one_failure_does_not_stop_the_other(self):
        self.client.put(f"/api/cases/{self.case_id}/input", json={"statement": "2026-12-05 교차로에서 부딪쳤습니다."})
        with mock.patch.object(timeband_agent, "run", side_effect=RuntimeError("secret-key-xyz")):
            steps = self.client.post(self.url).json()["steps"]
        self.assertEqual([s["status"] for s in steps], ["실패", "완료", "완료", "완료", "건너뜀"])
        self.assertNotIn("secret-key-xyz", steps[0]["message"])

    def test_other_account_cannot_run(self):
        other = TestClient(app)
        login(other, "user2")
        self.assertEqual(other.post(self.url).status_code, 403)


if __name__ == "__main__":
    unittest.main()
