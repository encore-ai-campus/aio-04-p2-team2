"""analysis_view.build_analysis()의 계산표가 created_case.case_view()와 같은지, 그리고 타임라인 구성을 확인한다."""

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

KEYS = ("calc",)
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
        # 사고 시각을 넣지 않아도 사고일은 늘 타임라인에 있다
        self.assertEqual([(row["key"], row["when"], row["clock"]) for row in view["timeline"]], [("accident", "2026-12-05", "")])

    def test_full_input_with_estimate(self):
        view = self.assertSame(self._case("2026-11-17", {
            "accident_time": "08:20", "estimate_date": "2026-11-19",
            "statement": STATEMENT, "doc_total": 790000,
            "items": [{"name": "범퍼", "amount": 320000}, {"name": "도장", "amount": 280000}, {"name": "공임", "amount": 140000}]}))
        self.assertEqual(view["calc"]["diff"], 50000)

    def test_accident_time_on_timeline(self):
        view = self.assertSame(self._case("2026-12-05", {"accident_time": "09:00"}))
        self.assertEqual([(row["title"], row["clock"]) for row in view["timeline"]], [("사고 발생", "09:00")])

    def test_without_accident_time(self):
        view = self.assertSame(self._case("2026-12-05", {"statement": STATEMENT}))
        self.assertEqual([(row["title"], row["clock"]) for row in view["timeline"]], [("사고 발생", "")])
        self.assertTrue(all(node["tl_no"] == 1 for node in view["causemap"]["nodes"] if node["branch"] != "사고 후"))

    def test_accident_time_near_midnight(self):
        view = self.assertSame(self._case("2026-12-05", {
            "accident_time": "23:55", "statement": STATEMENT}))
        self.assertEqual(view["timeline"][0]["clock"], "23:55")

    def test_items_without_document_total(self):
        view = self.assertSame(self._case("2026-12-05", {"items": [{"name": "범퍼", "amount": 100000}]}))
        self.assertIsNone(view["calc"]["diff"])

    def test_confirmed_estimate_and_confirmed_node(self):
        case_id = self._case("2026-11-17", {"statement": STATEMENT, "accident_time": "08:20"})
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
        response = self.client.delete(f"/api/cases/{case_id}/causemap/nodes/{node_id}/confirm")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["state"], "미확정")
        self.assertEqual(self.assertSame(case_id)["causemap"]["nodes"][0]["state"], "미확정")


if __name__ == "__main__":
    unittest.main()
