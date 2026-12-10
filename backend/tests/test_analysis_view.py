"""analysis_view.build_analysis()가 created_case.case_view()의 [분석 결과] 부분과 같은 결과를 내는지 확인한다.

복사본을 고치기 전의 기준 시험이다. 일부러 고친 뒤에는 고친 부분만 이 시험에서 따로 다룬다.
"""

import os
import tempfile
import unittest
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.db.store import case_snapshot, get_created_case  # noqa: E402
from app.services.analysis_view import build_analysis  # noqa: E402
from app.services.created_case import case_view  # noqa: E402
from tests.login_helper import login  # noqa: E402

KEYS = ("calc", "timeline", "timeline_gaps", "causemap")
STATEMENT = "교차로에서 직진했습니다. 좌회전 차량과 충돌했습니다. 앞 범퍼가 파손됐습니다."


def _client():
    client = TestClient(app)
    login(client)
    return client


class SameResultTest(unittest.TestCase):
    def setUp(self):
        self.client = _client()

    def _case(self, accident_date="2026-12-05", data=None):
        case_id = self.client.post("/api/cases", json={"title": "같은 결과 시험", "accident_date": accident_date}).json()["id"]
        if data is not None:
            self.assertEqual(self.client.put(f"/api/cases/{case_id}/input", json=data).status_code, 200)
        return case_id

    def assertSame(self, case_id):
        record = get_created_case(case_id)
        original = case_view(record)
        copied = build_analysis(record, case_snapshot(case_id))
        self.assertEqual(set(copied), set(KEYS))
        for key in KEYS:
            self.assertEqual(copied[key], original[key], key)
        return original

    def test_empty_case(self):
        view = self.assertSame(self._case())
        self.assertEqual(view["timeline"], [])

    def test_full_input_photo_before_accident(self):
        view = self.assertSame(self._case("2026-11-17", {
            "statement_time": "08:20", "video_time": "08:23", "photo_date": "2026-11-16", "estimate_date": "2026-11-19",
            "statement": STATEMENT, "doc_total": 790000,
            "items": [{"name": "범퍼", "amount": 320000}, {"name": "도장", "amount": 280000}, {"name": "공임", "amount": 140000}]}))
        self.assertEqual(view["calc"]["diff"], 50000)

    def test_photo_after_accident(self):
        # 홍록기 님 예: 사고 12/5, 사진 12/7 → 사고가 먼저 나온다.
        view = self.assertSame(self._case("2026-12-05", {"statement_time": "09:00", "photo_date": "2026-12-07"}))
        self.assertEqual([row["title"] for row in view["timeline"]], ["사고 시각(입력)", "입력한 사진 촬영일"])

    def test_photo_same_day_and_video_only(self):
        self.assertSame(self._case("2026-12-05", {"statement_time": "09:00", "video_time": "09:04", "photo_date": "2026-12-05"}))
        self.assertSame(self._case("2026-12-05", {"video_time": "09:04", "statement": STATEMENT}))

    def test_items_without_document_total(self):
        view = self.assertSame(self._case("2026-12-05", {"items": [{"name": "범퍼", "amount": 100000}]}))
        self.assertIsNone(view["calc"]["diff"])

    def test_confirmed_estimate_and_confirmed_node(self):
        case_id = self._case("2026-11-17", {"statement": STATEMENT, "statement_time": "08:20"})
        self.client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "other"})
        body = "견적일 2026-11-19\n앞 범퍼 교체 320,000원\n도장 280,000원\n합계 600,000원".encode()
        file_id = self.client.post(f"/api/cases/{case_id}/files", content=body,
                                   headers={"X-File-Name": "estimate.txt", "X-Evidence-Code": "E16"}).json()["id"]
        self.assertEqual(self.client.put(f"/api/cases/{case_id}/estimates/{file_id}", json={
            "estimate_date": "2026-11-19", "document_total": 600000,
            "items": [{"name": "앞 범퍼 교체", "amount": 320000}, {"name": "도장", "amount": 280000}]}).status_code, 200)
        node_id = self.assertSame(case_id)["causemap"]["nodes"][0]["id"]
        self.assertEqual(self.client.put(f"/api/cases/{case_id}/causemap/nodes/{node_id}/confirm").status_code, 200)
        view = self.assertSame(case_id)
        self.assertEqual(view["calc"]["source_file_id"], file_id)
        self.assertEqual(view["causemap"]["nodes"][0]["state"], "사용자 확인")


if __name__ == "__main__":
    unittest.main()
