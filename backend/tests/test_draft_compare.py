"""[다시 만들기] 이전 결과 비교 시험. 실제 사건처럼 자료가 바뀌면 결과가 달라지는 경우를 가짜 AI 시험 장치(when_added)로 본다."""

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
from app.services import analysis_memory, draft_compare, fake_ai  # noqa: E402
from tests.login_helper import login  # noqa: E402

SAMPLE = next(c for c in fake_ai.load()["cases"] if c["id"] == "교통-01")
FAKE = {"DMA_FAKE_AI": "1", "LLM_API_KEY": ""}
ESTIMATE = Path(__file__).resolve().parent / "fixtures" / "견적서_예시.txt"


class DraftCompareTest(unittest.TestCase):
    def setUp(self):
        analysis_memory.clear()
        self.client = TestClient(app)
        login(self.client)
        self.case_id = self.client.post("/api/cases", json={"title": SAMPLE["title"], "accident_date": SAMPLE["accident_date"]}).json()["id"]
        self.client.put(f"/api/cases/{self.case_id}/input", json=SAMPLE["input"])

    def redo(self):
        with mock.patch.dict(os.environ, FAKE):
            steps = self.client.post(f"/api/cases/{self.case_id}/analysis/draft-all").json()["steps"]
        return {s["key"]: s for s in steps}, self.client.get(f"/api/cases/{self.case_id}/analysis").json()

    def test_first_draft_has_no_compare(self):
        steps, view = self.redo()
        self.assertIsNone(view["causemap_ai"]["compare"])
        self.assertNotIn("이전 결과", steps["causemap"]["message"])

    def test_same_material_says_same_and_keeps_confirmation(self):
        _, view = self.redo()
        node = view["causemap_ai"]["nodes"][0]["id"]
        self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{node}/confirm")
        steps, view = self.redo()
        self.assertEqual(view["causemap_ai"]["compare"]["text"], "이전 결과와 같습니다.")
        self.assertIn("이전 결과와 같습니다.", steps["causemap"]["message"])
        self.assertEqual(view["causemap_ai"]["confirmed"], 1)  # 글자 그대로 남은 줄은 확인 유지

    def test_confirmed_timeband_events_join_the_case_timeline(self):
        """[타임밴드]에서 [맞음]으로 확인한 자료 시점만 사건 타임라인(하단 띠·공유 화면)에 들어간다."""
        self.client.put(f"/api/cases/{self.case_id}/selected-chart", json={"chart_no": "차3-6"})
        self.client.post(f"/api/cases/{self.case_id}/files", content=ESTIMATE.read_bytes(),
                         headers={"X-File-Name": "estimate.txt", "X-Evidence-Code": "E99", "X-Document-Title": "estimate"})
        steps, view = self.redo()
        events = view["timeband_ai"]["events"]
        self.assertTrue(events)
        timeline = lambda: self.client.get(f"/api/cases/{self.case_id}/workspace").json()["timeline"]
        self.assertEqual([row["kind"] for row in timeline()], ["입력"] * len(timeline()))
        self.client.put(f"/api/cases/{self.case_id}/analysis/timeband/{events[0]['id']}/confirm")
        rows = timeline()
        self.assertEqual([row["key"] for row in rows if row["kind"] == "자료"], [events[0]["id"]])
        self.assertEqual([row["no"] for row in rows], list(range(1, len(rows) + 1)))
        self.client.put(f"/api/cases/{self.case_id}/analysis/timeband/{events[0]['id']}/reject")
        self.assertFalse([row for row in timeline() if row["kind"] == "자료"])

    def test_results_and_judgments_survive_a_server_restart(self):
        """AI 결과와 [맞음/다름] 판정은 DB에 남아, 서버를 다시 켠 뒤(메모리를 비운 뒤)에도 그대로다."""
        steps, view = self.redo()
        nodes = view["causemap_ai"]["nodes"]
        self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{nodes[0]['id']}/confirm")
        self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{nodes[1]['id']}/reject")
        before = self.client.get(f"/api/cases/{self.case_id}/analysis").json()
        analysis_memory._cache.clear()  # 서버를 다시 켠 것과 같다
        after = self.client.get(f"/api/cases/{self.case_id}/analysis").json()
        self.assertEqual(after["causemap_ai"]["nodes"], before["causemap_ai"]["nodes"])
        self.assertEqual([node["state"] for node in after["causemap_ai"]["nodes"][:2]], ["사용자 확인", "사건 자료와 다름"])
        self.assertEqual(after["timeband_ai"], before["timeband_ai"])
        self.assertEqual(after["last_run"], before["last_run"])
        self.assertEqual(after["judged"], 2)

    def test_judged_count_and_unjudged_rows(self):
        """[다시 만들기] 전 확인창용 판정 수와, 글이 바뀌어 판정이 풀린 줄 수."""
        from app.api.routes import analysis_result
        steps, view = self.redo()
        self.assertEqual(view["judged"], 0)
        nodes = view["causemap_ai"]["nodes"]
        self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{nodes[0]['id']}/confirm")
        self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{nodes[1]['id']}/reject")
        self.assertEqual(self.client.get(f"/api/cases/{self.case_id}/analysis").json()["judged"], 2)
        steps, _ = self.redo()  # 같은 자료면 글이 그대로라 판정이 풀리지 않는다
        self.assertEqual(steps["causemap"]["unjudged"], 0)
        draft = analysis_memory.get_draft(self.case_id, "causemap")
        rows = [dict(row) for row in draft["nodes"]]
        key = next(k for k in ("text", "label", "summary") if k in rows[0])
        rows[0][key] = rows[0][key] + " (고침)"
        draft_compare.replace(self.case_id, "causemap", dict(draft, nodes=rows))
        self.assertEqual(analysis_result._unjudged(self.case_id, "causemap"), 1)
        self.assertEqual(self.client.get(f"/api/cases/{self.case_id}/analysis").json()["judged"], 1)

    def test_changed_statement_shows_difference(self):
        _, view = self.redo()
        for node in view["causemap_ai"]["nodes"]:
            self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{node['id']}/confirm")
        changed = dict(SAMPLE["input"], statement=SAMPLE["statement"] + " 현장 사진은 전날 촬영한 사진이 섞여 있어 날짜 확인이 필요합니다.")
        self.client.put(f"/api/cases/{self.case_id}/input", json=changed)
        self.assertTrue(self.client.get(f"/api/cases/{self.case_id}/analysis").json()["causemap_ai"]["stale"])
        steps, view = self.redo()
        compare = view["causemap_ai"]["compare"]
        self.assertFalse(compare["same"])
        self.assertEqual((len(compare["added"]), len(compare["removed"])), (1, 0))
        self.assertIn("전날 촬영한 사진", compare["added"][0])
        self.assertIn("이전 결과와 다릅니다: 새로 생김 1건, 없어짐 0건.", steps["causemap"]["message"])
        self.assertEqual(view["causemap_ai"]["confirmed"], view["causemap_ai"]["total"] - 1)  # 새 줄만 미확정

    def test_uploaded_estimate_adds_timeband_row(self):
        _, view = self.redo()
        self.assertEqual(view["timeband_ai"]["total"], 0)
        self.client.put(f"/api/cases/{self.case_id}/selected-chart", json={"chart_no": "차3-6"})
        uploaded = self.client.post(f"/api/cases/{self.case_id}/files", content=ESTIMATE.read_bytes(),
                                    headers={"X-File-Name": "estimate.txt", "X-Evidence-Code": "E99", "X-Document-Title": "estimate"})
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        _, view = self.redo()
        compare = view["timeband_ai"]["compare"]
        self.assertEqual((view["timeband_ai"]["total"], len(compare["added"])), (1, 1))
        self.assertIn("2026-11-19", compare["added"][0])

    def test_back_to_previous(self):
        self.redo()
        changed = dict(SAMPLE["input"], statement=SAMPLE["statement"] + " 현장 사진은 전날 촬영한 사진이 섞여 있어 날짜 확인이 필요합니다.")
        self.client.put(f"/api/cases/{self.case_id}/input", json=changed)
        _, view = self.redo()
        self.assertEqual(view["causemap_ai"]["total"], 4)
        self.assertFalse(view["showing_previous"])
        restored = self.client.post(f"/api/cases/{self.case_id}/analysis/restore-previous").json()
        self.assertTrue(restored["showing_previous"])
        steps = {s["key"]: s for s in restored["steps"]}
        self.assertEqual(steps["causemap"]["status"], "되돌림")
        self.assertEqual(steps["causemap"]["message"], "이전 결과를 표시합니다.")
        view = self.client.get(f"/api/cases/{self.case_id}/analysis").json()
        self.assertTrue(view["showing_previous"])
        self.assertEqual(view["causemap_ai"]["total"], 3)  # 이전 결과(3줄)로 돌아감
        self.assertEqual(len(view["causemap_ai"]["compare"]["removed"]), 1)  # 방금 결과에만 있던 줄
        current = self.client.post(f"/api/cases/{self.case_id}/analysis/restore-previous").json()
        self.assertFalse(current["showing_previous"])
        self.assertEqual(next(s for s in current["steps"] if s["key"] == "causemap")["message"], "새 결과를 다시 표시합니다.")
        view = self.client.get(f"/api/cases/{self.case_id}/analysis").json()
        self.assertFalse(view["showing_previous"])
        self.assertEqual(view["causemap_ai"]["total"], 4)  # 한 번 더 누르면 돌아옴

    def test_back_without_previous(self):
        self.redo()
        response = self.client.post(f"/api/cases/{self.case_id}/analysis/restore-previous").json()
        self.assertFalse(response["showing_previous"])
        steps = response["steps"]
        self.assertTrue(all(s["status"] == "그대로" for s in steps if s["key"] != "ratio_ai"))

    def test_changed_row_loses_confirmation(self):
        old = {"events": [{"id": "T-1", "when": "2026-11-17", "clock": "08:20", "title": "접촉", "quote": "가"}]}
        new = {"events": [{"id": "T-1", "when": "2026-11-17", "clock": "08:20", "title": "접촉", "quote": "나"}]}
        analysis_memory.save_draft("C", "timeband", old)
        analysis_memory.confirm("C", "timeband", "T-1")
        draft_compare.replace("C", "timeband", new)
        self.assertEqual(analysis_memory.confirmed_ids("C", "timeband"), set())
        self.assertEqual(draft_compare.compare_saved("C", "timeband")["text"], "이전 결과와 다릅니다: 새로 생김 1건, 없어짐 1건.")

        row = draft_compare.mark("C", "timeband", new["events"][0])
        self.assertEqual(row["state"], "미확정")
        self.assertEqual(row["changed"], {"before": "2026-11-17 08:20 접촉 “가”", "was": "사용자 확인"})

    def test_reject_is_kept_only_if_unchanged(self):
        same = {"events": [{"id": "T-1", "when": "2026-11-17", "clock": "08:20", "title": "접촉", "quote": "가"}]}
        analysis_memory.save_draft("D", "timeband", same)
        analysis_memory.reject("D", "timeband", "T-1")
        self.assertEqual(analysis_memory.state("D", "timeband", "T-1"), "사건 자료와 다름")
        draft_compare.replace("D", "timeband", same)
        self.assertEqual(analysis_memory.state("D", "timeband", "T-1"), "사건 자료와 다름")
        analysis_memory.confirm("D", "timeband", "T-1")  # 다시 눌러 바꿀 수 있다
        self.assertEqual(analysis_memory.state("D", "timeband", "T-1"), "사용자 확인")

    def test_reject_by_api(self):
        _, view = self.redo()
        node_id = view["causemap_ai"]["nodes"][0]["id"]
        cm = self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{node_id}/reject").json()
        self.assertEqual(cm["nodes"][0]["state"], "사건 자료와 다름")
        self.assertEqual(cm["confirmed"], 0)  # [다름]은 확인 수에 들지 않는다
        cm = self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{node_id}/confirm").json()
        self.assertEqual(cm["nodes"][0]["state"], "사용자 확인")
        self.assertEqual(self.client.put(f"/api/cases/{self.case_id}/analysis/causemap/{node_id}/oops").status_code, 404)

if __name__ == "__main__":
    unittest.main()
