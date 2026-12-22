"""Проверка прав сотрудника, HTML-форм и общей базы с HTTP-службой заказа."""

import json
import os
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from store import open_store

try:
    import django
except ModuleNotFoundError:
    django = None


@unittest.skipUnless(django, "Установите requirements-web.txt для проверки панели")
class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from web import prepare
        cls.folder = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.enterClassContext(patch.dict(os.environ))
        cls.password = token_urlsafe()
        with patch("web.getpass", return_value=cls.password):
            prepare(cls.folder, demo=True)
        from django.contrib.auth import get_user_model
        from django.db import connections
        cls.addClassCleanup(connections.close_all)
        cls.manager = get_user_model().objects.get(username="manager")
        cls.customer = get_user_model().objects.create_user("reader", password=token_urlsafe())

    def setUp(self):
        from django.test import Client, override_settings
        self.path = Path(self.enterContext(TemporaryDirectory())) / "store.sqlite3"
        self.enterContext(override_settings(STORE=self.path))
        self.client = Client(HTTP_HOST="127.0.0.1")
        self.client.force_login(self.manager)
        self.fields = dict(name="Карандаши", sku="KL-12", category="Рисование",
                           price="189,50", stock="12")

    def get(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_staff_login_logout_and_permissions(self):
        self.client.logout()
        for url in ("/", "/report/", "/add/", "/products/1/", "/orders/", "/activity/"):
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get("/orders/").status_code, 302)
        for url in ("/orders/1/pack/", "/add/", "/products/1/", "/products/1/archive/", "/products/1/restore/"):
            self.assertEqual(self.client.post(url, self.fields).status_code, 302)
        self.client.logout()
        self.assertEqual(self.client.post("/login/", {"username": "manager",
                         "password": token_urlsafe()}).status_code, 200)
        self.assertEqual(self.client.post("/login/", {"username": "manager",
                         "password": self.password}).status_code, 302)
        self.assertIn("Товары", self.get("/"))
        self.assertEqual(self.client.post("/logout/").status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_mutations_require_post_and_csrf(self):
        from django.test import Client
        browser = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        browser.force_login(self.manager)
        self.assertEqual(browser.post("/add/", self.fields).status_code, 403)
        self.assertEqual(browser.post("/products/1/archive/").status_code, 403)
        self.assertEqual(browser.get("/products/1/archive/").status_code, 405)
        self.assertEqual(browser.get("/products/1/restore/").status_code, 405)
        self.assertEqual(browser.get("/orders/1/pack/").status_code, 405)
        self.assertEqual(browser.post("/orders/1/pack/").status_code, 403)
        self.assertEqual(self.client.post("/orders/999/pack/").status_code, 404)
        self.assertEqual(self.client.post("/orders/9223372036854775808/pack/").status_code, 404)
        self.assertEqual(browser.get("/products/999/").status_code, 404)
        self.assertEqual(browser.get("/", HTTP_HOST="elsewhere.invalid").status_code, 400)

    def test_prices_duplicates_and_escaping(self):
        for invalid in (dict(price="-1"), dict(price="1,234"), dict(stock="-2"),
                        dict(price="nan"), dict(name=" "), dict(sku="a/b")):
            r = self.client.post("/add/", self.fields | invalid)
            self.assertIn("errorlist", r.content.decode())
        item = self.fields | {"name": "<b>Карандаши</b>"}
        self.assertEqual(self.client.post("/add/", item).status_code, 302)
        self.assertIn("&lt;b&gt;Карандаши&lt;/b&gt;", self.get("/?q=карандаши"))
        self.assertNotIn("KL-12", self.get("/?category=Офис"))
        duplicate = self.client.post("/add/", self.fields | {"sku": "kl-12"})
        self.assertIn("уже есть", duplicate.content.decode())
        self.assertIn("2274,00", self.get("/report/?q=KL-12"))
        self.assertNotIn("KL-12", self.get("/report/?tab=empty"))

    def test_staff_only_for_customer_and_review_data(self):
        from django.test import Client
        from accounts import register
        from store import save_review
        email = "person@example.org"
        with closing(open_store(self.path)) as db:
            pk, _ = register(db, email, token_urlsafe())
            save_review(db, pk, 1, 4, "Отзыв для проверки")
        profile = f"/customers/{pk}/"
        urls = ["/customers/", profile, "/reviews/"]
        actions = [profile + "block/", profile + "unblock/",
                   f"/reviews/1/{pk}/hide/", f"/reviews/1/{pk}/publish/"]
        browser = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1")
        browser.force_login(self.manager)
        for action in actions:
            self.assertEqual(browser.get(action).status_code, 405)
            self.assertEqual(browser.post(action, {"revision": "0"}).status_code, 403)
        self.client.logout()
        for user in (None, self.customer):
            if user:
                self.client.force_login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 302)
            for url in actions:
                self.assertEqual(self.client.post(url, {"revision": "0"}).status_code, 302)
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.execute("SELECT blocked FROM accounts").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT hidden FROM reviews").fetchone()[0], 0)

    def test_registered_accounts_have_separate_histories(self):
        from accounts import register
        from store import place_order, save_review
        with closing(open_store(self.path)) as db:
            buyer, email = register(db, "reader@example.org", token_urlsafe())
            other, _ = register(db, "other@example.org", token_urlsafe())
            order = place_order(db, buyer, {1: 2, 2: 1}, "basket-1")
            place_order(db, buyer, {1: 1}, "basket-2")
            place_order(db, other, {2: 3}, "other")
            place_order(db, 1, {2: 1}, "guest")
            save_review(db, buyer, 1, 5, "Хорошая тетрадь")
            save_review(db, buyer, 2, 3, "Тонкая ручка")
            save_review(db, other, 1, 3, "Другой автор")
        self.assertIn("215,00 ₽", self.get("/customers/"))
        self.assertNotIn("other@example.org", self.get("/customers/?q=READER"))
        self.assertIn(email, self.get(f"/customers/?q={buyer}"))
        page = self.get(f"/customers/{buyer}/")
        self.assertIn("215,00 ₽", page)
        self.assertIn(f"/orders/?order={order.id}", page)
        self.assertIn("Хорошая тетрадь", page)
        self.assertNotIn("Другой автор", page)
        self.assertNotIn("password_hash", page)
        self.assertIn(email, self.get(f"/orders/?order={order.id}"))
        self.assertNotIn("Другой автор", self.get(f"/reviews/?buyer={buyer}"))
        self.assertNotIn("Тонкая ручка", self.get("/reviews/?product=1"))
        for pk in (1, 2, 9223372036854775808):
            self.assertEqual(self.client.post(f"/customers/{pk}/block/").status_code, 404)
        for action, tab in (("block", "blocked"), ("unblock", "active")):
            self.assertEqual(self.client.post(f"/customers/{buyer}/{action}/").status_code, 302)
            self.assertIn(email, self.get(f"/customers/?tab={tab}"))
            self.assertIn("215,00 ₽", self.get(f"/customers/{buyer}/"))

    def test_review_visibility_and_stale_action(self):
        from store import list_reviews, save_review
        with closing(open_store(self.path)) as db:
            save_review(db, 1, 1, 2, "Первая редакция")
            save_review(db, 1, 1, 5, "<b>Отлично</b>")
        self.assertIn("&lt;b&gt;Отлично", self.get("/reviews/?q=ОТЛИЧНО&rating=5"))
        self.assertNotIn("Отлично", self.get("/reviews/?rating=2"))
        self.assertIn("Гость", self.get("/reviews/"))
        for stale in ("", "0", "9999999999999999999999", "-1"):
            self.client.post("/reviews/1/1/hide/", {"revision": stale})
            self.assertIn("Отлично", self.get("/reviews/?tab=visible"))
        response = self.client.post("/reviews/1/1/hide/?rating=5", {"revision": "1"})
        self.assertEqual(response.url, "/reviews/?rating=5")
        self.assertIn("Отлично", self.get("/reviews/?tab=hidden"))
        with closing(open_store(self.path)) as db:
            self.assertEqual(list_reviews(db, 1, 1), [])
        self.client.post("/reviews/1/1/publish/", {"revision": "2"})
        with closing(open_store(self.path)) as db:
            self.assertEqual(list_reviews(db, 1, 1)[0]["text"], "<b>Отлично</b>")

    def test_queue_selection_and_archive(self):
        from store import place_order
        with closing(open_store(self.path)) as db:
            first = place_order(db, 1, {1: 1}, "one")
            second = place_order(db, 1, {2: 2}, "two")
        self.assertIn("Тетрадь 48 листов", self.get("/orders/"))
        self.assertIn("Ручка синяя", self.get(f"/orders/?order={second.id}"))
        self.client.post("/products/1/archive/", {"revision": "1"})
        self.assertIn("Тетрадь 48 листов", self.get("/orders/"))
        self.client.post(f"/orders/{first.id}/pack/")
        self.assertIn("Ручка синяя", self.get("/orders/"))
        self.assertIn("Тетрадь 48 листов", self.get("/orders/?tab=packed"))

    def test_activity_counts_and_catalog_revision(self):
        from store import pack_order, place_order
        initial = self.client.get("/activity/").json()
        self.assertEqual(initial, {"orders": 0, "pending": 0, "catalog": 36})
        with closing(open_store(self.path)) as db:
            order = place_order(db, 1, {1: 1}, "one")
            after = self.client.get("/activity/").json()
            self.assertEqual(after, {"orders": 1, "pending": 1, "catalog": 37})
            pack_order(db, 2, order.id)
            self.assertEqual(self.client.get("/activity/").json(), after | {"pending": 0})

    def test_existing_manager_and_password_reset(self):
        from web import prepare
        new_password = token_urlsafe()
        with patch("web.getpass", side_effect=AssertionError):
            prepare(self.folder, demo=True)
        with patch("web.getpass", return_value=new_password):
            prepare(self.folder, demo=True, reset_password=True)
        self.assertEqual(self.client.get("/orders/").status_code, 302)
        self.assertFalse(self.client.login(username="manager", password=self.password))
        self.assertTrue(self.client.login(username="manager", password=new_password))
        with patch("web.getpass", return_value=self.password):
            prepare(self.folder, demo=True, reset_password=True)
        self.manager.refresh_from_db()

    def test_purchase_refresh_archive_and_restore(self):
        from server import create_server
        buyer, staff = token_urlsafe(), token_urlsafe()
        server = self.enterContext(create_server(self.path, buyer, staff))
        thread = Thread(target=server.serve_forever, args=(.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        def request(url, data=None, token=buyer):
            with closing(HTTPConnection(*server.server_address, timeout=5)) as http:
                http.request("POST" if data is not None else "GET", url,
                             json.dumps(data) if data is not None else None,
                             {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
                result = http.getresponse()
                self.assertEqual(result.status, 200)
                return json.loads(result.read())

        self.assertEqual(self.client.post("/add/", self.fields).status_code, 302)
        p = next(p for p in request("/products") if p["sku"] == "KL-12")
        url = f"/products/{p['id']}/"
        self.assertIn("189,50", self.get(url))
        order = request("/orders", {"request_id": "panel-check", "items": [
            {"product_id": p["id"], "quantity": 2, "unit_price_kopecks": 18950}]})
        self.assertEqual(request("/orders", token=staff), [order])
        page = self.get("/orders/?tab=new")
        self.assertIn("379,00 ₽", page)
        self.assertIn("Карандаши", page)
        self.assertIn("Заказ собран", page)
        pack_url = f"/orders/{order['id']}/pack/"
        for _ in range(2):
            self.assertEqual(self.client.post(pack_url, {"tab": "new"}).url, "/orders/?tab=new")
        self.assertEqual(request("/orders"), [order | {"status": "packed"}])
        self.assertIn("Очередь пуста", self.get("/orders/?tab=new"))
        self.assertNotIn("Заказ собран", self.get("/orders/?tab=packed"))
        change = self.fields | {"price": "194.90", "stock": 10, "revision": 0}
        self.assertIn("Загрузить актуальные данные", self.client.post(url, change).content.decode())
        self.assertIn("1895,00", self.get("/report/?q=KL-12"))
        self.assertEqual(self.client.post(url, change | {"revision": 1}).status_code, 302)
        self.assertIn("1949,00", self.get("/report/?q=KL-12"))
        self.client.post(url + "archive/", {"revision": "1"})
        self.assertIn("KL-12", self.get("/"))
        self.client.post(url + "archive/", {"revision": "2"})
        self.assertIn("KL-12", self.get("/?tab=archive"))
        self.assertNotIn(p["id"], [x["id"] for x in request("/products")])
        self.assertEqual(request("/orders")[0]["total_kopecks"], 37900)
        self.assertIn("379,00 ₽", self.get("/orders/?tab=packed"))
        self.client.post(url + "restore/", {"revision": "3"})
        self.assertIn(p["id"], [x["id"] for x in request("/products")])
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
