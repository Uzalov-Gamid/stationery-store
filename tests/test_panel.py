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
        for url in ("/", "/report/", "/add/", "/products/1/"):
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.customer)
        for url in ("/add/", "/products/1/", "/products/1/archive/", "/products/1/restore/"):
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
        packed = request(f"/orders/{order['id']}/pack", {}, staff)
        self.assertEqual(packed["status"], "packed")
        self.assertEqual(request("/orders"), [packed])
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
        self.client.post(url + "restore/", {"revision": "3"})
        self.assertIn(p["id"], [x["id"] for x in request("/products")])
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
