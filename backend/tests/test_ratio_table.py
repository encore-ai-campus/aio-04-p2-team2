"""[과실비율 추정] 기준표 기본 비율 시험. AI를 쓰지 않는다."""

import os
import tempfile
import unittest
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import analysis_memory  # noqa: E402
from app.services.chart_analysis import CHARTS  # noqa: E402
from app.services.ratio_table import TABLE, base_ratio  # noqa: E402
from tests.login_helper import login  # noqa: E402


class TableTest(unittest.TestCase):
    def test_every_team_chart_has_a_row(self):
        # [자료 추천]에서 고를 수 있는 도표 7건이 모두 기준표에 있어야 한다.
        self.assertEqual({chart["no"] for chart in CHARTS}, set(TABLE))
        for row in TABLE.values():
            self.assertEqual(sum(row["ratio"]), 100)
            self.assertTrue(row["page"] > 0 and row["title"] and row["a"] and row["b"])

    def test_side_turns_a_b_into_gap_eul(self):
        self.assertEqual((base_ratio("245", "A")["gap"], base_ratio("245", "A")["eul"]), (80, 20))
        self.assertEqual((base_ratio("245", "B")["gap"], base_ratio("245", "B")["eul"]), (20, 80))
        self.assertNotIn("gap", base_ratio("245"))
        self.assertEqual(base_ratio("245")["current_no"], "차42-1")

    def test_no_chart_or_unknown_chart(self):
        self.assertEqual(base_ratio("")["status"], "도표 미선택")
        self.assertEqual(base_ratio("other")["status"], "기준표 없음")


class ApiTest(unittest.TestCase):
    def test_ratio_follows_selected_chart_and_side(self):
        analysis_memory.clear()
        client = TestClient(app)
        login(client)
        case_id = client.post("/api/cases", json={"title": "비율", "accident_date": "2026-12-05"}).json()["id"]
        base = f"/api/cases/{case_id}/analysis"
        self.assertEqual(client.get(base).json()["ratio"]["status"], "도표 미선택")
        client.put(f"/api/cases/{case_id}/input", json={"statement": "교차로에서 직진 중 좌회전 차량과 충돌했습니다."})
        self.assertEqual(client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "차3-6"}).status_code, 200)
        ratio = client.get(base).json()["ratio"]
        self.assertEqual((ratio["a"], ratio["b"], ratio["page"], ratio["our_side"]), (0, 100, 198, ""))
        self.assertIn("확정 비율이 아닙니다", ratio["notice"])
        picked = client.put(f"{base}/ratio/side", json={"side": "B"}).json()
        self.assertEqual((picked["gap"], picked["eul"]), (100, 0))
        self.assertEqual(client.put(f"{base}/ratio/side", json={"side": "C"}).status_code, 422)

        # 공유 화면: 계정 없이 링크로 읽기만 한다. 담당자가 고른 갑의 자리(B)가 그대로 보인다.
        token = client.post(f"/api/cases/{case_id}/share-links").json()["token"]
        guest = TestClient(app)
        shared = guest.get(f"/api/shared/{token}/analysis/ratio").json()
        self.assertEqual((shared["our_side"], shared["gap"], shared["eul"]), ("B", 100, 0))
        self.assertEqual(guest.get("/api/shared/없는토큰/analysis/ratio").status_code, 404)
        self.assertEqual(guest.put(f"{base}/ratio/side", json={"side": "A"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
