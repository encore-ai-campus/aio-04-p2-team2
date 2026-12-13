"""PostgreSQL store checks. Every statement runs inside one transaction that is always rolled back,
so nothing is left in the database. Skipped unless PG_TEST_URL is set, e.g.:

    PG_TEST_URL=<postgresql://...> ../.venv/Scripts/python.exe -m unittest tests.test_postgres_store
"""

import hashlib
import os
import unittest
from contextlib import contextmanager

URL = os.getenv("PG_TEST_URL")


@unittest.skipUnless(URL, "PG_TEST_URL is not set")
class PostgresStoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from psycopg.rows import dict_row

        os.environ.setdefault("SUPABASE_URL", URL)
        from app.db import postgres_store

        cls.store = postgres_store
        cls.connection = psycopg.connect(URL, prepare_threshold=None, row_factory=dict_row, connect_timeout=10)
        cls.outer = cls.connection.transaction(force_rollback=True)
        cls.outer.__enter__()
        cls.original_conn = postgres_store._conn

        @contextmanager
        def same_connection():
            yield cls.connection

        postgres_store._conn = same_connection

    @classmethod
    def tearDownClass(cls):
        cls.store._conn = cls.original_conn
        cls.outer.__exit__(None, None, None)
        cls.connection.close()

    def test_case_share_link_can_be_toggled(self):
        store = self.store
        case_id = store.create_case("사건 공유 확인", "2026-11-17", "user1")["id"]
        case_token = store.create_share_link(case_id)
        store.revoke_share_link(case_id, case_token)
        link_id = hashlib.sha256(case_token.encode()).hexdigest()
        self.assertTrue(store.set_share_link_enabled(case_id, link_id, True))
        self.assertEqual(store.shared_case(case_token)["id"], case_id)
        self.assertTrue(store.set_share_link_enabled(case_id, link_id, False))
        self.assertIsNone(store.shared_case(case_token))

    def test_initial_board_reads_scoped_posts_and_links(self):
        store = self.store
        case_id = store.create_case("board snapshot", "2026-11-17", "user1")["id"]
        store.save_case_input(case_id, {"selected_chart_no": "253"})
        store.add_bang_post(case_id, "type:253:Q&A", "current", "body", "user1", 10)
        store.add_bang_post(case_id, "type:999:Q&A", "other", "body", "user1", 10)
        token = store.create_share_link(case_id)

        board = store.initial_bang_board(case_id)

        self.assertEqual(board["owner_id"], "user1")
        self.assertEqual(board["chart_no"], "253")
        self.assertEqual([post["title"] for post in board["posts"]], ["current"])
        self.assertEqual(board["posts"][0]["comment_count"], 0)
        self.assertEqual(board["share_links"][0]["id"], hashlib.sha256(token.encode()).hexdigest())

    def test_community_attachments_are_stored_and_removed_with_the_post(self):
        store = self.store
        case_id = store.create_case("첨부 확인", "2026-11-17", "user1")["id"]
        self.assertTrue(store.add_bang_post(case_id, "자료공유", "제목", "본문", "user1", 10,
                                            attachments=[("메모.txt", "text/plain", b"sample")]))
        post = store.list_bang_posts(case_id, "자료공유")[0]
        file = store.list_bang_attachments(case_id, post["id"])[0]
        self.assertEqual(file["name"], "메모.txt")
        self.assertEqual(store.get_bang_attachment(case_id, post["id"], file["id"])["content"], b"sample")
        self.assertFalse(store.delete_bang_post(case_id, post["id"], "user2"))
        self.assertTrue(store.delete_bang_post(case_id, post["id"], "user1"))
        self.assertIsNone(store.get_bang_attachment(case_id, post["id"], file["id"]))
        self.assertIsNone(self.connection.execute("select id from accident.bang_attachments where id = %s", (file["id"],)).fetchone())

    def test_community_delete_keeps_other_peoples_comments(self):
        store = self.store
        case_id = store.create_case("삭제된 글 자리", "2026-11-17", "user1")["id"]
        self.assertTrue(store.add_bang_post(case_id, "Q&A", "제목", "본문", "user1", 10,
                                            attachments=[("메모.txt", "text/plain", b"sample")]))
        post = store.list_bang_posts(case_id, "Q&A")[0]
        file = store.list_bang_attachments(case_id, post["id"])[0]
        comment = store.add_bang_comment(case_id, post["id"], "다른 사람 댓글", "user2")
        self.assertTrue(store.delete_bang_post(case_id, post["id"], "user1"))
        kept = store.list_bang_posts(case_id, "Q&A")[0]
        self.assertEqual((kept["id"], kept["title"], kept["text"]), (post["id"], "", ""))
        self.assertIsNotNone(kept["removed_at"])
        self.assertIsNone(store.get_bang_attachment(case_id, post["id"], file["id"]))
        self.assertEqual([row["id"] for row in store.list_bang_comments(case_id, post["id"])], [comment["id"]])
        self.assertFalse(store.update_bang_post(case_id, post["id"], "user1", "다시", "다시"))
        self.assertFalse(store.delete_bang_post(case_id, post["id"], "user1"))

    def test_community_author_names_are_resolved_from_profiles(self):
        store = self.store
        case_id = store.create_case("작성자 이름 확인", "2026-11-17", "user1")["id"]
        author_id = f"board-test-{case_id}"
        nickname = f"테스트 {case_id}"
        self.connection.execute("""insert into accident.auth_users
            (id, provider, provider_user_id, email_ciphertext, nickname, nickname_key)
            values (%s, 'email', %s, %s, %s, %s)""", (author_id, author_id, b"test", nickname, nickname.casefold()))
        self.assertTrue(store.add_bang_post(case_id, "Q&A", "제목", "본문", author_id, 200))
        post = store.list_bang_posts(case_id, "Q&A")[0]
        self.assertEqual(post["author_name"], nickname)
        comment = store.add_bang_comment(case_id, post["id"], "댓글", author_id)
        self.assertEqual(comment["author_name"], nickname)
        self.assertEqual(store.list_bang_comments(case_id, post["id"]), [comment])
        reply = store.add_bang_comment(case_id, post["id"], "답글", author_id, parent_id=comment["id"])
        self.assertEqual(reply["parent_id"], comment["id"])
        nested = store.add_bang_comment(case_id, post["id"], "두 번째 단계", author_id, parent_id=reply["id"])
        self.assertEqual(nested["parent_id"], reply["id"])
        self.assertTrue(store.delete_bang_comment(case_id, post["id"], comment["id"], author_id))
        self.assertEqual(store.list_bang_comments(case_id, post["id"]), [{**reply, "parent_id": None}, nested])
        self.assertTrue(store.add_bang_post(case_id, "기타", "이전 글", "본문", author_id, 200))
        combined = store.list_bang_posts(case_id, "Q&A", include_section="기타")
        self.assertEqual([row["title"] for row in combined], ["이전 글", "제목"])

    def test_community_post_edit_and_delete_are_author_scoped(self):
        store = self.store
        case_id = store.create_case("게시판 삭제 확인", "2026-11-17", "user1")["id"]
        self.assertTrue(store.add_bang_post(case_id, "Q&A", "삭제할 글", "본문", "user1", 200))
        post = store.list_bang_posts(case_id, "Q&A")[0]
        comment = store.add_bang_comment(case_id, post["id"], "댓글", "user1")
        self.assertFalse(store.update_bang_comment(case_id, post["id"], comment["id"], "user2", "다른 댓글"))
        comment_edited_at = store.update_bang_comment(case_id, post["id"], comment["id"], "user1", "수정 댓글")
        self.assertTrue(comment_edited_at)
        self.assertFalse(store.update_bang_post(case_id, post["id"], "user2", "다른 제목", "다른 본문"))
        post_edited_at = store.update_bang_post(case_id, post["id"], "user1", "수정 제목", "수정 본문")
        self.assertTrue(post_edited_at)
        self.assertEqual(store.list_bang_posts(case_id, "Q&A"),
                         [{**post, "title": "수정 제목", "text": "수정 본문", "edited_at": post_edited_at,
                           "comment_count": 1}])
        self.assertFalse(store.delete_bang_post(case_id, post["id"], "user2"))
        edited_comment = {**comment, "text": "수정 댓글", "edited_at": comment_edited_at}
        self.assertEqual(store.list_bang_comments(case_id, post["id"]), [edited_comment])
        extra = store.add_bang_comment(case_id, post["id"], "삭제할 댓글", "user2")
        self.assertFalse(store.delete_bang_comment(case_id, post["id"], extra["id"], "user1"))
        self.assertTrue(store.delete_bang_comment(case_id, post["id"], extra["id"], "user2"))
        self.assertEqual(store.list_bang_comments(case_id, post["id"]), [edited_comment])
        self.assertTrue(store.delete_bang_post(case_id, post["id"], "user1"))
        self.assertEqual(store.list_bang_posts(case_id, "Q&A"), [])
        self.assertIsNone(self.connection.execute("select id from accident.bang_comments where id = %s",
                                                  (comment["id"],)).fetchone())

    def test_case_flow_round_trip(self):
        store = self.store
        case = store.create_case("PG 저장소 확인", "2026-11-17", "user1")
        from app.db.case_record import created_day
        self.assertRegex(case["case_number"], rf"^{created_day(case['created_at']).replace('-', '')}-\d{{5}}$")
        self.assertEqual(store.get_created_case(case["id"])["owner_id"], "user1")
        self.assertIn(case["id"], [row["id"] for row in store.list_created_cases("user1")])
        self.assertNotIn(case["id"], [row["id"] for row in store.list_created_cases("user2")])

        store.save_case_input(case["id"], {"statement": "직진 중 접촉"})
        updated = {"statement": "수정한 경위", "case_number": "교통-2026-001"}
        store.save_case_input(case["id"], updated, title="수정한 사건", accident_date="2026-11-18")
        self.assertEqual(store.get_case_input(case["id"]), updated)
        listed = next(row for row in store.list_created_cases("user1") if row["id"] == case["id"])
        self.assertEqual(listed["title"], "수정한 사건")
        self.assertEqual(listed["accident_date"], "2026-11-18")
        self.assertEqual(listed["case_number"], case["case_number"])  # 사고일을 고쳐도 번호는 그대로
        with self.assertRaises(ValueError):
            store.save_case_input("CASE-NOPE", {"statement": "x"})  # savepoint keeps the transaction usable

        body = "원본 내용".encode()
        file = store.add_case_file(case["id"], "a.txt", "E16", "text/plain", body, hashlib.sha256(body).hexdigest())
        self.assertEqual(store.read_case_file(case["id"], file["id"]), body)
        store.save_case_estimate(case["id"], file["id"], {"items": [{"name": "범퍼", "amount": 1000}]}, True)
        store.save_node_review(case["id"], "N-01", "fp1")

        snapshot = store.case_snapshot(case["id"])
        self.assertEqual(snapshot["input"], updated)
        self.assertEqual([row["id"] for row in snapshot["files"]], [file["id"]])
        self.assertEqual(snapshot["estimates"][0]["items"][0]["amount"], 1000)
        self.assertTrue(snapshot["estimates"][0]["confirmed_at"])
        self.assertEqual(snapshot["reviews"], {"N-01": "fp1"})
        self.assertEqual(store.list_case_estimates(case["id"])[0]["file_id"], file["id"])
        self.assertEqual(store.get_node_reviews(case["id"]), {"N-01": "fp1"})

        new_body = b"replaced"
        replaced = store.replace_case_file(case["id"], file["id"], "b.txt", "text/plain", new_body,
                                           hashlib.sha256(new_body).hexdigest())
        self.assertEqual((replaced["name"], replaced["size"]), ("b.txt", len(new_body)))
        self.assertEqual(store.update_case_file_title(case["id"], file["id"], "제목")["title"], "제목")

        token = store.create_share_link(case["id"])
        self.assertEqual(store.shared_case(token)["id"], case["id"])
        store.revoke_share_link(case["id"], token)
        self.assertIsNone(store.shared_case(token))

        store.delete_case_file(case["id"], file["id"])
        self.assertEqual(store.list_case_files(case["id"]), [])
        with self.assertRaises(ValueError):
            store.read_case_file(case["id"], file["id"])
        empty = store.case_snapshot("CASE-NOPE")
        self.assertEqual((empty["input"], empty["files"], empty["estimates"], empty["reviews"]), ({}, [], [], {}))


if __name__ == "__main__":
    unittest.main()
