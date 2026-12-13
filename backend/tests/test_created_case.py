"""End-to-end local case persistence and upload checks."""

import base64
import hashlib
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from io import BytesIO
from json import loads
from unittest.mock import patch
from pathlib import Path
from urllib.parse import quote

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

_tmp = tempfile.TemporaryDirectory()
os.environ["DEMO_DB_PATH"] = str(Path(_tmp.name) / "cases.sqlite3")
os.environ["DEMO_UPLOAD_DIR"] = str(Path(_tmp.name) / "uploads")
os.environ["AUTH_EMAIL_KEY"] = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()

from app.main import app  # noqa: E402
from app.db import sqlite_store, store  # noqa: E402
from app.db.case_record import created_day  # noqa: E402


class _FixedClock:
    """sqlite_store.datetime 대신 끼워 '지금'을 정한다(사건번호 날짜 시험용)."""
    def __init__(self, iso):
        self.value = datetime.fromisoformat(iso)

    def now(self, tz=None):
        return self.value.astimezone(tz) if tz else self.value


def _today_prefix():
    return created_day(datetime.now(timezone.utc)).replace("-", "")
from app.services import llm  # noqa: E402
from app.services.estimate_analysis import extract_draft  # noqa: E402
from tests.login_helper import login  # noqa: E402


def _client(name="user1"):
    client = TestClient(app)
    login(client, name)
    return client


def _community_case(client, title):
    case = client.post("/api/cases", json={"title": title, "accident_date": "2026-11-17"}).json()
    store.save_case_input(case["id"], {"selected_chart_no": "253"})
    return case


class LoginRequiredTest(unittest.TestCase):
    def test_case_api_needs_email_login(self):
        anonymous = TestClient(app)
        self.assertEqual(anonymous.get("/api/session").json()["user"], None)
        self.assertEqual(anonymous.get("/api/cases").status_code, 401)
        self.assertEqual(anonymous.get("/api/cases/CASE-0000000000/workspace").status_code, 401)
        # Password-free development accounts are gone: no way to pick one, and the old cookie is ignored.
        self.assertEqual(anonymous.put("/api/session", json={"account_id": "dev1"}).status_code, 405)
        anonymous.cookies.set("dma_dev_user", "dev1")
        self.assertEqual(anonymous.get("/api/cases").status_code, 401)
        user = login(anonymous, "user2")
        self.assertEqual(anonymous.get("/api/session").json()["user"]["id"], user["id"])
        self.assertEqual(anonymous.get("/api/cases").status_code, 200)
        with patch("app.services.supabase_auth.sign_out"):
            self.assertEqual(anonymous.delete("/api/session").status_code, 204)
        self.assertEqual(anonymous.get("/api/session").json()["user"], None)
        self.assertEqual(anonymous.get("/api/cases").status_code, 401)

    def test_cases_are_separated_by_account(self):
        owner, other = _client("user1"), _client("user2")
        created = owner.post("/api/cases", json={"title": "계정 분리", "accident_date": "2026-11-17"}).json()
        self.assertEqual(created["owner_id"], owner.get("/api/session").json()["user"]["id"])
        case_id = created["id"]
        legacy = store.create_case("소유자 없는 기존 사건", "2026-11-17", None)

        self.assertIn(case_id, [row["id"] for row in owner.get("/api/cases").json()["cases"]])
        other_ids = [row["id"] for row in other.get("/api/cases").json()["cases"]]
        self.assertNotIn(case_id, other_ids)
        self.assertNotIn(legacy["id"], other_ids)

        self.assertEqual(other.get(f"/api/cases/{case_id}/workspace").status_code, 403)
        self.assertEqual(other.put(f"/api/cases/{case_id}/input", json={"statement": "변경"}).status_code, 403)
        self.assertEqual(other.get(f"/api/cases/{legacy['id']}/workspace").status_code, 403)
        self.assertEqual(owner.put(f"/api/cases/{case_id}/input", json={"statement": "직진 중 접촉했습니다."}).status_code, 200)

        token = owner.post(f"/api/cases/{case_id}/share-links").json()["token"]
        self.assertEqual(TestClient(app).get(f"/api/shared/{token}").status_code, 200)


class CreatedCaseTest(unittest.TestCase):
    def test_share_link_names_visibility_and_revocation(self):
        owner = _client()
        visitor_a, visitor_b = TestClient(app), TestClient(app)
        case = _community_case(owner, "공유자 소통")
        case_id = case["id"]
        case_base = f"/api/cases/{case_id}"
        created_a = owner.post(f"{case_base}/share-links", json={"label": "담당 변호사"})
        created_b = owner.post(f"{case_base}/share-links", json={"label": "보험 담당자"})
        self.assertEqual((created_a.status_code, created_b.status_code), (201, 201))
        token_a, token_b = created_a.json()["token"], created_b.json()["token"]
        links = owner.get(f"{case_base}/share-links").json()["links"]
        self.assertEqual({row["label"]: row["token"] for row in links},
                         {"담당 변호사": token_a, "보험 담당자": token_b})
        self.assertEqual(owner.post(f"{case_base}/share-links", json={"label": "담당 변호사"}).status_code, 409)

        url_a, url_b = f"/api/shared/{token_a}/bang/Q%26A", f"/api/shared/{token_b}/bang/Q%26A"
        response = visitor_a.post(url_a, json={"title": "확인 요청", "text": "사고 자료를 검토해 주세요."})
        self.assertEqual(response.status_code, 200, response.text)
        post = response.json()["posts"][0]
        self.assertEqual(post["author_name"], "담당 변호사")
        self.assertTrue(post["can_edit"])
        self.assertEqual(visitor_b.get(url_b).json()["posts"], [])
        self.assertEqual(visitor_b.get(f"/api/shared/{token_b}/bang/{post['id']}/comments").status_code, 404)
        owner_post = owner.post(f"{case_base}/bang/Q%26A", json={"title": "DMA 안내", "text": "확인했습니다."}).json()["posts"][0]
        self.assertEqual([row["title"] for row in visitor_b.get(url_b).json()["posts"]], [owner_post["title"]])
        initial_owner = owner.get(f"{case_base}/bang?initial=true").json()["initial_posts"]
        initial_guest = visitor_b.get(f"/api/shared/{token_b}/bang?initial=true").json()["initial_posts"]
        self.assertEqual({row["title"] for row in initial_owner}, {post["title"], owner_post["title"]})
        self.assertEqual([row["title"] for row in initial_guest], [owner_post["title"]])
        self.assertTrue(all(row["section"] == "Q&A" for row in initial_owner))
        link_a = next(row for row in links if row["token"] == token_a)
        self.assertEqual({row["author_name"] for row in owner.get(f"{case_base}/bang/Q%26A?share={link_a['id']}").json()["posts"]},
                         {"담당 변호사", owner_post["author_name"]})

        visibility = owner.put(f"{case_base}/bang/{post['id']}/visibility", json={"visible_to_all": True})
        self.assertEqual(visibility.status_code, 200)
        self.assertIn(post["id"], [row["id"] for row in visitor_b.get(url_b).json()["posts"]])
        self.assertEqual(visitor_b.get(f"/api/shared/{token_b}/bang/{post['id']}/comments").status_code, 200)
        self.assertEqual(visitor_b.patch(f"/api/shared/{token_b}/bang/{post['id']}",
                                         json={"title": "변경", "text": "변경"}).status_code, 404)
        self.assertEqual(visitor_a.patch(f"/api/shared/{token_a}/bang/{post['id']}",
                                         json={"title": "수정됨", "text": "수정 내용"}).status_code, 200)
        self.assertEqual(visitor_a.delete(f"/api/shared/{token_a}/bang/{post['id']}").status_code, 204)
        with closing(sqlite3.connect(sqlite_store.DB_PATH)) as database:
            self.assertIsNone(database.execute("select id from bang_posts where id = ?", (post["id"],)).fetchone())
            self.assertIsNone(database.execute("select id from bang_comments where post_id = ?", (post["id"],)).fetchone())
        self.assertNotIn(post["id"], [row["id"] for row in owner.get(f"{case_base}/bang/Q%26A").json()["posts"]])

        self.assertEqual(owner.patch(f"{case_base}/share-links/{link_a['id']}/revoke").status_code, 200)
        self.assertEqual(visitor_a.get(f"/api/shared/{token_a}").status_code, 404)
        self.assertEqual(visitor_a.get(url_a).status_code, 404)
        self.assertEqual(visitor_a.post(url_a, json={"title": "차단", "text": "차단"}).status_code, 404)
        self.assertIsNotNone(next(row for row in owner.get(f"{case_base}/share-links").json()["links"]
                                  if row["id"] == link_a["id"])["revoked_at"])

    def test_share_link_status_can_restore_the_same_link(self):
        owner, other, visitor = _client(), _client("user2"), TestClient(app)
        case = _community_case(owner, "공유 상태 전환")
        links_url = f"/api/cases/{case['id']}/share-links"
        token = owner.post(links_url, json={"label": "담당자"}).json()["token"]
        link = owner.get(links_url).json()["links"][0]
        status_url = f"{links_url}/{link['id']}/status"
        shared_url = f"/api/shared/{token}"
        self.assertEqual(other.put(status_url, json={"enabled": False}).status_code, 403)
        self.assertEqual(visitor.get(shared_url).status_code, 200)

        for enabled, status in [(False, 404), (False, 404), (True, 200), (True, 200)]:
            response = owner.put(status_url, json={"enabled": enabled})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"enabled": enabled})
            self.assertEqual(visitor.get(shared_url).status_code, status)
            self.assertEqual(visitor.get(f"{shared_url}/bang").status_code, status)

        self.assertEqual(owner.get(links_url).json()["links"], [link])
        self.assertEqual(owner.put(f"{links_url}/missing/status", json={"enabled": True}).status_code, 404)

    def test_community_board_keeps_posts_separate_by_selected_chart_and_case(self):
        owner, visitor = _client(), TestClient(app)
        case = owner.post("/api/cases", json={"title": "유형별 커뮤니티", "accident_date": "2026-11-17"}).json()
        base = f"/api/cases/{case['id']}"
        board, section = f"{base}/bang", f"{base}/bang/Q%26A"
        owner.put(f"{base}/input", json={"statement": "앞차를 추돌했습니다."})
        self.assertTrue(store.add_bang_post(case["id"], "Q&A", "유형 선택 전 글", "기존 글", case["owner_id"], 200))
        self.assertIsNone(owner.get(board).json()["community_chart"])
        self.assertEqual(owner.get(section).status_code, 409)
        self.assertEqual(owner.post(section, json={"text": "유형 미선택"}).status_code, 409)
        unselected_share = owner.post(f"{base}/share-links").json()["token"]
        self.assertEqual(visitor.get(f"/api/shared/{unselected_share}/bang/Q%26A").status_code, 409)
        self.assertEqual(owner.put(f"{base}/selected-chart", json={"chart_no": "253"}).status_code, 200)
        metadata = owner.get(board).json()
        self.assertEqual(metadata["community_chart"]["chart_no"], "253")
        self.assertEqual(owner.get(section).json()["posts"], [])
        self.assertEqual(owner.get(f"{section}?board=legacy").status_code, 409)
        self.assertEqual(store.list_bang_posts(case["id"], "Q&A")[0]["title"], "유형 선택 전 글")
        first = owner.post(f"{section}?board=253", json={"text": "추돌 게시판 글"}).json()["posts"][0]

        self.assertEqual(owner.put(f"{base}/selected-chart", json={"chart_no": "245"}).status_code, 200)
        self.assertEqual(owner.get(section).json()["posts"], [])
        self.assertEqual(owner.post(f"{section}?board=253", json={"text": "오래 열어둔 화면"}).status_code, 409)
        second = owner.post(f"{section}?board=245", json={"text": "다른 유형 글"}).json()["posts"][0]
        token = owner.post(f"{base}/share-links").json()["token"]
        self.assertEqual(visitor.get(f"/api/shared/{token}/bang/Q%26A").json()["posts"][0]["id"], second["id"])

        other = owner.post("/api/cases", json={"title": "별도 사건", "accident_date": "2026-11-18"}).json()
        other_base = f"/api/cases/{other['id']}"
        owner.put(f"{other_base}/input", json={"statement": "앞차를 추돌했습니다."})
        owner.put(f"{other_base}/selected-chart", json={"chart_no": "245"})
        self.assertEqual(owner.get(f"{other_base}/bang/Q%26A").json()["posts"], [])

        self.assertEqual(owner.put(f"{base}/selected-chart", json={"chart_no": "253"}).status_code, 200)
        self.assertEqual([post["id"] for post in owner.get(section).json()["posts"]], [first["id"]])

    def test_community_reports_are_gone(self):
        owner = _client()
        case = _community_case(owner, "신고 없음 확인")
        board = f"/api/cases/{case['id']}/bang"
        post = owner.post(f"{board}/Q%26A", json={"text": "글"}).json()["posts"][0]
        self.assertNotIn("can_report", post)
        self.assertIn(owner.post(f"{board}/posts/{post['id']}/reports", json={"reason": "사유"}).status_code, (404, 405))

    def test_community_post_share_links_are_gone(self):
        owner = _client()
        case = _community_case(owner, "글 공유 없음 확인")
        workspace = f"/api/cases/{case['id']}"
        post = owner.post(f"{workspace}/bang/Q%26A", json={"title": "글", "text": "본문"}).json()["posts"][0]
        self.assertIn(owner.post(f"{workspace}/bang/posts/{post['id']}/share").status_code, (404, 405))
        case_token = owner.post(f"{workspace}/share-links").json()["token"]
        self.assertIn(TestClient(app).post(f"/api/shared/{case_token}/bang/posts/{post['id']}/share").status_code, (404, 405))
        self.assertEqual(TestClient(app).get("/api/community-posts/anything").status_code, 404)

    def test_sharer_sees_only_published_or_own_and_owner_content(self):
        """공유자 B는 공유자 A가 공개하지 않은 글·댓글을 볼 수 없다: 댓글 수, 주인 글의 A 댓글과 거기 달린 주인 답글 포함.
        사건 주인이 A의 글을 공개하면 그 글과 댓글은 모두에게 보인다."""
        owner = _client()
        case = _community_case(owner, "공유자 공개 범위")
        base = f"/api/cases/{case['id']}"
        token_a = owner.post(f"{base}/share-links", json={"label": "A"}).json()["token"]
        token_b = owner.post(f"{base}/share-links", json={"label": "B"}).json()["token"]
        sharer_a, sharer_b = TestClient(app), TestClient(app)
        own_post = owner.post(f"{base}/bang/Q%26A", json={"title": "주인 글", "text": "본문"}).json()["posts"][0]
        a_comment = sharer_a.post(f"/api/shared/{token_a}/bang/{own_post['id']}/comments", json={"text": "A 댓글"}).json()
        owner.post(f"{base}/bang/{own_post['id']}/comments", json={"text": "주인이 A에게 답글", "parent_id": a_comment["id"]})
        owner.post(f"{base}/bang/{own_post['id']}/comments", json={"text": "주인 댓글"})
        a_post = sharer_a.post(f"/api/shared/{token_a}/bang/Q%26A", json={"title": "A 글", "text": "A 본문"}).json()["posts"][0]
        sharer_a.post(f"/api/shared/{token_a}/bang/{a_post['id']}/comments", json={"text": "A 글의 A 댓글"})

        def b_view():
            posts = {post["title"]: post for post in sharer_b.get(f"/api/shared/{token_b}/bang/Q%26A").json()["posts"]}
            comments = [row["text"] for row in sharer_b.get(f"/api/shared/{token_b}/bang/{own_post['id']}/comments").json()["comments"]]
            return posts, comments

        posts, comments = b_view()
        self.assertEqual(list(posts), ["주인 글"])
        self.assertEqual(posts["주인 글"]["comment_count"], 1)
        self.assertEqual(comments, ["주인 댓글"])
        self.assertEqual(sharer_b.get(f"/api/shared/{token_b}/bang/{a_post['id']}/comments").status_code, 404)
        initial = sharer_b.get(f"/api/shared/{token_b}/bang?initial=1").json()["initial_posts"]
        self.assertEqual([(post["title"], post["comment_count"]) for post in initial], [("주인 글", 1)])
        # B는 보이지 않는 A 댓글에 답글을 달 수 없다
        self.assertEqual(sharer_b.post(f"/api/shared/{token_b}/bang/{own_post['id']}/comments",
                                       json={"text": "답글", "parent_id": a_comment["id"]}).status_code, 404)
        # A 본인은 자기 댓글과 그 답글을 본다
        a_sees = [row["text"] for row in sharer_a.get(f"/api/shared/{token_a}/bang/{own_post['id']}/comments").json()["comments"]]
        self.assertEqual(a_sees, ["A 댓글", "주인이 A에게 답글", "주인 댓글"])
        # 주인이 A 글을 공개하면 B에게도 글과 댓글이 보인다
        self.assertEqual(owner.put(f"{base}/bang/{a_post['id']}/visibility", json={"visible_to_all": True}).status_code, 200)
        posts, _ = b_view()
        self.assertEqual((posts["A 글"]["comment_count"]), 1)
        self.assertEqual([row["text"] for row in sharer_b.get(f"/api/shared/{token_b}/bang/{a_post['id']}/comments").json()["comments"]],
                         ["A 글의 A 댓글"])

    def test_community_reply_to_example_comment_keeps_its_parent(self):
        client = _client()
        case = client.post("/api/cases", json={"title": "예시 댓글 답글", "accident_date": "2026-11-17"}).json()
        base = f"/api/cases/{case['id']}/bang"
        url = f"{base}/examples/dashcam-time/comments"
        self.assertEqual(client.post(url, json={"text": "없는 댓글의 답글", "example_parent_id": 99}).status_code, 404)
        self.assertIsNone(client.get(url).json()["post_id"])

        response = client.post(url, json={"text": "예시 답글에 달린 답글", "example_parent_id": 2})
        self.assertEqual(response.status_code, 201, response.text)
        reply = response.json()
        self.assertEqual(reply["example_parent_id"], 2)
        self.assertIsNone(reply["parent_id"])
        self.assertTrue(reply["can_edit"])
        nested = client.post(url, json={"text": "중첩 답글", "parent_id": reply["id"]})
        self.assertEqual(nested.status_code, 201, nested.text)
        self.assertEqual(nested.json()["parent_id"], reply["id"])
        reply_url = f"{base}/{reply['post_id']}/comments/{reply['id']}"
        self.assertEqual(client.patch(reply_url, json={"text": "수정한 답글"}).status_code, 200)
        reloaded = _client().get(url).json()["comments"][0]
        self.assertEqual((reloaded["text"], reloaded["example_parent_id"]), ("수정한 답글", 2))
        self.assertEqual(client.delete(f"{base}/{reply['post_id']}/comments/{nested.json()['id']}").status_code, 204)
        self.assertEqual(client.delete(reply_url).status_code, 204)
        self.assertEqual(client.get(url).json()["comments"], [])

    def test_community_example_comments_are_saved_with_author_and_count(self):
        client = _client()
        case = _community_case(client, "예시 댓글")
        base = f"/api/cases/{case['id']}/bang"
        example_path = "examples/dashcam-time/comments"
        url = f"{base}/{example_path}"
        self.assertEqual(client.get(url).json(), {"post_id": None, "comments": []})
        self.assertEqual(client.post(f"{base}/examples/missing/comments", json={"text": "댓글"}).status_code, 404)

        response = client.post(url, json={"text": "내 댓글"})
        self.assertEqual(response.status_code, 201, response.text)
        comment = response.json()
        self.assertTrue(comment["can_edit"])
        self.assertTrue(comment["can_delete"])
        reply = client.post(url, json={"text": "답글", "parent_id": comment["id"]})
        self.assertEqual(reply.status_code, 201, reply.text)
        self.assertEqual(reply.json()["post_id"], comment["post_id"])
        comment_url = f"{base}/{comment['post_id']}/comments/{comment['id']}"
        changed = client.patch(comment_url, json={"text": "수정한 댓글"})
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertTrue(changed.json()["edited_at"])

        reopened = _client().get(url).json()
        self.assertEqual(reopened["comments"][0]["text"], "수정한 댓글")
        self.assertEqual(client.get(f"{base}/Q%26A").json()["posts"], [])
        self.assertEqual(len(reopened["comments"]), 2)
        token = client.post(f"/api/cases/{case['id']}/share-links").json()["token"]
        shared = TestClient(app).get(f"/api/shared/{token}/bang/{example_path}").json()
        self.assertFalse(shared["comments"][0]["can_edit"])
        self.assertFalse(shared["comments"][0]["can_delete"])
        self.assertEqual(_client("user2").delete(comment_url).status_code, 403)
        self.assertEqual(client.delete(comment_url).status_code, 204)
        self.assertIsNone(client.get(url).json()["comments"][0]["parent_id"])
        self.assertEqual(len(client.get(url).json()["comments"]), 1)

    def test_community_nested_replies_belong_to_a_comment_on_the_same_post(self):
        client = _client()
        case = _community_case(client, "답글 확인")
        case_url = f"/api/cases/{case['id']}"
        posts_url = f"{case_url}/bang/Q%26A"
        post_id = client.post(posts_url, json={"text": "첫 글"}).json()["posts"][0]["id"]
        other_post_id = client.post(posts_url, json={"text": "다른 글"}).json()["posts"][0]["id"]
        comments_url = f"{case_url}/bang/{post_id}/comments"
        parent = client.post(comments_url, json={"text": "원댓글"}).json()
        self.assertIsNone(parent["parent_id"])
        response = client.post(comments_url, json={"text": "답글", "parent_id": parent["id"]})
        self.assertEqual(response.status_code, 201, response.text)
        reply = response.json()
        self.assertEqual(reply["parent_id"], parent["id"])
        self.assertTrue(reply["can_edit"])
        nested_response = client.post(comments_url, json={"text": "두 번째 단계", "parent_id": reply["id"]})
        self.assertEqual(nested_response.status_code, 201, nested_response.text)
        nested = nested_response.json()
        self.assertEqual(client.post(f"{case_url}/bang/{other_post_id}/comments",
                                     json={"text": "다른 글 답글", "parent_id": parent["id"]}).status_code, 404)
        token = client.post(f"{case_url}/share-links").json()["token"]
        shared = TestClient(app).get(f"/api/shared/{token}/bang/{post_id}/comments").json()["comments"]
        self.assertEqual([(item["id"], item["parent_id"]) for item in shared],
                         [(parent["id"], None), (reply["id"], parent["id"]), (nested["id"], reply["id"])])
        self.assertFalse(shared[1]["can_edit"])
        self.assertEqual(client.delete(f"{comments_url}/{parent['id']}").status_code, 204)
        self.assertEqual(client.get(comments_url).json()["comments"], [{**reply, "parent_id": None}, nested])

    def test_community_retired_categories_are_hidden_with_existing_posts_preserved(self):
        client = _client()
        case = client.post("/api/cases", json={"title": "게시판 분류 확인", "accident_date": "2026-11-17"}).json()
        case_url = f"/api/cases/{case['id']}"
        board_url = f"{case_url}/bang"
        self.assertEqual(client.get(board_url).json()["sections"], ["자료공유", "Q&A"])
        self.assertTrue(store.add_bang_post(case["id"], "기타", "이전 글", "기존 본문", case["owner_id"], 200))
        self.assertTrue(store.add_bang_post(case["id"], "와글와글", "자유 글", "기존 본문", case["owner_id"], 200))
        token = client.post(f"{case_url}/share-links").json()["token"]
        for section in ("기타", "와글와글"):
            url = f"{board_url}/{quote(section)}"
            self.assertEqual(client.get(url).status_code, 404)
            self.assertEqual(client.post(url, json={"title": "제목", "text": "본문"}).status_code, 404)
            self.assertEqual(TestClient(app).get(f"/api/shared/{token}/bang/{quote(section)}").status_code, 404)
            self.assertEqual(len(store.list_bang_posts(case["id"], section)), 1)

    def test_community_attachments_are_saved_with_post_and_scoped_to_case(self):
        owner = _client()
        case = _community_case(owner, "첨부 확인")
        case_url = f"/api/cases/{case['id']}"
        board = f"{case_url}/bang/{quote('자료공유')}"
        payload = {"title": "첨부 글", "text": "본문", "attachments": [
            {"name": "메모.txt", "data": base64.b64encode("첨부 내용".encode()).decode()},
            {"name": "사진.png", "data": base64.b64encode(b"\x89PNG\r\n\x1a\nfixture").decode()},
        ]}
        invalid = {**payload, "attachments": [{"name": "잘못된.pdf", "data": payload["attachments"][0]["data"]}]}
        self.assertEqual(owner.post(f"{board}/with-attachments", json=invalid).status_code, 400)
        self.assertEqual(owner.get(board).json()["posts"], [])

        response = owner.post(f"{board}/with-attachments", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        post = response.json()["posts"][0]
        post_url = f"{case_url}/bang/{post['id']}"
        reopened = _client()
        metadata = reopened.get(f"{post_url}/attachments").json()["attachments"]
        self.assertEqual([file["name"] for file in metadata], ["메모.txt", "사진.png"])
        document_url = f"{post_url}/attachments/{metadata[0]['id']}"
        image_url = f"{post_url}/attachments/{metadata[1]['id']}"
        self.assertEqual(reopened.get(document_url).content, "첨부 내용".encode())
        self.assertTrue(reopened.get(document_url).headers["content-disposition"].startswith("attachment"))
        self.assertTrue(reopened.get(image_url).headers["content-disposition"].startswith("inline"))
        self.assertTrue(reopened.get(f"{image_url}?download=1").headers["content-disposition"].startswith("attachment"))
        self.assertEqual(_client("user2").get(document_url).status_code, 403)
        another = owner.post("/api/cases", json={"title": "다른 사건", "accident_date": "2026-11-18"}).json()
        self.assertEqual(owner.get(document_url.replace(case_url, f"/api/cases/{another['id']}")).status_code, 404)
        token = owner.post(f"{case_url}/share-links").json()["token"]
        shared_url = document_url.replace(case_url, f"/api/shared/{token}")
        self.assertEqual(TestClient(app).get(shared_url).content, "첨부 내용".encode())
        self.assertEqual(owner.delete(post_url).status_code, 204)
        self.assertEqual(owner.get(document_url).status_code, 404)

    def test_shared_post_attachment_edit_replaces_and_removes_atomically(self):
        owner = _client()
        case = _community_case(owner, "공유 첨부 수정")
        case_url = f"/api/cases/{case['id']}"
        token = owner.post(f"{case_url}/share-links", json={"label": "담당 변호사"}).json()["token"]
        shared_base = f"/api/shared/{token}/bang"
        original = {"name": "기존.txt", "data": base64.b64encode(b"original").decode()}
        created = TestClient(app).post(f"{shared_base}/{quote('자료공유')}/with-attachments",
                                       json={"title": "원본", "text": "본문", "attachments": [original]})
        self.assertEqual(created.status_code, 201, created.text)
        post_id = created.json()["posts"][0]["id"]
        edit_url = f"{shared_base}/{post_id}/with-attachments"
        files_url = f"{shared_base}/{post_id}/attachments"
        first = TestClient(app).get(files_url).json()["attachments"]
        self.assertEqual(first[0]["size"], 8)
        replacement = {"name": "교체.txt", "data": base64.b64encode(b"replaced").decode()}
        invalid = TestClient(app).patch(edit_url, json={"title": "변경", "text": "본문 변경",
                                                       "keep_attachment_ids": [first[0]["id"], 999999],
                                                       "attachments": [replacement]})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(TestClient(app).get(files_url).json()["attachments"], first)
        self.assertEqual(owner.get(f"{case_url}/bang/Q%26A").status_code, 200)
        self.assertEqual(_client("user2").patch(f"{case_url}/bang/{post_id}/with-attachments",
                                                  json={"title": "침입", "text": "변경", "keep_attachment_ids": []}).status_code, 403)
        changed = TestClient(app).patch(edit_url, json={"title": "교체 완료", "text": "본문 변경",
                                                       "keep_attachment_ids": [], "attachments": [replacement]})
        self.assertEqual(changed.status_code, 200, changed.text)
        current = TestClient(app).get(files_url).json()["attachments"]
        self.assertEqual([row["name"] for row in current], ["교체.txt"])
        self.assertEqual(TestClient(app).get(f"{files_url}/{first[0]['id']}").status_code, 404)
        self.assertEqual(TestClient(app).get(f"{files_url}/{current[0]['id']}").content, b"replaced")
        self.assertEqual(owner.get(f"{case_url}/bang/{quote('자료공유')}").json()["posts"][0]["title"], "교체 완료")
        removed = TestClient(app).patch(edit_url, json={"title": "삭제 완료", "text": "본문",
                                                       "keep_attachment_ids": [], "attachments": []})
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(TestClient(app).get(files_url).json()["attachments"], [])

    def test_community_posts_and_comments_survive_a_new_process(self):
        client = _client()
        case = _community_case(client, "게시판 저장 확인")
        case_url = f"/api/cases/{case['id']}"
        posts_url = f"{case_url}/bang/Q%26A"
        created = client.post(posts_url, json={"title": "저장할 제목", "text": "저장할 본문"})
        self.assertEqual(created.status_code, 200, created.text)
        post = created.json()["posts"][0]
        self.assertEqual((post["title"], post["text"]), ("저장할 제목", "저장할 본문"))
        self.assertEqual(client.post(posts_url, json={"title": " ", "text": "본문"}).status_code, 400)
        legacy = client.post(posts_url, json={"text": "기존 첫 줄\n기존 본문"}).json()["posts"][0]
        self.assertEqual((legacy["title"], legacy["text"]), ("기존 첫 줄", "기존 첫 줄\n기존 본문"))
        comments_url = f"{case_url}/bang/{post['id']}/comments"
        self.assertEqual(client.get(comments_url).json(), {"comments": []})
        self.assertEqual(client.post(comments_url, json={"text": "   "}).status_code, 400)
        saved = client.post(comments_url, json={"text": "저장할 댓글"})
        self.assertEqual(saved.status_code, 201, saved.text)
        self.assertEqual(next(item["comment_count"] for item in client.get(posts_url).json()["posts"]
                              if item["id"] == post["id"]), 1)

        restarted = subprocess.check_output([
            sys.executable, "-c",
            "import json, sys; from app.api.routes.bang import _posts, _comments; "
            "print(json.dumps([_posts(sys.argv[1], 'Q&A', chart_no='253'), _comments(sys.argv[1], int(sys.argv[2]), sys.argv[3])]))",
            case["id"], str(post["id"]), case["owner_id"],
        ], cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "DEMO_DB_PATH": str(sqlite_store.DB_PATH)}, timeout=15)
        posts_after_restart, comments_after_restart = loads(restarted)
        reopened = next(item for item in posts_after_restart["posts"] if item["id"] == post["id"])
        self.assertEqual((reopened["title"], reopened["text"]), ("저장할 제목", "저장할 본문"))
        self.assertEqual(comments_after_restart["comments"], [saved.json()])

        other_case = client.post("/api/cases", json={"title": "다른 사건", "accident_date": "2026-11-17"}).json()
        wrong_case_url = f"/api/cases/{other_case['id']}/bang/{post['id']}/comments"
        self.assertEqual(client.get(wrong_case_url).status_code, 404)
        self.assertEqual(client.post(wrong_case_url, json={"text": "다른 사건의 댓글"}).status_code, 404)
        self.assertEqual(_client("user2").post(comments_url, json={"text": "다른 계정의 댓글"}).status_code, 403)

        token = client.post(f"{case_url}/share-links").json()["token"]
        shared_url = f"/api/shared/{token}/bang/{post['id']}/comments"
        visitor = TestClient(app)
        self.assertEqual(visitor.get(shared_url).json(),
                         {"comments": [{**saved.json(), "can_edit": False, "can_delete": False}]})
        shared_comment = visitor.post(shared_url, json={"text": "공유 링크에서 작성"})
        self.assertEqual(shared_comment.status_code, 201)
        self.assertEqual(shared_comment.json()["author_name"], "공유자")

    def test_community_delete_keeps_other_peoples_comments(self):
        owner = _client()
        case = _community_case(owner, "삭제된 글 자리 확인")
        case_url = f"/api/cases/{case['id']}"
        posts_url = f"{case_url}/bang/Q%26A"
        self.assertTrue(store.add_bang_post(case["id"], "type:253:Q&A", "지울 글", "본문", case["owner_id"], 200,
                                            attachments=[("메모.txt", "text/plain", b"sample")]))
        post = owner.get(posts_url).json()["posts"][0]
        post_url = f"{case_url}/bang/{post['id']}"
        mine = owner.post(f"{post_url}/comments", json={"text": "내 댓글"}).json()
        theirs = store.add_bang_comment(case["id"], post["id"], "다른 사람 답글", "share:someone", parent_id=mine["id"])
        self.assertTrue(theirs)

        self.assertEqual(owner.delete(post_url).status_code, 204)
        removed = owner.get(posts_url).json()["posts"][0]
        self.assertEqual((removed["id"], removed["title"], removed["text"]), (post["id"], "삭제된 글입니다", ""))
        self.assertTrue(removed["removed"])
        self.assertFalse(removed["can_edit"] or removed["can_delete"])
        self.assertEqual([c["text"] for c in owner.get(f"{post_url}/comments").json()["comments"]], ["내 댓글", "다른 사람 답글"])
        self.assertEqual(owner.get(f"{post_url}/attachments").json()["attachments"], [])
        self.assertEqual(owner.patch(post_url, json={"title": "되살리기", "text": "다시"}).status_code, 404)
        self.assertEqual(owner.delete(post_url).status_code, 404)
        self.assertEqual(owner.post(f"{post_url}/comments", json={"text": "남은 댓글에 이어서"}).status_code, 201)

    def test_community_delete_requires_the_author_and_removes_comments(self):
        owner, other = _client(), _client("user2")
        case = _community_case(owner, "글 삭제 확인")
        case_url = f"/api/cases/{case['id']}"
        posts_url = f"{case_url}/bang/Q%26A"
        created = owner.post(posts_url, json={"title": "내 글", "text": "내용"})
        self.assertEqual(created.status_code, 200, created.text)
        post = created.json()["posts"][0]
        self.assertTrue(post["can_delete"])
        self.assertNotIn("author_id", post)
        post_url = f"{case_url}/bang/{post['id']}"
        self.assertEqual(owner.post(f"{post_url}/comments", json={"text": "댓글"}).status_code, 201)

        other_id = other.get("/api/session").json()["user"]["id"]
        self.assertTrue(store.add_bang_post(case["id"], "type:253:Q&A", "다른 작성자 글", "내용", other_id, 200))
        other_post = owner.get(posts_url).json()["posts"][0]
        self.assertFalse(other_post["can_delete"])
        self.assertEqual(owner.delete(f"{case_url}/bang/{other_post['id']}").status_code, 404)
        self.assertEqual(other.delete(post_url).status_code, 403)
        visitor = TestClient(app)
        self.assertEqual(visitor.delete(post_url).status_code, 401)
        token = owner.post(f"{case_url}/share-links").json()["token"]
        shared = visitor.get(f"/api/shared/{token}/bang/Q%26A").json()["posts"]
        self.assertTrue(all(not item["can_delete"] and "author_id" not in item for item in shared))
        self.assertEqual(visitor.delete(f"/api/shared/{token}/bang/{post['id']}").status_code, 404)

        self.assertEqual(owner.delete(post_url).status_code, 204)
        self.assertEqual(owner.delete(post_url).status_code, 404)
        self.assertEqual(owner.get(f"{post_url}/comments").status_code, 404)
        self.assertEqual([item["id"] for item in owner.get(posts_url).json()["posts"]], [other_post["id"]])
        with closing(sqlite3.connect(sqlite_store.DB_PATH)) as database:
            count = database.execute("select count(*) from bang_comments where post_id = ?", (post["id"],)).fetchone()[0]
            row = database.execute("select id from bang_posts where id = ?", (post["id"],)).fetchone()
        self.assertEqual(count, 0)
        self.assertIsNone(row)

    def test_community_edit_requires_the_author_and_preserves_comments(self):
        owner, other = _client(), _client("user2")
        case = _community_case(owner, "글 수정 확인")
        case_url = f"/api/cases/{case['id']}"
        posts_url = f"{case_url}/bang/Q%26A"
        original = owner.post(posts_url, json={"title": "원래 제목", "text": "원래 본문"}).json()["posts"][0]
        self.assertTrue(original["can_edit"])
        post_url = f"{case_url}/bang/{original['id']}"
        comments_url = f"{post_url}/comments"
        comment = owner.post(comments_url, json={"text": "기존 댓글"}).json()
        changes = {"title": "새 제목", "text": "새 본문"}

        self.assertEqual(other.patch(post_url, json=changes).status_code, 403)
        self.assertEqual(owner.patch(post_url, json={**changes, "title": " "}).status_code, 400)
        other_id = other.get("/api/session").json()["user"]["id"]
        self.assertTrue(store.add_bang_post(case["id"], "type:253:Q&A", "다른 작성자 글", "본문", other_id, 200))
        other_post = owner.get(posts_url).json()["posts"][0]
        self.assertFalse(other_post["can_edit"])
        self.assertEqual(owner.patch(f"{case_url}/bang/{other_post['id']}", json=changes).status_code, 404)

        updated = owner.patch(post_url, json=changes)
        self.assertEqual(updated.status_code, 200, updated.text)
        edited_at = updated.json()["edited_at"]
        self.assertIsNone(original["edited_at"])
        self.assertGreaterEqual(datetime.fromisoformat(edited_at), datetime.fromisoformat(original["at"]))
        self.assertEqual(updated.json(), {**changes, "edited_at": edited_at})
        saved = next(post for post in owner.get(posts_url).json()["posts"] if post["id"] == original["id"])
        self.assertEqual(saved, {**original, **changes, "comment_count": 1, "edited_at": edited_at})
        self.assertEqual(owner.get(comments_url).json(), {"comments": [comment]})
        token = owner.post(f"{case_url}/share-links").json()["token"]
        shared = TestClient(app)
        shared_posts = shared.get(f"/api/shared/{token}/bang/Q%26A").json()["posts"]
        self.assertTrue(all(not post["can_edit"] for post in shared_posts))
        self.assertEqual(shared.patch(f"/api/shared/{token}/bang/{original['id']}", json=changes).status_code, 404)

    def test_community_comment_edit_and_delete_are_scoped_to_author_and_post(self):
        owner, other = _client(), _client("user2")
        nickname = owner.get("/api/session").json()["user"]["nickname"]
        case = _community_case(owner, "댓글 수정 확인")
        case_url = f"/api/cases/{case['id']}"
        posts_url = f"{case_url}/bang/Q%26A"
        post = owner.post(posts_url, json={"title": "제목", "text": "본문"}).json()["posts"][0]
        self.assertEqual(post["author_name"], nickname)
        self.assertNotIn("author_id", post)
        self.assertNotIn("email", post)
        comments_url = f"{case_url}/bang/{post['id']}/comments"
        original = owner.post(comments_url, json={"text": "원래 댓글"}).json()
        self.assertTrue(original["can_edit"])
        self.assertTrue(original["can_delete"])
        self.assertEqual(original["author_name"], nickname)
        self.assertNotIn("author_id", original)
        self.assertNotIn("email", original)
        edit_url = f"{comments_url}/{original['id']}"
        changes = {"text": "수정한 댓글"}
        self.assertEqual(other.patch(edit_url, json=changes).status_code, 403)
        self.assertEqual(other.delete(edit_url).status_code, 403)
        self.assertEqual(TestClient(app).delete(edit_url).status_code, 401)
        self.assertEqual(owner.patch(edit_url, json={"text": " "}).status_code, 400)

        other_user = other.get("/api/session").json()["user"]
        other_comment = store.add_bang_comment(case["id"], post["id"], "다른 댓글", other_user["id"])
        self.assertEqual(owner.get(comments_url).json()["comments"][1]["author_name"], other_user["nickname"])
        self.assertEqual(owner.patch(f"{comments_url}/{other_comment['id']}", json=changes).status_code, 404)
        self.assertFalse(owner.get(comments_url).json()["comments"][1]["can_edit"])
        self.assertFalse(owner.get(comments_url).json()["comments"][1]["can_delete"])
        self.assertEqual(owner.delete(f"{comments_url}/{other_comment['id']}").status_code, 404)
        other_post = owner.post(posts_url, json={"title": "다른 글", "text": "본문"}).json()["posts"][0]
        self.assertEqual(owner.patch(f"{case_url}/bang/{other_post['id']}/comments/{original['id']}",
                                     json=changes).status_code, 404)
        self.assertEqual(owner.delete(f"{case_url}/bang/{other_post['id']}/comments/{original['id']}").status_code, 404)

        saved = owner.patch(edit_url, json=changes)
        self.assertEqual(saved.status_code, 200, saved.text)
        edited_at = saved.json()["edited_at"]
        self.assertIsNone(original["edited_at"])
        self.assertGreaterEqual(datetime.fromisoformat(edited_at), datetime.fromisoformat(original["at"]))
        saved_comments = owner.get(comments_url).json()["comments"]
        self.assertEqual(saved_comments[0], {**original, **changes, "edited_at": edited_at})
        self.assertIsNone(saved_comments[1]["edited_at"])
        token = owner.post(f"{case_url}/share-links").json()["token"]
        shared_url = f"/api/shared/{token}/bang/{post['id']}/comments"
        shared = TestClient(app)
        shared_posts = shared.get(f"/api/shared/{token}/bang/Q%26A").json()["posts"]
        self.assertEqual(next(item["author_name"] for item in shared_posts if item["id"] == post["id"]), nickname)
        self.assertEqual(shared.get(shared_url).json()["comments"][0],
                         {**original, **changes, "edited_at": edited_at, "can_edit": False, "can_delete": False})
        self.assertIn(shared.patch(f"{shared_url}/{original['id']}", json=changes).status_code, (404, 405))
        self.assertIn(shared.delete(f"{shared_url}/{original['id']}").status_code, (404, 405))

        self.assertEqual(owner.delete(edit_url).status_code, 204)
        self.assertEqual(owner.delete(edit_url).status_code, 404)
        self.assertEqual([item["id"] for item in owner.get(comments_url).json()["comments"]], [other_comment["id"]])
        saved_post = next(item for item in owner.get(posts_url).json()["posts"] if item["id"] == post["id"])
        self.assertEqual(saved_post["comment_count"], 1)

    def test_uploaded_documents_use_content_without_filling_receipt_numbers(self):
        client = _client()
        case = client.post("/api/cases", json={"title": "사고 서류 분류", "accident_date": "2026-11-17"}).json()
        endpoint = f"/api/cases/{case['id']}"
        draft_url = f"{endpoint}/ai/document-draft"
        insurance = "가상손해보험 자동차보험 사고접수 안내\n사고접수번호: INS-2026-17\n사고 장소: 가상 교차로"
        police = "가상경찰서 교통사고사실확인원\n교통사고 접수번호: POL-2026-42"
        statement = "운전자 사고경위서\n사고일: 2026년 11월 16일\n앞차와 접촉했습니다."
        responses = [
            {"document_type": "insurance_receipt", "fields": {
                "insurance_claim_number": {"value": "INS-2026-17", "quote": "사고접수번호: INS-2026-17"},
                "police_report_number": {"value": "INS-2026-17", "quote": "사고접수번호: INS-2026-17"},
                "place": {"value": "다른 교차로", "quote": "사고 장소: 다른 교차로"},
                "accident_date": {"value": "2026-11-16", "quote": "사고 장소: 가상 교차로"},
            }},
            {"document_type": "police_confirmation", "fields": {
                "police_report_number": {"value": "POL-2026-42", "quote": "교통사고 접수번호: POL-2026-42"},
            }},
            {"document_type": "statement", "fields": {
                "accident_date": {"value": "2026-11-16", "quote": "사고일: 2026년 11월 16일"},
                "statement": {"value": "앞차와 접촉했습니다.", "quote": "앞차와 접촉했습니다."},
            }},
            {"document_type": "unknown", "fields": {"place": {"value": insurance, "quote": insurance}}},
        ]
        with patch.object(llm, "extract_document_fields", side_effect=responses) as extract:
            drafts = [client.post(draft_url, content=text.encode(), headers={"X-File-Name": "unknown.pdf"})
                      for text in (insurance, police, statement, insurance)]
        self.assertEqual(extract.call_args_list[0].args, (insurance, insurance.encode(), "text/plain"))
        self.assertTrue(all(draft.status_code == 200 for draft in drafts))
        self.assertEqual([draft.json()["document_type"] for draft in drafts],
                         ["insurance_receipt", "police_confirmation", "statement", "unknown"])
        self.assertEqual([draft.json()["input"] for draft in drafts], [
            {}, {}, {"accident_date": "2026-11-16", "statement": "앞차와 접촉했습니다."}, {},
        ])
        workspace = client.get(f"{endpoint}/workspace").json()
        self.assertFalse(workspace["input"])
        self.assertEqual(workspace["case"]["accident_date"], "2026-11-17")
        fields = {key: value for draft in drafts for key, value in draft.json()["input"].items()}
        self.assertEqual(client.put(f"{endpoint}/input", json=fields).status_code, 200)
        client.put(f"{endpoint}/input", json={"statement": "사고 경위를 보완했습니다."})
        saved = client.get(f"{endpoint}/workspace").json()["input"]
        self.assertNotIn("insurance_claim_number", saved)
        self.assertNotIn("police_report_number", saved)
        self.assertFalse(saved.get("case_number"))
        self.assertEqual(_client("user2").post(draft_url, content=police.encode()).status_code, 403)

    def test_scanned_pdf_is_sent_as_visual_document(self):
        client = _client()
        case = client.post("/api/cases", json={"title": "스캔 서류 분류", "accident_date": "2026-11-17"}).json()
        buffer = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.write(buffer)
        payload = buffer.getvalue()
        with patch.object(llm, "extract_document_fields", return_value={"document_type": "unknown"}) as extract:
            response = client.post(f"/api/cases/{case['id']}/ai/document-draft", content=payload)
        self.assertEqual(response.status_code, 200)
        extract.assert_called_once_with("", payload, "application/pdf")

    def test_date_based_number_is_unique_and_keeps_the_original_case_and_share_link(self):
        client = _client()
        case = client.post("/api/cases", json={"title": "원래 사건명", "accident_date": "2026-11-17"}).json()
        endpoint = f"/api/cases/{case['id']}"
        number = case["case_number"]
        self.assertRegex(number, rf"^{_today_prefix()}-\d{{5}}$")  # 사고일이 아니라 만든 날(한국 시간)
        self.assertEqual(case["case_number"], number)
        another = client.post("/api/cases", json={"title": "같은 날 사고", "accident_date": "2026-11-17"}).json()
        self.assertEqual(int(another["case_number"].split("-")[1]), int(number.split("-")[1]) + 1)
        listed = next(row for row in client.get("/api/cases").json()["cases"] if row["id"] == case["id"])
        self.assertEqual(listed["case_number"], number)
        self.assertEqual(client.get(endpoint).json()["case_number"], number)
        token = client.post(f"{endpoint}/share-links").json()["token"]
        payload = {"title": "수정한 사건명", "case_number": "교통-2026-001", "statement": "앞차와 접촉했습니다.",
                   "insurance_claim_number": "INS-2026-17", "police_report_number": "POL-2026-42"}

        invalid = client.put(f"{endpoint}/input", json={**payload, "case_number": "가" * 101})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(client.get(endpoint).json()["title"], "원래 사건명")
        self.assertEqual(client.put(f"{endpoint}/input", json=payload).status_code, 200)
        self.assertEqual(client.put(f"{endpoint}/input", json={"statement": "사고 경위를 보완했습니다."}).status_code, 200)

        listed = next(row for row in client.get("/api/cases").json()["cases"] if row["id"] == case["id"])
        self.assertEqual((listed["title"], listed["case_number"]), (payload["title"], number))
        self.assertEqual(client.get(f"{endpoint}/workspace").json()["case"]["case_number"], number)
        shared = TestClient(app).get(f"/api/shared/{token}").json()
        self.assertEqual(shared["case"]["id"], case["id"])
        self.assertEqual(shared["case"]["title"], payload["title"])
        self.assertEqual(shared["case"]["case_number"], number)
        stored = store.get_case_input(case["id"])
        for legacy_field in ("case_number", "insurance_claim_number", "police_report_number"):
            self.assertNotIn(legacy_field, shared["input"])
            self.assertEqual(stored[legacy_field], payload[legacy_field])

    def test_case_numbers_start_at_one_for_each_created_day_and_remain_unique_when_created_together(self):
        with sqlite_store._db():
            pass
        # 2000-02-03 10:00 UTC = 한국 2000-02-03 19:00
        with patch.object(sqlite_store, "datetime", _FixedClock("2000-02-03T10:00:00+00:00")):
            with ThreadPoolExecutor(max_workers=5) as executor:
                cases = list(executor.map(
                    lambda index: store.create_case(f"순번 확인 {index}", "1999-12-31", f"user{index}"),
                    range(10),
                ))
        self.assertEqual(sorted(case["case_number"] for case in cases),
                         [f"20000203-{number:05d}" for number in range(1, 11)])
        # 2000-02-03 15:30 UTC = 한국 2000-02-04 00:30 → 한국 날짜로 다음 날이라 00001부터 다시 센다
        with patch.object(sqlite_store, "datetime", _FixedClock("2000-02-03T15:30:00+00:00")):
            next_day = store.create_case("다음 날", "1999-12-31", "user1")
        self.assertEqual(next_day["case_number"], "20000204-00001")
        # 사고일을 고쳐도 사건번호는 그대로다
        store.save_case_input(cases[0]["id"], {"statement": "사고일 정정"}, accident_date="2000-01-15")
        saved = store.get_created_case(cases[0]["id"])
        self.assertEqual((saved["accident_date"], saved["case_number"]), ("2000-01-15", cases[0]["case_number"]))

    def test_old_case_tables_are_reset_once_and_logins_are_kept(self):
        """예전 구조(신고 표·deleted_at 칸 등)면 처음 열 때 사건 데이터와 원본 파일만 지우고 로그인 표는 남긴다."""
        with tempfile.TemporaryDirectory() as folder:
            path, uploads = Path(folder) / "old.sqlite3", Path(folder) / "uploads"
            (uploads / "CASE-OLD").mkdir(parents=True)
            (uploads / "CASE-OLD" / "file").write_bytes(b"x")
            with closing(sqlite3.connect(path)) as database, database:
                database.executescript("""
                    create table auth_users (id text primary key, provider text not null, provider_user_id text not null,
                        email_ciphertext blob not null, nickname text, nickname_key text unique, created_at text not null);
                    insert into auth_users values ('u1', 'email', 'p1', x'00', '사라', null, '2026-12-01');
                    create table created_cases (id text primary key, title text, accident_date text, created_at text,
                        owner_id text, case_number text);
                    insert into created_cases values ('CASE-OLD', '예전', '2026-12-01', '2026-12-01', 'u1', '20261201-00001');
                    create table bang_posts (id integer primary key, case_id text, section text, text text,
                        created_at text, deleted_at text);
                    create table bang_post_reports (post_id integer, reporter_id text, reason text, created_at text);
                """)
            with patch.object(sqlite_store, "DB_PATH", path), patch.object(sqlite_store, "UPLOAD_DIR", uploads):
                self.assertEqual(sqlite_store.list_created_cases("u1"), [])
                with sqlite_store._db() as connection:
                    self.assertEqual(connection.execute("select nickname from auth_users").fetchone()[0], "사라")
                    self.assertIsNone(connection.execute("select 1 from sqlite_master where name = 'bang_post_reports'").fetchone())
                    self.assertNotIn("deleted_at", {row[1] for row in connection.execute("pragma table_info(bang_posts)")})
                self.assertFalse(uploads.exists())
                case = sqlite_store.create_case("새 사건", "2026-12-01", "u1")  # 새 구조로 정상 동작
                self.assertEqual([row["id"] for row in sqlite_store.list_created_cases("u1")], [case["id"]])
                with sqlite_store._db():  # 두 번째로 열 때는 지우지 않는다
                    pass
                self.assertEqual(len(sqlite_store.list_created_cases("u1")), 1)
                # 예전 코드가 옛 표를 다시 만들어도, 초기화 표시가 있어 새 프로세스에서 다시 지우지 않는다
                with sqlite_store._db() as connection:
                    connection.execute("create table bang_post_reports (post_id integer)")
                sqlite_store._old_checked.discard(path)
                self.assertEqual(len(sqlite_store.list_created_cases("u1")), 1)

    def test_accident_date_edit_keeps_number_and_preserves_sharing(self):
        client = _client()
        case = client.post("/api/cases", json={"title": "사고일 수정", "accident_date": "2026-11-17"}).json()
        endpoint = f"/api/cases/{case['id']}"
        token = client.post(f"{endpoint}/share-links").json()["token"]
        statement = "앞차와 접촉했습니다."
        for invalid_date in ("", "2026-02-30", "2026-11-7", "9999-12-31", None):
            self.assertEqual(client.put(f"{endpoint}/input", json={
                "accident_date": invalid_date, "title": "저장되지 않을 이름", "statement": statement,
            }).status_code, 400)
        self.assertEqual(client.get(endpoint).json(), case)
        self.assertFalse(store.get_case_input(case["id"]))

        corrected = "2026-11-18"
        self.assertEqual(client.put(f"{endpoint}/input", json={
            "accident_date": corrected, "statement": statement,
        }).status_code, 200)
        updated = client.get(f"{endpoint}/workspace").json()
        number = updated["case"]["case_number"]
        self.assertEqual(number, case["case_number"])  # 사건번호는 만든 날 기준이라 사고일을 고쳐도 그대로
        self.assertEqual(updated["case"]["accident_date"], corrected)
        self.assertEqual(updated["case"]["case_number"], number)
        self.assertEqual(updated["input"]["statement"], statement)
        self.assertEqual(TestClient(app).get(f"/api/shared/{token}").json()["case"], updated["case"])
        listed = next(row for row in client.get("/api/cases").json()["cases"] if row["id"] == case["id"])
        self.assertEqual(listed["case_number"], number)

    def test_statement_draft_filters_unconfirmed_fields_and_does_not_save(self):
        client = _client()
        case = client.post("/api/cases", json={"title": "경위서 초안", "accident_date": "2026-11-17"})
        endpoint = f"/api/cases/{case.json()['id']}"
        statement = "08:20에 새솔동 교차로에서 충돌했습니다. 사진은 2026-11-17 촬영했습니다."
        extracted = {
            "place": {"value": "새솔동 교차로", "quote": "새솔동 교차로에서"},
            "accident_time": {"value": "8:20", "quote": "08:20에"},
            "video_time": {"value": "99:99", "quote": "08:20에"},
            "photo_date": {"value": "2026-11-17", "quote": "사진은 2026-11-17 촬영했습니다"},
        }
        with patch.object(llm, "extract_case_fields", return_value=extracted) as extract:
            response = client.post(f"{endpoint}/ai/statement-draft", content=statement.encode(),
                                   headers={"X-File-Name": "statement.txt"})
        extract.assert_called_once_with(statement)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["input"], {
            "statement": statement, "place": "새솔동 교차로", "accident_time": "08:20",
        })
        self.assertNotIn("photo_date", response.json()["input"])
        self.assertEqual(client.get(f"{endpoint}/workspace").json()["input"].get("statement", ""), "")

        with patch.object(llm, "extract_case_fields", side_effect=llm.LlmNotConfigured):
            response = client.post(f"{endpoint}/ai/statement-draft", content=statement.encode())
        self.assertEqual(response.json()["input"], {"statement": statement})
        self.assertTrue(response.json()["note"])

    def test_text_pdf_estimate_draft(self):
        writer = PdfWriter()
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"):
            DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 20 250 Td (Bumper 320000) Tj 0 -16 Td (Total 320000) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        output = BytesIO()
        writer.write(output)
        draft = extract_draft("estimate.pdf", output.getvalue())
        self.assertEqual(draft["document_total"], 320000)
        self.assertEqual(draft["items"], [{"name": "Bumper", "amount": 320000}])

    def test_statement_draft_reads_accident_time_without_video_clock(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "서류 날짜", "accident_date": "2026-12-05"}).json()["id"]
        statement = "진술: 2026년 12월 5일 23:55 사고. 영상: 2026년 12월 6일 00:05."
        fields = {
            "accident_time": {"value": "23:55", "quote": "23:55"},
            "video_date": {"value": "2026-12-06", "quote": "2026년 12월 6일 00:05"},
            "video_time": {"value": "00:05", "quote": "00:05"},
        }
        with patch.object(llm, "extract_case_fields", return_value=fields):
            response = client.post(f"/api/cases/{case_id}/ai/statement-draft", content=statement.encode())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["input"]["accident_time"], "23:55")
        self.assertNotIn("video_time", response.json()["input"])
        self.assertEqual(response.json()["quotes"]["accident_time"], "23:55")

    def test_input_upload_and_derived_tabs(self):
        client = _client()
        created = client.post("/api/cases", json={"title": "교차로 접촉 샘플", "accident_date": "2026-11-17"})
        self.assertEqual(created.status_code, 201)
        case_id = created.json()["id"]
        empty = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertEqual(empty["files"], [])
        self.assertEqual(empty["checks"], [])
        self.assertIsNone(empty["calc"])

        data = {
            "place": "가상시 새솔동 교차로", "accident_time": "08:20",
            "estimate_date": "2026-11-19",
            "statement": "직진 중 좌회전 차량과 접촉했습니다.", "doc_total": 790000,
            "items": [{"name": "범퍼", "amount": 320000}, {"name": "도장", "amount": 280000}, {"name": "공임", "amount": 140000}],
            "type_id": "교통-01",
        }
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json=data).status_code, 200)
        self.assertEqual(client.post(f"/api/cases/{case_id}/files", content=b"x",
                                     headers={"X-File-Name": "early.txt", "X-Evidence-Code": "E24"}).status_code, 409)
        self.assertEqual(client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "other"}).status_code, 200)
        body = "가상 사고경위 문서".encode("utf-8")
        uploaded = client.post(f"/api/cases/{case_id}/files", content=body,
                               headers={"X-File-Name": "sample.txt", "X-Evidence-Code": "E24"})
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        file_id = uploaded.json()["id"]
        self.assertEqual(client.get(f"/api/cases/{case_id}/files/{file_id}").content, body)

        view = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertEqual(view["input"]["statement"], data["statement"])
        self.assertEqual(view["calc"]["recount"], 740000)
        self.assertEqual(view["calc"]["diff"], 50000)
        self.assertEqual(len(view["timeline"]), 2)
        self.assertNotIn("timeline_gaps", view)
        self.assertTrue(view["causemap"]["nodes"])
        self.assertEqual(view["type_check"]["type"]["id"], "교통-01")
        self.assertEqual(next(row["status"] for row in view["type_check"]["rows"] if row["no"] == "E24"), "있음")
        self.assertEqual([row["sha256"] for row in view["files"]], [uploaded.json()["sha256"]])

    def test_reject_invalid_file_and_input(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "검증", "accident_date": "2026-11-17"}).json()["id"]
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json={"accident_time": "99:99"}).status_code, 400)
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json={"photo_date": "2026-11-17"}).status_code, 400)
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json={"statement_date": "2026-02-30"}).status_code, 400)
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json={"video_date": "2026/11/17"}).status_code, 400)
        self.assertEqual(client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "other"}).status_code, 409)
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json={"statement": "사고 경위 미상"}).status_code, 200)
        with patch.object(llm, "propose_charts", side_effect=llm.LlmNotConfigured("시험")):
            no_match = client.post(f"/api/cases/{case_id}/ai/chart-type").json()
        self.assertEqual(no_match["suggestions"], [])
        self.assertIn("pattern", [row["fact"] for row in no_match["questions"]])
        self.assertIn("other", [row["chart_no"] for row in no_match["selection_options"]])
        self.assertEqual(client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "other"}).status_code, 200)
        self.assertEqual(client.post(f"/api/cases/{case_id}/files", content=b"not a pdf",
                                     headers={"X-File-Name": "bad.pdf", "X-Evidence-Code": "E24"}).status_code, 400)
        self.assertEqual(client.post(f"/api/cases/{case_id}/files", content=b"not a video",
                                     headers={"X-File-Name": "bad.mp4", "X-Evidence-Code": "E01"}).status_code, 400)

    def test_optional_accident_time_near_midnight(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "자정 전후", "accident_date": "2026-12-05"}).json()["id"]
        data = {"accident_time": "23:55", "statement": "앞차와 접촉했습니다."}
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json=data).status_code, 200)
        view = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertEqual({key: view["input"][key] for key in data}, data)
        self.assertEqual([(row["when"], row["clock"]) for row in view["timeline"]],
                         [("2026-12-05", "23:55")])
        self.assertFalse(any(check["title"] == "사고 시각" for check in view["checks"]))

    def test_manual_statement_is_not_original_document(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "원본 미제출", "accident_date": "2026-11-17"}).json()["id"]
        client.put(f"/api/cases/{case_id}/input", json={"statement": "입력한 진술", "type_id": "교통-01"})
        view = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertEqual(next(row["status"] for row in view["type_check"]["rows"] if row["no"] == "E24"), "확인 필요")
        self.assertEqual(view["causemap"]["nodes"][0]["evidence"][0]["status"], "확인 필요")

    def test_chart_recommendation_uses_saved_text_when_no_collision_pattern_is_detected(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "경위로 추천", "accident_date": "2026-11-17"}).json()["id"]
        base = f"/api/cases/{case_id}"
        statement = "직진하던 제 차의 앞부분이 같은 방향으로 가던 앞 차의 뒷부분과 닿았습니다."
        self.assertEqual(client.put(f"{base}/input", json={"place": "일반 도로", "statement": statement}).status_code, 200)
        before = client.get(f"{base}/workspace").json()
        self.assertEqual(before["chart_analysis"]["candidates"], [])
        reply = {"suggestions": [
            {"chart_no": "차51-1", "reason": "장소가 일치하지 않는 후보", "quote": statement},
            {"chart_no": "245", "reason": "원문에 없는 근거", "quote": "앞선 사고 후 정차했습니다."},
            {"chart_no": "253", "reason": "앞차 뒷부분과 접촉했습니다. 앞차의 주행 상태를 확인해야 합니다.", "quote": statement},
        ]}
        with patch.dict(os.environ, {"LLM_API_KEY": "test"}), patch.object(llm, "_request_json", return_value=reply) as pick:
            response = client.post(f"{base}/ai/chart-type")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(statement, pick.call_args.args[1])
        result = response.json()
        self.assertEqual(result["method"], "AI")
        self.assertEqual([(row["chart_no"], row["status"]) for row in result["suggestions"]], [("253", "추가 확인 필요")])
        self.assertEqual(client.get(f"{base}/workspace").json()["input"], before["input"])

        with patch.dict(os.environ, {"LLM_API_KEY": "test"}), patch.object(llm, "_request_json", return_value={"suggestions": []}):
            self.assertEqual(client.post(f"{base}/ai/chart-type").json()["suggestions"], [])

    def test_chart_recommendation_does_not_override_conflicting_confirmed_facts(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "조건 불일치", "accident_date": "2026-11-17"}).json()["id"]
        base = f"/api/cases/{case_id}"
        self.assertEqual(client.put(f"{base}/input", json={"statement": "차로 변경 중 접촉했습니다."}).status_code, 200)
        self.assertEqual(client.put(f"{base}/chart-facts", json={"lane_timing": "completed"}).status_code, 200)
        with patch.object(llm, "propose_charts") as pick:
            result = client.post(f"{base}/ai/chart-type").json()
        pick.assert_not_called()
        self.assertEqual((result["method"], result["suggestions"]), ("조건 대조", []))

    def test_chart_recommendation_file_lifecycle_and_shared_read(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "신호 교차로", "accident_date": "2026-11-17"}).json()["id"]
        client.put(f"/api/cases/{case_id}/input", json={
            "place": "신호등 있는 교차로", "statement": "직진 중 좌회전 차량과 충돌했습니다."})
        view = client.get(f"/api/cases/{case_id}/workspace").json()
        charts = view["chart_analysis"]
        self.assertIn("차3-6", [row["chart_no"] for row in charts["candidates"]])
        self.assertEqual(next(f["value"] for f in charts["facts"] if f["key"] == "straight_signal"), "unknown")
        self.assertEqual(charts["recommendations"], [])
        with patch.object(llm, "propose_charts", side_effect=llm.LlmNotConfigured("시험")):
            suggestion = client.post(f"/api/cases/{case_id}/ai/chart-type").json()
        self.assertEqual(suggestion["method"], "규칙 기반")
        self.assertIn("차3-6", [row["chart_no"] for row in suggestion["suggestions"]])
        self.assertIn("straight_signal", [row["fact"] for row in suggestion["questions"]])
        self.assertEqual(client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "차3-6"}).status_code, 200)
        charts = client.get(f"/api/cases/{case_id}/workspace").json()["chart_analysis"]
        self.assertTrue(any(row["evidence_code"] == "E01" for row in charts["recommendations"]))
        self.assertEqual(len({row["evidence_code"] for row in charts["recommendations"]}), len(charts["recommendations"]))
        self.assertFalse(next(f["relevant"] for f in charts["facts"] if f["key"] == "lead_state"))

        facts = client.put(f"/api/cases/{case_id}/chart-facts", json={"straight_signal": "green", "left_signal": "red"})
        self.assertEqual(facts.status_code, 200, facts.text)
        self.assertEqual(next(row["status"] for row in facts.json()["candidates"] if row["chart_no"] == "차3-6"), "조건상 후보")
        self.assertEqual(client.put(f"/api/cases/{case_id}/chart-facts", json={"straight_signal": "invented"}).status_code, 400)

        original = client.post(f"/api/cases/{case_id}/files", content=b"first", headers={
            "X-File-Name": "first.txt", "X-Evidence-Code": "E01"})
        self.assertEqual(original.status_code, 201, original.text)
        file_id = original.json()["id"]
        replaced = client.put(f"/api/cases/{case_id}/files/{file_id}", content=b"second", headers={"X-File-Name": "second.txt"})
        self.assertEqual(replaced.status_code, 200, replaced.text)
        self.assertEqual(replaced.json()["id"], file_id)
        self.assertNotEqual(replaced.json()["sha256"], original.json()["sha256"])
        self.assertEqual(client.get(f"/api/cases/{case_id}/files/{file_id}").content, b"second")
        video_body = b"\x00\x00\x00\x18ftypisom" + b"video sample"
        video = client.post(f"/api/cases/{case_id}/files", content=video_body, headers={
            "X-File-Name": "front.mp4", "X-Evidence-Code": "E01"})
        self.assertEqual(video.status_code, 201, video.text)
        self.assertEqual(video.json()["mime"], "video/mp4")
        self.assertEqual(client.get(f"/api/cases/{case_id}/files/{video.json()['id']}").content, video_body)

        signal_file = client.post(f"/api/cases/{case_id}/files", content=b"signal", headers={
            "X-File-Name": "signal.txt", "X-Evidence-Code": "E22"}).json()
        preview = client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "other"})
        self.assertEqual(preview.status_code, 409)
        self.assertEqual(preview.json()["detail"]["excluded_files"][0]["id"], signal_file["id"])
        self.assertEqual(client.get(f"/api/cases/{case_id}/workspace").json()["chart_analysis"]["selected_chart_no"], "차3-6")
        self.assertEqual(client.put(f"/api/cases/{case_id}/selected-chart", json={
            "chart_no": "other", "confirm_excluded": True}).status_code, 200)
        self.assertIn(signal_file["id"], [row["id"] for row in client.get(f"/api/cases/{case_id}/workspace").json()["chart_analysis"]["unrecommended_files"]])
        extra = client.post(f"/api/cases/{case_id}/files", content=b"map", headers={
            "X-File-Name": "map.txt", "X-Evidence-Code": "E99", "X-Document-Title": quote("현장 약도")})
        self.assertEqual(extra.status_code, 201, extra.text)
        self.assertEqual(extra.json()["title"], "현장 약도")
        renamed = client.patch(f"/api/cases/{case_id}/files/{extra.json()['id']}", json={"title": "확인한 현장 약도"})
        self.assertEqual(renamed.json()["title"], "확인한 현장 약도")

        token = client.post(f"/api/cases/{case_id}/share-links").json()["token"]
        shared = client.get(f"/api/shared/{token}")
        self.assertEqual(shared.status_code, 200, shared.text)
        self.assertEqual(shared.json()["case"]["id"], case_id)
        self.assertEqual(client.get(f"/api/shared/{token}/files/{file_id}").content, b"second")
        self.assertEqual(next(row["title"] for row in shared.json()["files"] if row["id"] == extra.json()["id"]), "확인한 현장 약도")
        # No write route on shared links: 405 when the built SPA's catch-all GET exists, 404 without frontend/dist (CI).
        self.assertIn(client.post(f"/api/shared/{token}/files", content=b"x").status_code, (404, 405))
        self.assertEqual(client.delete(f"/api/cases/{case_id}/files/{file_id}").status_code, 204)
        self.assertEqual(client.get(f"/api/cases/{case_id}/files/{file_id}").status_code, 404)
        self.assertEqual(client.delete(f"/api/cases/{case_id}/share-links/{token}").status_code, 204)
        self.assertEqual(client.get(f"/api/shared/{token}").status_code, 404)

        client.put(f"/api/cases/{case_id}/input", json={"statement": "앞차를 추돌했습니다.", "place": "일반도로"})
        changed = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertEqual(changed["input"]["fact_overrides"], {})
        self.assertEqual(changed["chart_analysis"]["status"], "담당자 검토 필요")

    def test_estimate_review_and_causemap_confirmation_follow_sources(self):
        client = _client()
        case_id = client.post("/api/cases", json={"title": "견적 검증", "accident_date": "2026-11-17"}).json()["id"]
        statement = "교차로에서 직진했습니다. 상대 차량과 충돌했습니다. 앞 범퍼가 파손됐습니다."
        self.assertEqual(client.put(f"/api/cases/{case_id}/input", json={"statement": statement}).status_code, 200)
        self.assertEqual(client.put(f"/api/cases/{case_id}/selected-chart", json={"chart_no": "other"}).status_code, 200)
        initial = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertIsNone(initial["calc"])
        self.assertGreaterEqual(len(initial["causemap"]["nodes"]), 3)
        self.assertIn("E16", [row["evidence_code"] for row in initial["chart_analysis"]["recommendations"]])

        body = "견적일 2026-11-19\n앞 범퍼 교체 320,000원\n도장 280,000원\n합계 600,000원".encode()
        uploaded = client.post(f"/api/cases/{case_id}/files", content=body,
                               headers={"X-File-Name": "estimate.txt", "X-Evidence-Code": "E16"})
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        file_id = uploaded.json()["id"]
        draft = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertIsNone(draft["calc"])
        self.assertEqual(draft["estimate_reviews"][0]["document_total"], 600000)
        self.assertEqual(len(draft["estimate_reviews"][0]["items"]), 2)
        self.assertIsNone(draft["estimate_reviews"][0]["confirmed_at"])
        self.assertEqual(client.put(f"/api/cases/{case_id}/estimates/{file_id}", json={
            "estimate_date": "2026-11-19", "document_total": 600000,
            "items": [{"name": "앞 범퍼 교체", "amount": 320000}, {"name": "도장", "amount": 280000}]}).status_code, 200)
        reviewed = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertEqual(reviewed["calc"]["recount"], 600000)
        self.assertEqual(reviewed["calc"]["source_file_id"], file_id)
        self.assertTrue(any(node["branch"] == "사고 후" and node["evidence"] for node in reviewed["causemap"]["nodes"]))
        node_id = reviewed["causemap"]["nodes"][0]["id"]
        self.assertEqual(client.put(f"/api/cases/{case_id}/causemap/nodes/{node_id}/confirm").status_code, 200)
        persisted = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertEqual(next(node["state"] for node in persisted["causemap"]["nodes"] if node["id"] == node_id), "사용자 확인")

        client.put(f"/api/cases/{case_id}/input", json={"statement": "정차한 차량을 추돌했습니다."})
        changed = client.get(f"/api/cases/{case_id}/workspace").json()
        self.assertTrue(all(node["state"] == "미확정" for node in changed["causemap"]["nodes"]))
        self.assertEqual(client.put(f"/api/cases/{case_id}/files/{file_id}", content="새 견적 100원".encode(),
                                    headers={"X-File-Name": "revised.txt"}).status_code, 200)
        self.assertIsNone(client.get(f"/api/cases/{case_id}/workspace").json()["calc"])
        self.assertEqual(client.delete(f"/api/cases/{case_id}/files/{file_id}").status_code, 204)
        self.assertEqual(client.get(f"/api/cases/{case_id}/workspace").json()["estimate_reviews"], [])


class SupabaseAuthFlowTest(unittest.TestCase):
    def test_email_request_cooldown_applies_across_addresses(self):
        with patch("app.services.supabase_auth.configured", return_value=True), \
             patch("app.services.supabase_auth.send_otp") as send_otp:
            client = TestClient(app)
            first = client.post("/api/auth/email/start", json={"email": "first@example.com"})
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json()["retry_after"], 30)
            second = client.post("/api/auth/email/start", json={"email": "second@example.com"})
            self.assertEqual(second.status_code, 429)
            self.assertGreaterEqual(int(second.headers["Retry-After"]), 1)
            send_otp.assert_called_once_with("first@example.com", create_user=True)

    def test_social_only_identity_cannot_become_email_account(self):
        from app.db import auth_store

        identity = {"id": "22222222-2222-4222-8222-222222222222",
                    "email": "social@example.com", "email_confirmed_at": "2026-12-10T00:00:00Z",
                    "identities": [{"id": "google-only", "provider": "google"}]}
        credentials = {"access_token": "social-access", "refresh_token": "social-refresh"}
        with patch("app.services.supabase_auth.verify_link", return_value=credentials), \
             patch("app.services.supabase_auth.user", return_value=identity):
            client = TestClient(app)
            result = client.post("/api/auth/email/confirm", json={"token_hash": "a" * 64})
            self.assertEqual(result.status_code, 400)
            self.assertIn("대표 이메일", result.json()["detail"])
            self.assertFalse(auth_store.has_supabase_user(identity["id"]))
            self.assertIsNone(client.get("/api/session").json()["user"])

    def test_email_login_nickname_google_link_and_social_login(self):
        from app.db import auth_store

        identity = {"id": "11111111-1111-4111-8111-111111111111", "email": "main@example.com",
                    "email_confirmed_at": "2026-12-10T00:00:00Z",
                    "identities": [{"id": "email-1", "provider": "email"}]}
        credentials = {"access_token": "access-test", "refresh_token": "refresh-test", "expires_in": 3600}
        with patch.dict(os.environ, {"SUPABASE_AUTH_PROVIDERS": "google,kakao,naver"}), \
             patch("app.services.supabase_auth.configured", return_value=True), \
             patch("app.services.supabase_auth.enabled_providers", return_value={"google": True, "kakao": True, "custom:naver": True}), \
             patch("app.services.supabase_auth.send_otp"), \
             patch("app.services.supabase_auth.verify_link", return_value=credentials) as verify_link, \
             patch("app.services.supabase_auth.user", side_effect=lambda _: identity), \
             patch("app.services.supabase_auth.link_url", return_value="https://accounts.example.com/link"), \
             patch("app.services.supabase_auth.login_url", return_value="https://accounts.example.com/login"), \
             patch("app.services.supabase_auth.sign_out"):
            client = TestClient(app)
            self.assertNotIn("kakao", client.get("/api/auth/providers").json()["providers"])
            self.assertNotIn("naver", client.get("/api/auth/providers").json()["providers"])
            blocked_kakao = client.get("/api/auth/social/kakao/start", follow_redirects=False)
            self.assertIn("auth_error=social_start", blocked_kakao.headers["location"])
            blocked_naver = client.get("/api/auth/social/naver/start", follow_redirects=False)
            self.assertIn("auth_error=social_start", blocked_naver.headers["location"])
            self.assertEqual(client.post("/api/auth/email/start", json={"email": identity["email"]}).status_code, 200)
            page = client.get("/api/auth/email/confirm?token_hash=" + "a" * 64)
            self.assertEqual(page.status_code, 200)
            # The page only hands the token to the app (URL fragment); the app makes the POST below.
            self.assertIn("'/#email_confirm=' + encodeURIComponent(token_hash)", page.text)
            self.assertNotIn("fetch(", page.text)
            self.assertEqual(verify_link.call_count, 0)
            self.assertIsNone(client.get("/api/session").json()["user"])
            verified = client.post("/api/auth/email/confirm", json={"token_hash": "a" * 64})
            self.assertEqual(verified.status_code, 200, verified.text)
            self.assertEqual(verified.json()["action"], "email_verified")
            self.assertEqual(client.get("/api/session").json()["user"]["email"], identity["email"])
            self.assertTrue(client.get("/api/auth/nickname/check?nickname=사고%20도우미").json()["available"])
            self.assertEqual(client.post("/api/auth/nickname", json={"nickname": "사고 도우미"}).status_code, 200)
            self.assertEqual(client.post("/api/auth/nickname", json={"nickname": "다른이름"}).status_code, 409)
            from app.services.supabase_auth import AuthError
            with patch("app.services.supabase_auth.link_url", side_effect=AuthError("manual linking", 404)):
                failed = client.get("/api/auth/link/google/start", follow_redirects=False)
            self.assertEqual(failed.status_code, 303)
            self.assertIn("reason=manual_linking", failed.headers["location"])
            client.get("/api/auth/link/google/start", follow_redirects=False)
            state = client.cookies.get("dma_link_state")
            conflict = client.get(f"/api/auth/link/callback?state={state}&provider=google&error=server_error&error_code=identity_already_exists", follow_redirects=False)
            self.assertIn("reason=identity_in_use", conflict.headers["location"])
            for provider in ("google",):
                started = client.get(f"/api/auth/link/{provider}/start", follow_redirects=False)
                self.assertEqual(started.status_code, 303, started.text)
                self.assertEqual(started.headers["location"], "https://accounts.example.com/link")
                identity["identities"].append({"id": f"{provider}-provider-id", "identity_id": f"{provider}-identity-id", "provider": "custom:naver" if provider == "naver" else provider})
                state = client.cookies.get("dma_link_state")
                callback = client.get(f"/api/auth/link/callback?state={state}&provider={provider}", follow_redirects=False)
                self.assertEqual(callback.status_code, 303)
            self.assertEqual(client.get("/api/auth/identity").json()["linked"], ["google"])
            with auth_store._connection() as connection:
                stored = connection.execute("select identity_id from auth_social_links where user_id = ? and provider = ?",
                                            (identity["id"], "google")).fetchone()
            self.assertEqual(stored["identity_id"], "google-identity-id")
            owner = client.post("/api/cases", json={"title": "인증 사건", "accident_date": "2026-11-17"}).json()
            self.assertEqual(owner["owner_id"], identity["id"])
            self.assertEqual(client.delete("/api/session").status_code, 204)
            expired = client.get("/api/auth/link/google/start", follow_redirects=False)
            self.assertIn("reason=login_required", expired.headers["location"])
            login = client.get("/api/auth/social/google/start", follow_redirects=False)
            self.assertEqual(login.status_code, 302)
            self.assertEqual(login.headers["location"], "https://accounts.example.com/login")
            state = client.cookies.get("dma_social_state")
            social = client.post("/api/auth/social/session", json={"provider": "google", "state": state,
                **credentials})
            self.assertEqual(social.status_code, 200, social.text)
            self.assertEqual(social.json()["user"]["id"], identity["id"])
            self.assertEqual(auth_store.linked_providers(identity["id"]), {"google"})
            self.assertEqual(client.post("/api/auth/unlink/start", json={"provider": "google"}).status_code, 200)
            def remove_google(_access, _identity_id):
                identity["identities"] = [item for item in identity["identities"] if item["provider"] != "google"]
            with patch("app.services.supabase_auth.unlink", side_effect=remove_google) as unlink_identity:
                self.assertEqual(client.get("/api/auth/email/confirm?token_hash=" + "b" * 64).status_code, 200)
                self.assertIn("google", client.get("/api/auth/identity").json()["linked"])
                # The email link must still finish unlinking when the old DMA session has expired.
                client.cookies.delete("dma_session")
                removed = client.post("/api/auth/email/confirm", json={"token_hash": "b" * 64})
            unlink_identity.assert_called_once_with("access-test", "google-identity-id")
            self.assertEqual(removed.status_code, 200, removed.text)
            self.assertEqual(removed.json()["action"], "unlinked")
            self.assertEqual(client.get("/api/auth/identity").json()["linked"], [])
            client.delete("/api/session")
            client.get("/api/auth/social/google/start", follow_redirects=False)
            state = client.cookies.get("dma_social_state")
            denied = client.post("/api/auth/social/session", json={"provider": "google", "state": state,
                **credentials})
            self.assertEqual(denied.status_code, 403)


class SessionPolicyTest(unittest.TestCase):
    """30-day login, 7-day idle expiry, Supabase asked only near access-token expiry, outages keep the session."""

    def setUp(self):
        from app.db import auth_store
        self.auth_store = auth_store
        self.client = TestClient(app)
        self.user = login(self.client, "policy")
        self.token = self.client.cookies.get("dma_session")
        self.digest = hashlib.sha256(self.token.encode()).hexdigest()
        self.renewed = {"access_token": "renewed", "refresh_token": "renewed-refresh", "expires_in": 3600,
                        "user": {"id": self.user["id"], "email_confirmed_at": "2026-12-10T00:00:00Z"}}

    def _set(self, **values):
        with self.auth_store._connection() as connection:
            for column, value in values.items():
                connection.execute(f"update auth_sessions set {column} = ? where token_hash = ?", (value, self.digest))
        self.auth_store._forget(self.digest)

    def _row(self):
        with self.auth_store._connection() as connection:
            row = connection.execute("select * from auth_sessions where token_hash = ?", (self.digest,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def _ago(**delta):
        return (datetime.now(timezone.utc) - timedelta(**delta)).isoformat()

    def test_valid_access_token_skips_supabase(self):
        with patch("app.services.supabase_auth.user", side_effect=AssertionError("Supabase was called")),              patch("app.services.supabase_auth.refresh", side_effect=AssertionError("Supabase was called")):
            self.assertEqual(self.client.get("/api/cases").status_code, 200)
            self.assertEqual(self.client.get("/api/session").json()["user"]["id"], self.user["id"])

    def test_expiring_access_token_is_refreshed_once_for_concurrent_requests(self):
        self._set(access_expires_at=self._ago(seconds=1))

        def slow_refresh(_refresh_token):
            time.sleep(0.2)
            return self.renewed

        with patch("app.services.supabase_auth.refresh", side_effect=slow_refresh) as refresh,              ThreadPoolExecutor(4) as pool:
            users = list(pool.map(lambda _: self.auth_store.get_session_user(self.token), range(4)))
        self.assertEqual(refresh.call_count, 1)
        self.assertTrue(all(user and user["id"] == self.user["id"] for user in users))
        self.assertEqual(self.auth_store.stored_access(self.token), "renewed")

    def test_supabase_outage_keeps_the_session(self):
        from app.services.supabase_auth import AuthError

        self._set(access_expires_at=self._ago(seconds=1))
        with patch("app.services.supabase_auth.refresh", side_effect=AuthError("down", 503)):
            response = self.client.get("/api/cases")
            self.assertEqual(response.status_code, 503)
            self.assertIn("잠시 후", response.json()["detail"])
            self.assertEqual(self.client.get("/api/session").status_code, 503)
        with patch("app.services.supabase_auth.refresh", side_effect=AuthError("slow down", 429)):
            self.assertEqual(self.client.get("/api/cases").status_code, 503)
        self.assertIsNotNone(self._row())
        with patch("app.services.supabase_auth.refresh", return_value=self.renewed):
            self.assertEqual(self.client.get("/api/cases").status_code, 200)

    def test_rejected_refresh_token_logs_out(self):
        from app.services.supabase_auth import AuthError

        self._set(access_expires_at=self._ago(seconds=1))
        with patch("app.services.supabase_auth.refresh", side_effect=AuthError("invalid", 400)):
            self.assertEqual(self.client.get("/api/cases").status_code, 401)
        self.assertIsNone(self._row())

    def test_unused_for_seven_days_ends_and_is_cleaned_up(self):
        self._set(last_seen_at=self._ago(days=7, minutes=1))
        self.assertEqual(self.client.get("/api/cases").status_code, 401)
        self.assertIsNotNone(self._row())
        self.auth_store.purge_expired_sessions()
        self.assertIsNone(self._row())

    def test_thirty_days_after_login_ends_even_when_used(self):
        self._set(expires_at=self._ago(seconds=1), last_seen_at=self._ago(minutes=1))
        self.assertEqual(self.client.get("/api/cases").status_code, 401)

    def test_last_use_is_written_at_most_every_ten_minutes(self):
        self._set(last_seen_at=self._ago(minutes=11))
        self.client.get("/api/cases")
        first = self._row()["last_seen_at"]
        self.assertGreater(first, self._ago(minutes=1))
        self.client.get("/api/cases")
        self.assertEqual(self._row()["last_seen_at"], first)

    def test_account_requests_always_ask_supabase(self):
        from app.services.supabase_auth import AuthError

        with patch("app.services.supabase_auth.user", side_effect=AuthError("down", 503)):
            self.assertEqual(self.client.get("/api/auth/identity").status_code, 503)
        self.assertIsNotNone(self._row())
        # Signed out on Supabase: the access token and then the refresh token are rejected.
        with patch("app.services.supabase_auth.user", side_effect=AuthError("bad token", 401)),              patch("app.services.supabase_auth.refresh", side_effect=AuthError("revoked", 400)):
            self.assertEqual(self.client.get("/api/auth/identity").status_code, 401)
        self.assertIsNone(self._row())

    def test_logout_does_not_wait_for_supabase(self):
        with patch("app.services.supabase_auth.user", side_effect=AssertionError("Supabase was called")),              patch("app.services.supabase_auth.sign_out") as sign_out:
            self.assertEqual(self.client.delete("/api/session").status_code, 204)
        sign_out.assert_called_once()
        self.assertIsNone(self._row())
        self.assertEqual(self.client.get("/api/cases").status_code, 401)


if __name__ == "__main__":
    unittest.main()
