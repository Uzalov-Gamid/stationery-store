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
