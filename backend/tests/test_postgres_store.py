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

    def test_case_flow_round_trip(self):
        store = self.store
        case = store.create_case("PG 저장소 확인", "2026-11-17", "user1")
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
