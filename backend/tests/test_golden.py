"""골든셋 채점 도구 시험(가짜 AI). 채점 흐름이 돌고, 의도 시험 위반이 0건이고, 일부러 넣은 틀린 줄을 검사가 모두 거르는지 본다."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import eval_analysis  # noqa: E402


class GoldenTest(unittest.TestCase):
    def test_fake_ai_scores(self):
        with mock.patch.dict(os.environ, {}):
            result = eval_analysis.evaluate(real=False)
        self.assertEqual(len(result["cases"]), 4)
        self.assertEqual(result["intent"], [0, 0, 0, 0, 0])
        self.assertEqual(result["dropped"], result["traps"])
        self.assertEqual((result["ratio_ok"], result["ratio_n"]), (3, 3))  # 교통-01은 비율 정답 없음
        for key, total in result["total"].items():
            self.assertGreaterEqual(total["pct"], total["target"], key)
        self.assertIn("실제 AI의 정확도가 아니다", eval_analysis.report(result))


if __name__ == "__main__":
    unittest.main()
