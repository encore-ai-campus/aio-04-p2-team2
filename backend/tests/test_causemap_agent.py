"""A3 근인 후보 에이전트([근인맵] AI 초안) 시험. 실제 OpenAI는 부르지 않는다(가짜 응답 또는 키 없음)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.agents import causemap_agent as agent  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analysis_llm, analysis_memory  # noqa: E402

STATEMENT = "신호등 없는 교차로였습니다. 저는 직진했습니다. 좌회전 차량과 충돌했습니다. 앞 범퍼가 파손됐습니다."
FILES = [{"id": "F1", "name": "front.jpg", "title": "", "evidence_code": "E05", "sha256": "a"}]
NO_KEY = {"LLM_API_KEY": ""}


class FakeAiTest(unittest.TestCase):
    def run_with(self, rows):
        with patch.object(analysis_llm, "ask_json", return_value={"nodes": rows}):
            return agent.run(STATEMENT, "2026-12-05", "08:20", FILES)

    def test_ai_rows_are_checked_by_program(self):
        result = self.run_with([
            {"branch": "충돌", "label": "좌회전 차량과 충돌", "quote": "좌회전 차량과 충돌했습니다.", "evidence": ["E01", "E05", "E77"]},
            {"branch": "직접 행위", "label": "갑 차 직진", "quote": "저는 직진했습니다.", "evidence": ["E24"]},
            {"branch": "사고 전", "label": "신호 없는 교차로", "quote": "신호등 없는 교차로였습니다.", "evidence": ["E06"]},
            {"branch": "사고 후 손해", "label": "앞 범퍼 파손", "quote": "앞 범퍼가 파손됐습니다.", "evidence": []},
            {"branch": "충돌", "label": "중복", "quote": "좌회전  차량과 충돌했습니다.", "evidence": []},
            {"branch": "충돌", "label": "상대 과실 충돌", "quote": "좌회전 차량과 충돌했습니다", "evidence": []},
            {"branch": "원인", "label": "없는 가지", "quote": "저는 직진했습니다.", "evidence": []},
            {"branch": "직접 행위", "label": "지어낸 일", "quote": "상대가 신호를 위반했습니다.", "evidence": []},
        ])
        self.assertEqual(result["method"], "AI")
        nodes = result["nodes"]
        # 문장 순서로 정렬, 같은 인용은 하나로
        self.assertEqual([(n["branch"], n["label"]) for n in nodes], [
            ("사고 전", "신호 없는 교차로"), ("직접 행위", "갑 차 직진"), ("충돌", "좌회전 차량과 충돌"), ("사고 후 손해", "앞 범퍼 파손")])
        self.assertEqual(result["dropped"], 3)  # 판단 낱말 1, 없는 가지 1, 지어낸 인용 1
        hit = nodes[2]
        # 목록 밖 번호 E77은 버림, 올린 파일이 있는 E05는 파일과 연결
        self.assertEqual([(e["no"], e["status"]) for e in hit["evidence"]], [("E01", "확인 필요"), ("E05", "업로드 · 내용 대조 전")])
        self.assertEqual(hit["evidence"][1]["file_id"], "F1")
        self.assertEqual(hit["sources"], [{"doc": "사고 경위", "quote": "좌회전 차량과 충돌했습니다.", "ok": True}])
        self.assertTrue(all(n["id"].startswith("AI-") for n in nodes))

    def test_no_key_uses_word_rules(self):
        with patch.dict(os.environ, NO_KEY):
            result = agent.run(STATEMENT, "2026-12-05", "08:20", FILES)
        self.assertEqual(result["method"], "규칙 기반")
        self.assertTrue(result["nodes"])
        self.assertTrue(all(n["branch"] in agent.BRANCHES for n in result["nodes"]))

    def test_no_statement(self):
        with self.assertRaises(ValueError):
            agent.run("  ", "2026-12-05", "", [])


class CausemapApiTest(unittest.TestCase):
    def setUp(self):
        analysis_memory.clear()
        self.client = TestClient(app)
        self.client.put("/api/session", json={"account_id": "dev1"})
        self.case_id = self.client.post("/api/cases", json={"title": "근인맵 AI", "accident_date": "2026-12-05"}).json()["id"]
        self.base = f"/api/cases/{self.case_id}/analysis"

    def test_draft_confirm_and_stale(self):
        self.assertIsNone(self.client.get(self.base).json()["causemap_ai"])
        self.assertEqual(self.client.post(f"{self.base}/causemap/draft").status_code, 409)
        self.client.put(f"/api/cases/{self.case_id}/input", json={"statement": STATEMENT, "statement_time": "08:20"})
        with patch.dict(os.environ, NO_KEY):
            body = self.client.post(f"{self.base}/causemap/draft").json()
        self.assertEqual(body["method"], "규칙 기반")
        self.assertEqual((body["confirmed"], body["stale"]), (0, False))
        node_id = body["nodes"][0]["id"]
        self.assertEqual(self.client.put(f"{self.base}/causemap/{node_id}/confirm").json()["nodes"][0]["state"], "사용자 확인")
        self.assertEqual(self.client.put(f"{self.base}/causemap/AI-없음/confirm").status_code, 404)
        self.client.put(f"/api/cases/{self.case_id}/input", json={"statement": "정차 중 추돌당했습니다."})
        self.assertTrue(self.client.get(self.base).json()["causemap_ai"]["stale"])

    def test_other_account_is_blocked(self):
        other = TestClient(app)
        other.put("/api/session", json={"account_id": "dev2"})
        self.assertEqual(other.post(f"{self.base}/causemap/draft").status_code, 403)


if __name__ == "__main__":
    unittest.main()
