"""A4 과실비율 추정 에이전트, 사고 그림 에이전트와 그림 짜기 시험. AI는 가짜 답으로 바꿔 시험한다."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.agents import ratio_agent, scene_agent  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analysis_llm, analysis_memory, scene_layout  # noqa: E402
from app.services.ratio_table import base_ratio  # noqa: E402
from tests.login_helper import login  # noqa: E402

STATEMENT = ("저는 북쪽으로 녹색 신호에 직진하고 있었습니다. 상대 차량이 적색 신호에 좌회전하며 들어왔습니다. "
             "상대 운전자는 휴대폰을 보고 있었다고 말했습니다.")


def _fake(answer):
    return mock.patch.object(analysis_llm, "ask_json", return_value=answer)


class RatioAgentTest(unittest.TestCase):
    base = base_ratio("차3-6", "A")

    def test_no_key_makes_no_number(self):
        with mock.patch.object(analysis_llm, "ask_json", side_effect=analysis_llm.LlmNotConfigured("x")):
            result = ratio_agent.run(self.base, STATEMENT)
        self.assertEqual((result["method"], result["ai"], result["adjustments"]), ("없음", None, []))

    def test_quote_check_and_recount(self):
        answer = {"a": 0, "b": 100, "adjustments": [
            {"side": "B", "factor": "현저한 과실", "delta": 10, "quote": "상대 운전자는 휴대폰을 보고 있었다고 말했습니다."},
            {"side": "A", "factor": "현저한 과실", "delta": 10, "quote": "제가 과속했습니다."},  # 사건 자료에 없음 -> 버림
            {"side": "A", "factor": "기타", "delta": 7, "quote": "저는 북쪽으로 녹색 신호에 직진하고 있었습니다."}]}  # 5의 배수 아님
        with _fake(answer):
            result = ratio_agent.run(self.base, STATEMENT)
        self.assertEqual([row["factor"] for row in result["adjustments"]], ["현저한 과실"])
        self.assertEqual(result["dropped"], 2)
        # 기본 A0:B100, B +10 -> A는 0 아래로 못 가므로 0. AI 숫자 0과 같다.
        self.assertEqual((result["check"]["program_a"], result["check"]["same"]), (0, True))

    def test_ai_number_differs_from_recount(self):
        answer = {"a": 20, "b": 80, "adjustments": []}
        with _fake(answer):
            result = ratio_agent.run(base_ratio("252-2", "A"), STATEMENT)
        self.assertEqual((result["ai"]["a"], result["check"]["program_a"], result["check"]["same"]), (20, 50, False))

    def test_bad_numbers_are_dropped(self):
        with _fake({"a": 30, "b": 30, "adjustments": []}):
            result = ratio_agent.run(self.base, STATEMENT)
        self.assertIsNone(result["ai"])
        self.assertEqual(result["dropped"], 1)

    def test_needs_chart(self):
        with self.assertRaises(ValueError):
            ratio_agent.run(base_ratio("other"), STATEMENT)


class SceneTest(unittest.TestCase):
    def test_rule_reads_heading_and_moves(self):
        rows = {row["party"]: row for row in scene_agent.rule_rows(STATEMENT)}
        self.assertEqual((rows["갑"]["heading"], rows["갑"]["move"]), ("북", "직진"))
        self.assertEqual((rows["을"]["heading"], rows["을"]["move"]), ("미상", "좌회전"))

    def test_ai_heading_must_be_quoted(self):
        answer = {"vehicles": [{"party": "갑", "heading": "북", "move": "직진", "quote": "저는 북쪽으로 녹색 신호에 직진하고 있었습니다."},
                               {"party": "을", "heading": "남", "move": "좌회전", "quote": "을은 남쪽에서 왔습니다."}]}
        with _fake(answer):
            result = scene_agent.run(STATEMENT)
        self.assertEqual([v["party"] for v in result["vehicles"]], ["갑"])
        self.assertEqual(result["dropped"], 1)

    def test_rotation_follows_heading(self):
        draft = {"vehicles": [{"party": "갑", "heading": "동", "move": "직진", "quote": "q", "doc": "d"}]}
        scene = scene_layout.compose("차3-6", "A", draft)
        self.assertEqual((scene["rotation"], scene["north_known"]), (90, True))
        a = scene["vehicles"][0]
        self.assertEqual((a["label"], a["face"]), ("내 차(A)", 90))
        self.assertEqual(scene["vehicles"][1]["face"], 180)  # 을은 왼쪽 옆 도로에서 진입(도표 구도에서 동쪽 -> 돌린 뒤 남쪽)

    def test_heading_of_b_also_rotates(self):
        draft = {"vehicles": [{"party": "갑", "heading": "동", "move": "좌회전", "quote": "q", "doc": "d"}]}
        scene = scene_layout.compose("차3-6", "B", draft)  # 갑 = B(도표에서 옆 도로로 동쪽으로 들어오는 차)
        self.assertEqual(scene["rotation"], 0)
        self.assertTrue(scene["north_known"])

    def test_unknown_side_or_heading(self):
        scene = scene_layout.compose("253", "", None)
        self.assertEqual((scene["north_known"], scene["vehicles"][0]["label"]), (False, "A"))
        self.assertEqual(scene_layout.compose("other", "A", None)["status"], "도표 없음")

    def test_move_mismatch_is_flagged(self):
        draft = {"vehicles": [{"party": "갑", "heading": "미상", "move": "좌회전", "quote": "q", "doc": "d"}]}
        scene = scene_layout.compose("차3-6", "A", draft)
        self.assertTrue(any("다릅니다" in note for note in scene["notes"]))

    def test_every_ratio_chart_has_a_scene(self):
        from app.services.ratio_table import TABLE
        self.assertEqual(set(TABLE), set(scene_layout.TEMPLATES))


class ApiTest(unittest.TestCase):
    def test_ratio_ai_confirm_and_scene(self):
        analysis_memory.clear()
        client = TestClient(app)
        login(client)
        case_id = client.post("/api/cases", json={"title": "AI 비율", "accident_date": "2026-12-05"}).json()["id"]
        base = f"/api/cases/{case_id}/analysis"
        client.put(f"/api/cases/{case_id}/input", json={"statement": STATEMENT})
        client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "252-2"})
        client.put(f"{base}/ratio/side", json={"side": "A"})
        answer = {"a": 60, "b": 40, "adjustments": [
            {"side": "B", "factor": "현저한 과실", "delta": -10, "quote": "상대 운전자는 휴대폰을 보고 있었다고 말했습니다."}]}
        with _fake(answer):
            ratio = client.post(f"{base}/ratio/draft").json()
        ai = ratio["ai_draft"]
        self.assertEqual((ai["ai"]["gap"], ai["check"]["same"], ai["estimate"]["gap"]), (60, True, 50))  # 확인 전에는 기본 비율
        adj = ai["adjustments"][0]["id"]
        ratio = client.put(f"{base}/ratio/{adj}/confirm").json()
        self.assertEqual((ratio["ai_draft"]["estimate"]["gap"], ratio["ai_draft"]["confirmed"]), (60, 1))

        with mock.patch.object(analysis_llm, "ask_json", side_effect=analysis_llm.LlmNotConfigured("x")):
            scene = client.post(f"{base}/scene/draft").json()
        self.assertEqual((scene["status"], scene["rotation"], scene["draft"]["method"]), ("그림", 0, "규칙 기반"))
        client.put(f"{base}/ratio/side", json={"side": "B"})  # 갑의 자리를 바꾸면 그림도 바로 바뀐다
        self.assertEqual(client.get(base).json()["scene"]["vehicles"][1]["label"], "내 차(B)")


if __name__ == "__main__":
    unittest.main()
