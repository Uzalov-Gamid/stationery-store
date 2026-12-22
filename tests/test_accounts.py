"""Регистрация, вход, изоляция покупателей и переход с базы без учётных записей."""

import json
import secrets
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from accounts import login, register
from server import create_server
from store import (
    OrderError, _install_accounts, _install_base, _install_inventory, _install_reviews,
    _upgrade_catalog, get_order, list_reviews, open_store, place_order, set_customer_blocked,
)


@contextmanager
def running_server(path, guest, staff):
    with create_server(path, guest, staff) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield server.server_address
        finally:
            server.shutdown()
            thread.join()


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "store.db"
        self.guest, self.staff = secrets.token_urlsafe(), secrets.token_urlsafe()
        self.address = self.enterContext(running_server(self.path, self.guest, self.staff))
        self.details = {"email": "User+shop@Example.org", "password": secrets.token_urlsafe(16)}

    def request(self, token, route, body=None, status=200):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        method = "GET" if body is None else "POST"
        payload = None if body is None else json.dumps(body).encode()
        with closing(HTTPConnection(*self.address, timeout=5)) as client:
            client.request(method, route, payload, headers)
            response = client.getresponse()
            result = json.loads(response.read())
            self.assertIn(response.status, status if isinstance(status, tuple) else (status,))
            if response.status >= 400:
                self.assertEqual(set(result), {"error"})
                self.assertNotIn(self.details["password"], result["error"])
                self.assertNotIn(self.details["email"], result["error"])
            return result

    def test_only_guest_may_sign_in_and_only_current_session_may_log_out(self):
        account = self.request(self.guest, "/register", self.details)
        self.assertEqual(set(account), {"id", "email", "token"})
        self.assertGreater(account["id"], 2)
        self.assertEqual(account["email"], "user+shop@example.org")
        first = account["token"]
        for route in ("/register", "/login"):
            self.request(None, route, self.details, 401)
            self.request(first, route, self.details, 403)
            self.request(self.staff, route, self.details, 403)
            self.request(self.guest, route, status=405)
        self.request(self.guest, "/logout", {}, 403)
        self.request(self.staff, "/logout", {}, 403)
        self.request(first, "/logout", status=405)
        second = self.request(self.guest, "/login", self.details | {"email": " user+shop@example.org "})
        self.assertEqual(second["id"], account["id"])
        self.assertNotEqual(second["token"], first)
        self.request(first, "/logout", {"token": second["token"]}, 400)
        self.assertEqual(self.request(first, "/logout", {}), {})
        self.request(first, "/orders", status=401)
        self.assertEqual(self.request(second["token"], "/orders"), [])
        self.assertEqual(self.request(self.guest, "/orders"), [])

    def test_accounts_survive_server_restart_but_tokens_do_not_transfer(self):
        old = self.request(self.guest, "/register", self.details)
        guest = secrets.token_urlsafe()
        with running_server(self.path, guest, secrets.token_urlsafe()) as address:
            self.address = address
            self.request(old["token"], "/orders", status=401)
            account = self.request(guest, "/login", self.details)
            self.assertEqual(account["id"], old["id"])
            self.assertNotEqual(account["token"], old["token"])

    def test_two_customers_and_guest_keep_separate_orders_and_reviews(self):
        first = self.request(self.guest, "/register", self.details)
        second = self.request(self.guest, "/register", self.details | {"email": "b@example.org"})
        cart = {"request_id": "same", "items": [
            {"product_id": 1, "quantity": 1, "unit_price_kopecks": 6000},
        ]}
        path = "/products/1/reviews"
        buyers = [first, second, {"id": 1, "token": self.guest}]
        orders = []
        for buyer in buyers:
            token = buyer["token"]
            self.assertTrue(self.request(token, "/products"))
            self.assertEqual(self.request(token, "/orders"), [])
            order = self.request(token, "/orders", cart)
            self.assertEqual(order["buyer_id"], buyer["id"])
            orders.append(order)
            self.request(token, f"/orders/{order['id']}/pack", {}, 403)
            self.request(token, path, {"rating": 5, "text": f"Отзыв {buyer['id']}"})
        self.assertEqual(self.request(self.staff, "/orders"), orders[::-1])
        for buyer, own_order in zip(buyers, orders):
            token = buyer["token"]
            self.assertEqual(self.request(token, "/orders"), [own_order])
            reviews = self.request(token, path)
            self.assertEqual(len(reviews), 3)
            mine = [r["text"] for r in reviews if r["mine"]]
            self.assertEqual(mine, [f"Отзыв {buyer['id']}"])

    def test_block_revokes_all_sessions_even_after_unblock(self):
        one = self.request(self.guest, "/register", self.details)
        second = self.request(self.guest, "/login", self.details)
        cart = {"request_id": "original", "items": [
            {"product_id": 1, "quantity": 1, "unit_price_kopecks": 6000},
        ]}
        receipt = self.request(one["token"], "/orders", cart)
        with closing(open_store(self.path)) as db:
            for user_id in (1, 2, 999):
                with self.assertRaises(OrderError):
                    set_customer_blocked(db, user_id, True)
            set_customer_blocked(db, one["id"], True)
            set_customer_blocked(db, one["id"], True)
            self.assertEqual(db.execute("SELECT session_version FROM accounts").fetchone()[0], 1)
            blocked = self.request(self.guest, "/login", self.details, 401)
            self.assertIn("заблокировал", blocked["error"])
            wrong = self.details | {"password": secrets.token_urlsafe()}
            self.assertNotEqual(self.request(self.guest, "/login", wrong, 401), blocked)
            for path in ("/products", "/orders", "/products/1/reviews", "/me/reviews"):
                self.request(one["token"], path, status=401)
            self.request(one["token"], "/orders", cart | {"request_id": "blocked"}, 401)
            self.request(one["token"], "/products/1/reviews", {"rating": 5, "text": "Да"}, 401)
            self.assertEqual(self.request(self.staff, "/orders"), [receipt])
            self.assertEqual(self.request(self.guest, "/products/1/reviews"), [])
            set_customer_blocked(db, one["id"], False)
        self.request(one["token"], "/orders", status=401)
        self.request(second["token"], "/orders", status=401)
        new = self.request(self.guest, "/login", self.details)
        self.assertEqual(self.request(new["token"], "/orders"), [receipt])

    def test_invalid_input_and_unknown_account(self):
        for body in ([], {}, self.details | {"role": "staff"}, self.details | {"id": 2}):
            self.request(self.guest, "/register", body, 400)
        for email in (None, 42, "a@", "@example.org", "a..b@example.org", "a@bad-.org",
                      "a@b", "a@b..ru", "user name@example.org", "a@b@example.org"):
            self.request(self.guest, "/register", self.details | {"email": email}, 400)
        for password in (None, 12345678, "x" * 7, "я" * 129, " " * 8, "x" * 8 + "\ud800"):
            self.request(self.guest, "/register", self.details | {"password": password}, 400)
        unknown = self.request(self.guest, "/login", self.details, 401)
        self.request(self.guest, "/register", self.details | {"password": "я" * 8})
        wrong = self.request(self.guest, "/login", self.details, 401)
        self.assertEqual(wrong, unknown)
        self.request(self.guest, "/register", {"email": "b@example.org", "password": "я" * 128})

    def test_duplicate_registration_rolls_back_users_and_personal_secrets_are_not_logged(self):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            one = self.request(self.guest, "/register", self.details)
            self.request(self.guest, "/register", self.details | {"email": one["email"]}, 409)
            two = self.request(self.guest, "/register", self.details | {"email": "b@example.org"})
        self.assertEqual(output.getvalue(), "")
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 4)
            rows = db.execute("SELECT salt, password_hash FROM accounts").fetchall()
            self.assertEqual(len({r["salt"] for r in rows}), 2)
            self.assertEqual(len({r["password_hash"] for r in rows}), 2)
        data = self.path.read_bytes()
        for value in (one["token"], two["token"], self.details["password"]):
            self.assertFalse(value.encode() in data)

    def test_concurrent_registration_issues_one_account(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.request, self.guest, "/register", self.details, (200, 409))
                    for _ in range(2)]
            self.assertEqual(sum("token" in job.result() for job in jobs), 1)
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 3)


class AccountMigrationTests(unittest.TestCase):
    def test_v5_preserves_account_order_review_and_catalog(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"
        email, password = "buyer@example.org", secrets.token_urlsafe()
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            _install_base(db)
            _upgrade_catalog(db)
            _install_reviews(db)
            _install_accounts(db)
            _install_inventory(db)
            db.execute("PRAGMA user_version = 5")
            user_id, _ = register(db, email, password)
            receipt = place_order(db, user_id, {1: 1}, "before-moderation")
            db.execute("INSERT INTO reviews (product_id, buyer_id, rating, text) VALUES (1, ?, 4, ?)",
                       (user_id, "В клетку."))
            before = db.execute("SELECT * FROM products ORDER BY id").fetchall()
        with closing(open_store(path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(login(db, email, password), (user_id, email))
            self.assertEqual(get_order(db, user_id, receipt.id), receipt)
            self.assertEqual(list_reviews(db, user_id, 1)[0]["text"], "В клетку.")
            self.assertEqual(db.execute("SELECT * FROM products ORDER BY id").fetchall(), before)
            for table, flag, version in (("accounts", "blocked", "session_version"),
                                         ("reviews", "hidden", "revision")):
                row = db.execute(f"SELECT {flag}, {version} FROM {table}").fetchone()
                self.assertEqual(tuple(row), (0, 0))
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"UPDATE {table} SET {flag} = 2")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v3_orders_and_guest_reviews_survive(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            _install_base(db)
            _upgrade_catalog(db)
            _install_reviews(db)
            db.execute("PRAGMA user_version = 3")
            receipt = place_order(db, 1, {1: 1}, "before-registration")
            db.execute("INSERT INTO reviews (product_id, buyer_id, rating, text) VALUES (1, 1, 4, ?)",
                       ("Подходит для конспектов.",))
            reviews = [dict(db.execute("SELECT rating, text, created_at FROM reviews").fetchone(),
                            mine=True)]
        with closing(open_store(path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0], 0)
            self.assertEqual(get_order(db, 1, receipt.id), receipt)
            self.assertEqual(list_reviews(db, 1, 1), reviews)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
