"""A1 정리·연표 에이전트([타임밴드] AI 초안) 시험. 실제 OpenAI는 부르지 않는다(가짜 응답 또는 키 없음)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.agents import timeband_agent as agent  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analysis_llm, analysis_memory  # noqa: E402
from tests.login_helper import login  # noqa: E402

STATEMENT = ("2026년 12월 5일 오전 8시 20분 교차로에서 직진했습니다. 좌회전 차량과 충돌했습니다. "
             "12월 7일 파손 부위 사진을 찍었습니다.")
SOURCES = {agent.STATEMENT_NAME: STATEMENT}
NO_KEY = {"LLM_API_KEY": ""}


class WrittenCheckTest(unittest.TestCase):
    def test_date_and_time_written(self):
        self.assertTrue(agent.date_written("12월 7일 사진", "2026-12-07"))
        self.assertTrue(agent.date_written("2026-12-05 사고", "2026-12-05"))
        self.assertFalse(agent.date_written("사진을 찍었습니다", "2026-12-07"))
        self.assertTrue(agent.time_written("오전 8시 20분", "08:20"))
        self.assertTrue(agent.time_written("08:20 교차로", "08:20"))
        self.assertTrue(agent.time_written("오후 3시 사고", "15:00"))
        self.assertFalse(agent.time_written("8시 사고", "08:20"))


class RuleBasedTest(unittest.TestCase):
    def test_rule_events_find_written_dates(self):
        with patch.dict(os.environ, NO_KEY):
            result = agent.run("2026-12-05", SOURCES)
        self.assertEqual(result["method"], "규칙 기반")
        self.assertEqual([(e["when"], e["clock"]) for e in result["events"]], [("2026-12-05", "08:20"), ("2026-12-07", "")])
        self.assertTrue(all(e["certainty"] == "적힌 날짜" and e["doc"] == agent.STATEMENT_NAME for e in result["events"]))

    def test_evening_and_night_words_mean_pm(self):
        """'저녁 6시 40분'은 18:40, '밤 11시'는 23:00. 인용 확인도 같은 말을 알아본다."""
        rows = agent.rule_events({"메모": "2026년 12월 5일 저녁 6시 40분쯤 사고. 밤 11시에 귀가. 아침 7시 출발."}, "2026-12-05")
        self.assertEqual([row["time"] for row in rows], ["18:40", "23:00", "07:00"])
        self.assertTrue(agent.time_written("저녁 6시 40분쯤", "18:40"))
        self.assertFalse(agent.time_written("아침 6시 40분쯤", "18:40"))

    def test_no_sources(self):
        with self.assertRaises(ValueError):
            agent.run("2026-12-05", {})


class FakeAiTest(unittest.TestCase):
    def run_with(self, rows):
        with patch.object(analysis_llm, "ask_json", return_value={"events": rows}):
            return agent.run("2026-12-05", SOURCES)

    def test_ai_rows_are_checked_by_program(self):
        result = self.run_with([
            {"date": "2026-12-05", "time": "08:20", "title": "교차로 충돌", "quote": "2026년 12월 5일 오전 8시 20분 교차로에서 직진했습니다.", "doc": "사고 경위"},
            {"date": "2026-12-05", "time": "08:20", "title": "같은 줄", "quote": "2026년 12월 5일 오전 8시 20분 교차로에서 직진했습니다.", "doc": "사고 경위"},
            {"date": "2026-12-07", "time": "10:00", "title": "사진 촬영", "quote": "12월 7일 파손 부위 사진을 찍었습니다.", "doc": "사고 경위"},
            {"date": "2026-12-05", "time": "", "title": "충돌", "quote": "좌회전 차량과 충돌했습니다.", "doc": "사고 경위"},
            {"date": "2026-12-05", "time": "", "title": "상대 과실로 충돌", "quote": "좌회전 차량과 충돌했습니다.", "doc": "사고 경위"},
            {"date": "2026-12-06", "time": "", "title": "지어낸 일", "quote": "12월 6일 병원에 갔습니다.", "doc": "사고 경위"},
            {"date": "2026-13-01", "time": "", "title": "틀린 날짜", "quote": "12월 7일 파손 부위 사진을 찍었습니다.", "doc": "사고 경위"},
            "형식 틀림",
        ])
        self.assertEqual(result["method"], "AI")
        events = result["events"]
        # 같은 줄은 하나로, 인용에 없는 시각 10:00은 지움, 인용에 날짜가 없는 충돌 줄은 추정 시점
        self.assertEqual([(e["title"], e["when"], e["clock"], e["certainty"]) for e in events], [
            ("교차로 충돌", "2026-12-05", "08:20", "적힌 날짜"),
            ("사진 촬영", "2026-12-07", "", "적힌 날짜"),
            ("충돌", "2026-12-05", "", "추정 시점"),
        ])
        self.assertEqual(result["dropped"], 4)  # 판단 낱말 1, 지어낸 인용 1, 틀린 날짜 1, 형식 틀림 1
        self.assertEqual(result["drop_reasons"], {"사건 자료에 없는 인용": 1, "형식 오류": 2, "판단 낱말": 1})
        self.assertIn("3건을 찾았습니다", result["note"])

    def test_note_matches_what_is_left(self):
        # 화면 문장은 AI가 아니라 프로그램이 고른다. 남은 시점이 없으면 안내 문장을 쓰지 않는다(버린 줄·찾지 못함 문장 없음).
        result = self.run_with([{"date": "2026-12-05", "time": "18:00", "title": "지어낸 일", "quote": "오후 6시경 교차로에서 접촉했습니다.", "doc": "사고 경위"}])
        self.assertEqual((result["events"], result["drop_reasons"]["사건 자료에 없는 인용"]), ([], 1))
        self.assertEqual((result["note"], self.run_with([])["note"]), ("", ""))

    def test_ai_failure_falls_back_to_rules(self):
        with patch.object(analysis_llm, "ask_json", side_effect=analysis_llm.LlmError("시험")):
            result = agent.run("2026-12-05", SOURCES)
        self.assertEqual(result["method"], "규칙 기반")
        self.assertIn("실패", result["note"])
        self.assertEqual(len(result["events"]), 2)


class TimebandApiTest(unittest.TestCase):
    def setUp(self):
        analysis_memory.clear()
        self.client = TestClient(app)
        login(self.client)
        self.case_id = self.client.post("/api/cases", json={"title": "타임밴드 AI", "accident_date": "2026-12-05"}).json()["id"]
        self.base = f"/api/cases/{self.case_id}/analysis"

    def test_draft_confirm_and_stale(self):
        self.assertIsNone(self.client.get(self.base).json()["timeband_ai"])
        self.assertEqual(self.client.post(f"{self.base}/timeband/draft").status_code, 409)  # 자료 없음
        self.client.put(f"/api/cases/{self.case_id}/input", json={"statement": STATEMENT})
        self.client.put(f"/api/cases/{self.case_id}/selected-chart", json={"chart_no": "other"})
        upload = self.client.post(f"/api/cases/{self.case_id}/files", content="견적일 2026-12-09\n범퍼 320,000원".encode(),
                                  headers={"X-File-Name": "estimate.txt", "X-Evidence-Code": "E16"})
        self.assertEqual(upload.status_code, 201, upload.text)
        with patch.dict(os.environ, NO_KEY):
            made = self.client.post(f"{self.base}/timeband/draft")
        self.assertEqual(made.status_code, 200, made.text)
        body = made.json()
        self.assertEqual(body["method"], "규칙 기반")
        self.assertEqual([e["when"] for e in body["events"]], ["2026-12-05", "2026-12-07", "2026-12-09"])
        self.assertEqual(body["events"][2]["doc"], "estimate.txt")
        self.assertEqual((body["confirmed"], body["total"], body["stale"]), (0, 3, False))

        first = body["events"][0]["id"]
        confirmed = self.client.put(f"{self.base}/timeband/{first}/confirm").json()
        self.assertEqual(confirmed["events"][0]["state"], "사용자 확인")
        self.assertEqual(self.client.get(self.base).json()["timeband_ai"]["confirmed"], 1)
        self.assertEqual(self.client.put(f"{self.base}/timeband/T-없는번호/confirm").status_code, 404)

        self.client.put(f"/api/cases/{self.case_id}/input", json={"statement": "정차 중 추돌당했습니다."})
        self.assertTrue(self.client.get(self.base).json()["timeband_ai"]["stale"])

    def test_other_account_is_blocked(self):
        other = TestClient(app)
        login(other, "user2")
        self.assertEqual(other.get(self.base).status_code, 403)
        self.assertEqual(other.post(f"{self.base}/timeband/draft").status_code, 403)


if __name__ == "__main__":
    unittest.main()
