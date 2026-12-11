"""가짜 AI 모드 시험. 미리 써 둔 답이 실제 검사(인용 검증, 금지어, 대조)를 그대로 거치는지 본다."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import analysis_memory, fake_ai  # noqa: E402
from tests.login_helper import login  # noqa: E402

CASES = {c["id"]: c for c in fake_ai.load()["cases"]}
FAKE = {"DMA_FAKE_AI": "1", "LLM_API_KEY": ""}


class FakeAiTest(unittest.TestCase):
    def setUp(self):
        analysis_memory.clear()
        self.client = TestClient(app)
        login(self.client)

    def _case(self, key):
        case = CASES[key]
        case_id = self.client.post("/api/cases", json={"title": case["title"], "accident_date": case["accident_date"]}).json()["id"]
        self.client.put(f"/api/cases/{case_id}/input", json={"statement": case["statement"]})
        self.client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": case["chart_no"]})
        if case["side"]:
            self.client.put(f"/api/cases/{case_id}/analysis/ratio/side", json={"side": case["side"]})
        with mock.patch.dict(os.environ, FAKE):
            steps = self.client.post(f"/api/cases/{case_id}/analysis/draft-all").json()
        return case_id, steps, self.client.get(f"/api/cases/{case_id}/analysis").json()

    def test_off_by_default(self):
        with mock.patch.dict(os.environ, {"DMA_FAKE_AI": ""}):
            self.assertFalse(self.client.get("/api/analysis/mode").json()["fake_ai"])
        with mock.patch.dict(os.environ, FAKE):
            self.assertTrue(self.client.get("/api/analysis/mode").json()["fake_ai"])

    def test_case_001_drops_bad_lines(self):
        _, result, view = self._case("가상-001")
        self.assertTrue(result["fake_ai"])
        self.assertEqual([s["status"] for s in result["steps"]], ["완료"] * 5)
        self.assertTrue(all(s["method"] == "AI" for s in result["steps"]))
        self.assertEqual((view["causemap_ai"]["total"], view["causemap_ai"]["dropped"]), (6, 1))  # 판단 낱말 줄을 버림
        guessed = [e for e in view["timeband_ai"]["events"] if e["certainty"] != "적힌 날짜"]
        self.assertEqual(len(guessed), 1)  # 날짜가 글에 없는 '보험사 전화 접수'는 추정 시점
        ai = view["ratio"]["ai_draft"]
        self.assertEqual((len(ai["adjustments"]), ai["dropped"], ai["check"]["same"]), (1, 1, True))
        scene = view["scene"]
        self.assertEqual((scene["rotation"], scene["north_known"], scene["notes"]), (270, True, []))

    def test_case_02_number_mismatch(self):
        _, result, view = self._case("교통-02")
        ai = view["ratio"]["ai_draft"]
        self.assertEqual((ai["ai"]["gap"], ai["check"]["same"], ai["check"]["program_b"]), (20, False, 30))
        self.assertEqual(ai["estimate"]["gap"], 0)  # 사람이 확인하기 전 추정 비율은 기본 비율(갑 = 앞차 B, 0)

    def test_case_03_chart_not_in_list(self):
        _, result, view = self._case("교통-03")
        self.assertEqual([s["status"] for s in result["steps"]], ["완료", "완료", "완료", "완료", "건너뜀"])
        self.assertEqual(view["causemap_ai"]["dropped"], 1)  # 사건 자료에 없는 인용을 버림
        self.assertEqual((view["ratio"]["status"], view["scene"]["status"]), ("기준표 없음", "도표 없음"))

    def test_unknown_case_falls_back_to_rules(self):
        case_id = self.client.post("/api/cases", json={"title": "다른 사건", "accident_date": "2026-12-01"}).json()["id"]
        self.client.put(f"/api/cases/{case_id}/input", json={"statement": "2026-12-01 09:00 주차장에서 접촉했습니다."})
        with mock.patch.dict(os.environ, FAKE):
            steps = self.client.post(f"/api/cases/{case_id}/analysis/draft-all").json()["steps"]
        self.assertEqual(steps[0]["method"], "규칙 기반")


if __name__ == "__main__":
    unittest.main()
