"""Проверки отзывов по HTTP и сохранности данных при обновлении базы."""

import json
import secrets
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from server import create_server
from store import (
    OrderError, _install_base, _upgrade_catalog, _upgrade_store, get_order, list_reviews, open_store,
    place_order, save_review, set_review_hidden,
)


class ReviewMigrationTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            _install_base(db)
            _upgrade_catalog(db)
            db.execute("PRAGMA user_version = 2")
            self.order = place_order(db, 1, {1: 2}, "prior-order")
            db.execute("UPDATE products SET price_kopecks = 7300, stock = 0 WHERE id = 1")
            self.products = db.execute(
                "SELECT *, 0 AS archived, 0 AS revision FROM products ORDER BY id"
            ).fetchall()

    def test_v2_upgrade_preserves_orders_catalog_and_reviews_on_restart(self):
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(list_reviews(db, 1, 1), [])
            review = save_review(db, 1, 1, 4, "Бумага плотная.")
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.total_changes, 0)
            self.assertEqual(list_reviews(db, 1, 1), review)
            self.assertEqual(get_order(db, 1, self.order.id), self.order)
            self.assertEqual(db.execute("SELECT * FROM products ORDER BY id").fetchall(),
                             self.products)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_failure_after_table_creation_rolls_back_the_whole_upgrade(self):
        def deny_version_change(action, name, value, database, source):
            if action == sqlite3.SQLITE_PRAGMA and name == "user_version" and value is not None:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.set_authorizer(deny_version_change)
            with self.assertRaises(sqlite3.DatabaseError):
                _upgrade_store(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(db.execute("PRAGMA table_info(reviews)").fetchall(), [])
        with closing(open_store(self.path)) as db:
            self.assertEqual(get_order(db, 1, self.order.id), self.order)
            self.assertEqual(list_reviews(db, 1, 1), [])


class ReviewApiTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"
        self.buyer, self.staff = secrets.token_urlsafe(), secrets.token_urlsafe()
        server = self.enterContext(create_server(self.path, self.buyer, self.staff))
        self.address = server.server_address
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.review = {"rating": 5, "text": "Ручка пишет тонко."}

    def request(self, token, body=None, status=200, *, product=2, path=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        method = "GET" if body is None else "POST"
        payload = None if body is None else json.dumps(body).encode()
        with closing(HTTPConnection(*self.address, timeout=5)) as client:
            client.request(method, path or f"/products/{product}/reviews", payload, headers)
            response = client.getresponse()
            result = json.loads(response.read())
            self.assertEqual(response.status, status)
            if status >= 400:
                self.assertEqual(set(result), {"error"})
            return result

    def test_hidden_review_stays_private_and_only_current_revision_can_be_moderated(self):
        self.request(self.buyer, self.review)
        updated = self.request(self.buyer, self.review | {"rating": 3})
        with closing(open_store(self.path)) as db:
            with self.assertRaises(OrderError):
                set_review_hidden(db, 2, 1, 0, True)
            with self.assertRaises(OrderError):
                set_review_hidden(db, 1, 1, 0, True)
            set_review_hidden(db, 2, 1, 1, True)
            self.assertEqual(self.request(self.buyer), [])
            self.assertEqual(self.request(self.buyer, path="/me/reviews"), [])
            self.assertIn("скрыл", self.request(self.buyer, self.review, 400)["error"])
            with self.assertRaises(OrderError):
                set_review_hidden(db, 2, 1, 1, False)
            set_review_hidden(db, 2, 1, 2, False)
            self.assertEqual(self.request(self.buyer), updated)
            self.assertEqual(db.execute("SELECT revision FROM reviews").fetchone()[0], 3)

    def test_create_normalize_edit_and_keep_products_separate(self):
        self.assertEqual(self.request(self.buyer), [])
        first = self.request(self.buyer, {"rating": 5, "text": " Ручка \nпишет   тонко. "})
        self.assertEqual(len(first), 1)
        created = first[0]["created_at"]
        datetime.strptime(created, "%Y-%m-%d %H:%M:%S")
        self.assertEqual(first[0], self.review | {"mine": True, "created_at": created})
        self.assertIs(first[0]["mine"], True)
        self.assertEqual(self.request(self.buyer), first)
        edited = self.request(self.buyer, {"rating": 1, "text": "Я" * 700})
        self.assertEqual(len(edited), 1)
        self.assertEqual((edited[0]["rating"], edited[0]["text"]), (1, "Я" * 700))
        self.assertEqual(self.request(self.buyer), edited)
        self.assertEqual(self.request(self.buyer, product=1), [])

    def test_only_authenticated_buyers_can_read_or_write_existing_products(self):
        for body in (None, self.review):
            self.request(None, body, 401)
            self.request(self.staff, body, 403)
            for product in (999, 0, 2**63):
                self.request(self.buyer, body, 404, product=product)
        self.assertEqual(self.request(self.buyer), [])

    def test_bad_input_never_replaces_a_saved_review(self):
        saved = self.request(self.buyer, self.review)
        for body in ([], {}, {"rating": 5}, {"text": "Супер"}, self.review | {"buyer_id": 3},
                     self.review | {"name": "Иван"}, self.review | {"mine": True}):
            self.request(self.buyer, body, 400)
        for rating in (None, True, 0, 6, 3.0, "4"):
            self.request(self.buyer, self.review | {"rating": rating}, 400)
        for text in (None, 42, False, "  \t\n ", "Я" * 701, "Текст\x00", "\ud800"):
            self.request(self.buyer, self.review | {"text": text}, 400)
        self.assertEqual(self.request(self.buyer), saved)

    def test_other_buyer_is_anonymous_and_reviews_are_not_logged(self):
        other_text = "Стержень тонкий и не царапает бумагу."
        with closing(open_store(self.path)) as db:
            db.execute("INSERT INTO users VALUES (3, 'Другой покупатель', 'buyer')")
            save_review(db, 3, 2, 4, other_text)
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            rows = self.request(self.buyer, self.review)
            self.assertEqual(self.request(self.buyer), rows)
            self.request(self.staff, status=403)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(set(row), {"text", "rating", "mine", "created_at"})
            self.assertIs(row["mine"], row["text"] == self.review["text"])
        self.assertEqual({row["text"] for row in rows}, {other_text, self.review["text"]})
        self.assertEqual(output.getvalue(), "")

    def test_my_reviews_are_scoped_to_the_current_token(self):
        path = "/me/reviews"
        self.request(None, status=401, path=path)
        self.request(self.staff, status=403, path=path)
        self.request(self.buyer, {"buyer_id": 3}, 405, path=path)
        self.request(self.buyer, status=404, path=path + "?buyer_id=3")
        tokens = [self.buyer]
        for name in ("first", "second"):
            credentials = {"email": f"{name}@example.org", "password": secrets.token_urlsafe()}
            tokens.append(self.request(self.buyer, credentials, path="/register")["token"])
        for index, token in enumerate(tokens):
            self.assertEqual(self.request(token, path=path), [])
            self.request(token, {"rating": 5, "text": f"Отзыв {index}"})
        for index, token in enumerate(tokens):
            rows = self.request(token, path=path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(set(rows[0]), {"product_id", "rating", "text", "created_at"})
            self.assertEqual(rows[0]["text"], f"Отзыв {index}")
            self.assertEqual(rows[0]["product_id"], 2)
        self.request(tokens[1], {}, path="/logout")
        self.request(tokens[1], status=401, path=path)

    def test_my_reviews_show_the_latest_edit_once_and_first(self):
        path = "/me/reviews"
        self.request(self.buyer, self.review, product=2)
        self.request(self.buyer, {"rating": 5, "text": "Тонкие листы."}, product=1)
        self.assertEqual([r["product_id"] for r in self.request(self.buyer, path=path)], [1, 2])
        with closing(open_store(self.path)) as db:
            db.execute("UPDATE reviews SET created_at = '2020-04-03 15:10:00'")
        changed = self.request(self.buyer, {"rating": 4, "text": "Пишет мягко."}, product=2)
        rows = self.request(self.buyer, path=path)
        self.assertEqual([r["product_id"] for r in rows], [2, 1])
        self.assertEqual(rows[0], {"product_id": 2, "text": "Пишет мягко.", "rating": 4,
                                   "created_at": changed[0]["created_at"]})

    def test_concurrent_posts_leave_one_review(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.request, self.buyer, self.review) for _ in range(2)]
            for job in jobs:
                self.assertEqual(len(job.result()), 1)
        self.assertEqual(len(self.request(self.buyer)), 1)
