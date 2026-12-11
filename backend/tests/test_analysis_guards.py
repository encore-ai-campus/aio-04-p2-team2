"""인용 검증기, 금지어 검사, 분석용 AI 호출 시험. 실제 OpenAI는 부르지 않는다(가짜 응답)."""

import json
import os
import unittest
from unittest.mock import patch

import httpx

from app.services import analysis_llm
from app.services.analysis_llm import LlmError, LlmNotConfigured, ask_json
from app.services.quote_check import find_source, keep_verified
from app.services.wording_check import find_banned, keep_clean

SOURCES = {"사고 경위": "08:20 교차로에서 직진했습니다.\n좌회전 차량과  충돌했습니다.",
           "견적서.txt": "앞 범퍼 교체 320,000원"}


class QuoteCheckTest(unittest.TestCase):
    def test_exact_and_spacing_differences_pass(self):
        self.assertEqual(find_source("좌회전 차량과 충돌했습니다", SOURCES), "사고 경위")
        self.assertEqual(find_source("앞범퍼 교체", SOURCES), "견적서.txt")

    def test_changed_or_empty_quote_fails(self):
        self.assertIsNone(find_source("좌회전 차량이 충돌했습니다", SOURCES))  # 조사 한 글자 다름
        self.assertIsNone(find_source("", SOURCES))
        self.assertIsNone(find_source("   ", SOURCES))

    def test_keep_verified_marks_source_and_drops_rest(self):
        rows = [{"event": "충돌", "quote": "좌회전 차량과 충돌했습니다."},
                {"event": "지어낸 일", "quote": "상대가 신호를 위반했습니다."},
                {"event": "인용 없음"}, "형식 틀림"]
        kept, dropped = keep_verified(rows, SOURCES)
        self.assertEqual([row["event"] for row in kept], ["충돌"])
        self.assertEqual(kept[0]["source"], "사고 경위")
        self.assertEqual(len(dropped), 3)


class WordingCheckTest(unittest.TestCase):
    def test_banned_words(self):
        self.assertEqual(find_banned("을 차량의 과실이 큽니다"), ["과실"])
        self.assertEqual(find_banned("교차로에서 충돌"), [])
        self.assertEqual(find_banned(None), [])

    def test_only_ai_fields_are_checked(self):
        rows = [{"reason": "충돌 장면을 적은 문장", "quote": "상대 책임이라고 생각합니다"},
                {"reason": "상대 차량 책임으로 보임", "quote": "충돌했습니다"}]
        kept, dropped = keep_clean(rows, ["reason"])
        self.assertEqual(kept, [rows[0]])  # 사건 자료 인용 속 낱말은 사용자 글이라 통과
        self.assertEqual(dropped, [rows[1]])


def _response(status, content):
    body = {"choices": [{"message": {"content": content}}]}
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://example.invalid"))


class AskJsonTest(unittest.TestCase):
    def test_no_key(self):
        with patch.dict(os.environ, {"LLM_API_KEY": ""}):
            with self.assertRaises(LlmNotConfigured):
                ask_json("규칙", "글")

    def test_good_answer_and_request_shape(self):
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-not-real"}), \
             patch.object(analysis_llm.httpx, "post", return_value=_response(200, json.dumps({"events": []}))) as post:
            self.assertEqual(ask_json("타임밴드 규칙", "사고 경위 글"), {"events": []})
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["temperature"], 0)
        self.assertEqual(sent["response_format"], {"type": "json_object"})
        self.assertTrue(sent["messages"][0]["content"].startswith(analysis_llm.COMMON_RULES))
        self.assertEqual(sent["messages"][1]["content"], "사고 경위 글")

    def test_errors_do_not_leak_key(self):
        cases = [_response(401, "{}"), _response(200, "JSON 아님"), _response(200, "[1, 2]")]
        for response in cases:
            with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-not-real"}), \
                 patch.object(analysis_llm.httpx, "post", return_value=response):
                with self.assertRaises(LlmError) as caught:
                    ask_json("규칙", "글")
                self.assertNotIn("sk-test", str(caught.exception))
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-not-real"}), \
             patch.object(analysis_llm.httpx, "post", side_effect=httpx.ConnectError("끊김")):
            with self.assertRaises(LlmError):
                ask_json("규칙", "글")


if __name__ == "__main__":
    unittest.main()
