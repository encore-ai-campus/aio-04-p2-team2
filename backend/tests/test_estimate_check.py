"""[계산표·추정 손해액] 사건 자료 대조와 추정 손해액 표 시험. AI를 쓰지 않는다."""

import os
import tempfile
import unittest
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.estimate_check import amount_written, check_items, damage_table  # noqa: E402
from tests.login_helper import login  # noqa: E402

TEXT = "견적일 2026-12-09\n앞 범퍼 교체 320,000원\n도장 28만원\n합계 600,000원"


def _calc(items, doc_total, file_id="F1"):
    return {"items": items, "doc_total": doc_total, "recount": sum(i["amount"] for i in items), "source_file_id": file_id}


class UnitTest(unittest.TestCase):
    def test_amount_forms(self):
        self.assertTrue(amount_written(TEXT, 320000))
        self.assertTrue(amount_written(TEXT, 280000))  # 28만원
        self.assertTrue(amount_written("합계 600000원", 600000))
        self.assertFalse(amount_written(TEXT, 32000))

    def test_item_states(self):
        result = check_items(_calc([{"name": "앞 범퍼 교체", "amount": 320000}, {"name": "도장 작업", "amount": 280000},
                                    {"name": "공임", "amount": 99000}], 600000), TEXT)
        self.assertEqual([row["state"] for row in result["items"]], ["사건 자료에 있음", "금액만 있음", "사건 자료에서 못 찾음"])
        self.assertEqual((result["found"], result["total"], result["doc_total_state"]), (1, 3, "사건 자료에 있음"))

    def test_no_text_and_no_calc(self):
        result = check_items(_calc([{"name": "범퍼", "amount": 1}], None, file_id=None), "")
        self.assertEqual((result["items"][0]["state"], result["doc_total_state"]), ("사건 자료 글 없음", "미입력"))
        self.assertIn("직접 입력", result["note"])
        self.assertIsNone(check_items(None, TEXT))

    def test_damage_table(self):
        table = damage_table(_calc([{"name": "범퍼", "amount": 320000}], None))
        self.assertEqual([(r["name"], r["amount"]) for r in table["rows"]], [("수리비", 320000), ("대차료", None), ("휴차료", None), ("치료비", None)])
        self.assertEqual(table["sum"], 320000)
        self.assertIsNone(damage_table(None)["sum"])


class ApiTest(unittest.TestCase):
    def test_confirmed_estimate_is_checked_against_file(self):
        client = TestClient(app)
        login(client)
        case_id = client.post("/api/cases", json={"title": "계산표 대조", "accident_date": "2026-12-05"}).json()["id"]
        base = f"/api/cases/{case_id}/analysis"
        empty = client.get(base).json()["calc_check"]
        self.assertIsNone(empty["check"])
        self.assertEqual(empty["damage"]["rows"][0]["state"], "자료 없음")

        client.put(f"/api/cases/{case_id}/input", json={"statement": "앞 범퍼가 파손됐습니다."})
        client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "other"})
        file_id = client.post(f"/api/cases/{case_id}/files", content=TEXT.encode(),
                              headers={"X-File-Name": "estimate.txt", "X-Evidence-Code": "E16"}).json()["id"]
        self.assertEqual(client.put(f"/api/cases/{case_id}/estimates/{file_id}", json={
            "estimate_date": "2026-12-09", "document_total": 600000,
            "items": [{"name": "앞 범퍼 교체", "amount": 320000}, {"name": "도장", "amount": 280000}]}).status_code, 200)
        result = client.get(base).json()["calc_check"]
        self.assertEqual([row["state"] for row in result["check"]["items"]], ["사건 자료에 있음", "사건 자료에 있음"])
        self.assertEqual(result["check"]["doc_total_state"], "사건 자료에 있음")
        self.assertEqual(result["damage"]["sum"], 600000)


if __name__ == "__main__":
    unittest.main()
