"""도표 후보 에이전트와 기준표 전체 표 시험. AI는 가짜 답으로 바꿔 시험한다(실제 OpenAI는 부르지 않는다)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_tmp = tempfile.TemporaryDirectory()
os.environ.setdefault("DEMO_DB_PATH", str(Path(_tmp.name) / "cases.sqlite3"))
os.environ.setdefault("DEMO_UPLOAD_DIR", str(Path(_tmp.name) / "uploads"))

from fastapi.testclient import TestClient  # noqa: E402

from app.agents import chart_agent  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analysis_llm, analysis_memory  # noqa: E402
from app.services.ratio_table import TABLE, base_ratio, book_rows  # noqa: E402

LANE = "편도 2차로에서 직진하던 중 뒤에서 오던 차가 제 앞으로 진로변경하다가 부딪쳤습니다."
SCOOTER = "전동킥보드를 타고 차로 가장자리로 직진하던 중 우회전하던 승용차와 부딪쳤습니다."
DEER = "새벽에 국도를 달리다 갑자기 뛰어든 고라니와 부딪쳤습니다."


def _fake(answer):
    return mock.patch.object(analysis_llm, "ask_json", return_value=answer)


def _no_key():
    return mock.patch.object(analysis_llm, "ask_json", side_effect=analysis_llm.LlmNotConfigured("x"))


class BookTest(unittest.TestCase):
    def test_book_matches_hand_checked_seven(self):
        # 손으로 PDF와 맞춘 7건(ratio_table.TABLE)과 PDF에서 뽑은 전체 표의 숫자·쪽이 같아야 한다.
        rows = book_rows()
        for row in TABLE.values():
            book = rows[row["current"]]
            self.assertEqual((book["a"], book["b"], book["page"]), (*row["ratio"], row["page"]), row["current"])

    def test_every_row_sums_to_100(self):
        rows = book_rows()
        self.assertGreater(len(rows), 140)
        self.assertTrue(all(r["a"] + r["b"] == 100 for r in rows.values()))
        self.assertIn("차12-1(가)", rows)  # (가)(나)(다) 경우는 한 줄씩

    def test_base_ratio_uses_book(self):
        r = base_ratio("차43-2", "B")
        self.assertEqual((r["status"], r["a"], r["b"], r["gap"], r["page"]), ("기본 비율", 30, 70, 70, 372))
        self.assertEqual(base_ratio("차99-9")["status"], "기준표 없음")


class AgentTest(unittest.TestCase):
    def test_narrow_keeps_list_small_and_relevant(self):
        listed, kind = chart_agent.narrow(LANE)
        self.assertEqual(kind, "자동차")
        self.assertLessEqual(len(listed), chart_agent.MAX_LIST)
        self.assertIn("차43-2", [r["chart"] for r in listed])
        self.assertEqual(chart_agent.narrow(SCOOTER)[1], "자전거")

    def test_found(self):
        with _fake({"result": "있음", "candidates": [
                {"chart": "차43-2", "quote": "뒤에서 오던 차가 제 앞으로 진로변경하다가 부딪쳤습니다."},
                {"chart": "차99-9", "quote": "뒤에서 오던 차가 제 앞으로 진로변경하다가 부딪쳤습니다."},  # 목록 밖
                {"chart": "차43-3", "quote": "상대가 과속했습니다."}]}):  # 사건 자료에 없는 인용
            result = chart_agent.run(LANE)
        self.assertEqual((result["result"], [c["chart"] for c in result["candidates"]], result["dropped"]), ("있음", ["차43-2"], 2))
        self.assertNotIn("a", result["candidates"][0])  # 후보에는 비율 숫자가 없다

    def test_borrowed(self):
        listed, _ = chart_agent.narrow(SCOOTER)
        chart = listed[0]["chart"]
        with _fake({"result": "준용", "candidates": [
                {"chart": chart, "quote": "전동킥보드를 타고 차로 가장자리로 직진하던 중", "differs": "자전거가 아니라 전동킥보드"},
                {"chart": chart, "quote": "전동킥보드를 타고 차로 가장자리로 직진하던 중", "differs": ""}]}):  # 다른 점 없음 -> 버림
            result = chart_agent.run(SCOOTER)
        self.assertEqual((result["result"], len(result["candidates"]), result["dropped"]), ("준용", 1, 1))
        self.assertEqual(result["candidates"][0]["differs"], "자전거가 아니라 전동킥보드")

    def test_borrowed_with_judgment_word_is_dropped(self):
        listed, _ = chart_agent.narrow(SCOOTER)
        with _fake({"result": "준용", "candidates": [{"chart": listed[0]["chart"], "quote": "우회전하던 승용차와 부딪쳤습니다.",
                                                     "differs": "승용차 운전자 과실이 큼"}]}):
            result = chart_agent.run(SCOOTER)
        self.assertEqual(result["result"], "확인 필요")

    def test_none(self):
        with _fake({"result": "없음", "reason_kind": "동물 충돌", "quote": "갑자기 뛰어든 고라니와 부딪쳤습니다."}):
            result = chart_agent.run(DEER)
        self.assertEqual((result["result"], result["reason_kind"], result["candidates"]), ("없음", "동물 충돌", []))

    def test_none_without_real_quote(self):
        with _fake({"result": "없음", "reason_kind": "동물 충돌", "quote": "멧돼지와 부딪쳤습니다."}):
            self.assertEqual(chart_agent.run(DEER)["result"], "확인 필요")

    def test_no_key_uses_selected_chart_only(self):
        with _no_key():
            self.assertEqual(chart_agent.run(LANE)["result"], "도표 미선택")
            result = chart_agent.run(LANE, "245")  # 앱 번호 245 = 기준표 차42-1
        self.assertEqual((result["result"], result["candidates"][0]["chart"], result["method"]), ("있음", "차42-1", "규칙 기반"))


class ApiTest(unittest.TestCase):
    def test_draft_pick_and_shared(self):
        analysis_memory.clear()
        client = TestClient(app)
        client.put("/api/session", json={"account_id": "dev1"})
        case_id = client.post("/api/cases", json={"title": "도표 후보", "accident_date": "2026-12-05"}).json()["id"]
        base = f"/api/cases/{case_id}/analysis/chart"
        self.assertIsNone(client.get(base).json()["draft"])
        self.assertEqual(client.post(f"{base}/draft").status_code, 409)  # 사고 경위 없음
        client.put(f"/api/cases/{case_id}/input", json={"statement": LANE})
        client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "253"})
        with _fake({"result": "있음", "candidates": [{"chart": "차43-2", "quote": "뒤에서 오던 차가 제 앞으로 진로변경하다가 부딪쳤습니다."}]}):
            view = client.post(f"{base}/draft").json()
        self.assertEqual((view["selected"], view["draft"]["result"], view["draft"]["differs_from_selected"]), ("차41-1", "있음", True))
        self.assertEqual(client.put(f"{base}/pick/차41-2").status_code, 404)  # 후보에 없는 번호
        self.assertEqual(client.put(f"{base}/pick/차43-2").json()["pick"], "차43-2")
        token = client.post(f"/api/cases/{case_id}/share-links").json()["token"]
        guest = TestClient(app)
        self.assertEqual(guest.get(f"/api/shared/{token}/analysis/chart").json()["pick"], "차43-2")
        self.assertEqual(guest.post(f"{base}/draft").status_code, 401)
        self.assertEqual(client.delete(f"{base}/pick").json()["pick"], "")

    def _case(self, client, statement, app_chart=""):
        case_id = client.post("/api/cases", json={"title": "연결", "accident_date": "2026-12-05"}).json()["id"]
        client.put(f"/api/cases/{case_id}/input", json={"statement": statement})
        if app_chart:
            client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": app_chart})
        return case_id

    def test_picked_chart_drives_ratio(self):
        analysis_memory.clear()
        client = TestClient(app)
        client.put("/api/session", json={"account_id": "dev1"})
        case_id = self._case(client, LANE, "253")
        ratio = f"/api/cases/{case_id}/analysis/ratio"
        self.assertEqual(client.get(ratio).json()["current_no"], "차41-1")  # 확인 전: [자료 추천] 선택
        with _fake({"result": "있음", "candidates": [{"chart": "차43-2", "quote": "뒤에서 오던 차가 제 앞으로 진로변경하다가 부딪쳤습니다."}]}):
            client.post(f"/api/cases/{case_id}/analysis/chart/draft")
        client.put(f"/api/cases/{case_id}/analysis/chart/pick/차43-2")
        view = client.get(ratio).json()
        self.assertEqual((view["current_no"], view["a"], view["b"]), ("차43-2", 30, 70))  # 확인 뒤: 확인한 도표
        client.put(f"/api/cases/{case_id}/analysis/chart/pick/차41-1")  # [자료 추천] 도표로도 확인할 수 있다
        self.assertEqual(client.get(ratio).json()["current_no"], "차41-1")

    def test_none_hides_numbers_and_skips_ai_ratio(self):
        analysis_memory.clear()
        client = TestClient(app)
        client.put("/api/session", json={"account_id": "dev1"})
        case_id = self._case(client, DEER, "253")
        with _fake({"result": "없음", "reason_kind": "동물 충돌", "quote": "갑자기 뛰어든 고라니와 부딪쳤습니다."}):
            client.post(f"/api/cases/{case_id}/analysis/chart/draft")
            self.assertEqual(client.post(f"/api/cases/{case_id}/analysis/ratio/draft").status_code, 409)
        view = client.get(f"/api/cases/{case_id}/analysis/ratio").json()
        self.assertEqual(view["status"], "기준표 해당 없음")
        self.assertNotIn("a", view)
        self.assertEqual(client.put(f"/api/cases/{case_id}/analysis/chart/pick/차41-1").json()["pick"], "차41-1")  # 사람이 [자료 추천] 도표로 확인
        self.assertEqual(client.get(f"/api/cases/{case_id}/analysis/ratio").json()["status"], "기본 비율")

    def test_draft_all_has_chart_step_before_ratio(self):
        analysis_memory.clear()
        client = TestClient(app)
        client.put("/api/session", json={"account_id": "dev1"})
        case_id = self._case(client, DEER, "253")
        with _fake({"result": "없음", "reason_kind": "동물 충돌", "quote": "갑자기 뛰어든 고라니와 부딪쳤습니다."}):
            steps = client.post(f"/api/cases/{case_id}/analysis/draft-all").json()["steps"]
        names = [step["name"] for step in steps]
        self.assertLess(names.index("도표 후보"), names.index("과실비율 추정"))
        by = {step["name"]: step for step in steps}
        self.assertIn("기준표 해당 없음", by["도표 후보"]["message"])
        self.assertEqual(by["과실비율 추정"]["status"], "건너뜀")


if __name__ == "__main__":
    unittest.main()


class ChooseConditionTest(unittest.TestCase):
    def test_signal_colors_are_the_condition(self):
        from app.api.routes.chart_candidate import choose_conditions
        cands = [{"chart": "차3-6", "a_role": "녹색 직진", "b_role": "적색 좌회전"},
                 {"chart": "차3-1", "a_role": "적색 직진", "b_role": "녹색화살표 좌회전"},
                 {"chart": "차3-2", "a_role": "적색 직진", "b_role": "적색 좌회전"}]
        rows = choose_conditions(cands, "교차로에서 직진하던 중 좌회전하던 차량과 접촉했습니다.")
        self.assertEqual([r["choose"] for r in rows], ["A 녹색 / B 적색", "A 적색 / B 녹색화살표", "A 적색 / B 적색"])
        self.assertTrue(all(r["in_case"] == "없음" for r in rows))
        rows = choose_conditions(cands, "저는 녹색 신호에 직진했습니다.")
        self.assertEqual(rows[0]["in_case"], "낱말 있음: 녹색 · 어느 차의 일인지 확인")
        self.assertEqual(rows[2]["in_case"], "없음")

    def test_one_candidate_needs_no_condition(self):
        from app.api.routes.chart_candidate import choose_conditions
        self.assertEqual(choose_conditions([{"chart": "차1", "a_role": "직진", "b_role": "직진"}], ""), [{"choose": "", "in_case": ""}])
