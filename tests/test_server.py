import json
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from server import create_server
from store import open_store, place_order


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "store.db"
        self.buyer, self.staff = secrets.token_urlsafe(), secrets.token_urlsafe()
        server = self.enterContext(create_server(self.path, self.buyer, self.staff))
        self.address = server.server_address
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.cart = {
            "request_id": "first",
            "items": [
                {"product_id": 1, "quantity": 2, "unit_price_kopecks": 6000},
                {"product_id": 2, "quantity": 1, "unit_price_kopecks": 3500},
            ],
        }

    def request(self, token, path, body=None, status=200, *, method=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        with closing(HTTPConnection(*self.address, timeout=5)) as client:
            client.request(method or ("GET" if body is None else "POST"), path, body, headers)
            response = client.getresponse()
            self.assertEqual(response.headers.get_content_type(), "application/json")
            data = json.loads(response.read())
            self.assertEqual(response.status, status, data)
            if status >= 400:
                self.assertEqual(set(data), {"error"})
                self.assertIsInstance(data["error"], str)
            return data

    def test_purchase_pack_and_read_back(self):
        products = self.request(self.buyer, "/products")
        self.assertEqual(self.request(self.staff, "/products"), products)
        self.assertEqual(len(products), 36)
        original = {"id": 1, "sku": "NB-48", "name": "Тетрадь 48 листов",
                    "price_kopecks": 6000, "stock": 24}
        self.assertEqual({key: products[0][key] for key in original}, original)
        for product in products:
            self.assertEqual(set(product), {*original, "brand", "category", "description"})
            self.assertTrue(product["category"])
            self.assertTrue(product["description"])
        order = self.request(self.buyer, "/orders", self.cart)
        self.assertEqual(set(order), {"id", "buyer_id", "created_at", "status", "items",
                                      "total_kopecks"})
        self.assertEqual(order["buyer_id"], 1)
        self.assertEqual(order["status"], "new")
        self.assertEqual(order["total_kopecks"], 15_500)
        self.assertEqual(order["items"], [
            item | {"product_name": product["name"]}
            for item, product in zip(self.cart["items"], products)
        ])
        self.assertEqual(self.request(self.staff, "/orders"), [order])
        path = f"/orders/{order['id']}/pack"
        packed = self.request(self.staff, path, {})
        self.assertEqual(packed, order | {"status": "packed"})
        self.assertEqual(self.request(self.buyer, "/orders"), [packed])
        self.assertEqual(self.request(self.staff, path, {}), packed)

    def test_order_from_expanded_catalog(self):
        products = self.request(self.buyer, "/products")
        product = next(p for p in reversed(products) if p["id"] > 6 and p["stock"])
        line = {"product_id": product["id"], "quantity": 1,
                "unit_price_kopecks": product["price_kopecks"]}
        order = self.request(self.buyer, "/orders", {"request_id": "extra", "items": [line]})
        self.assertEqual(order["items"], [line | {"product_name": product["name"]}])
        self.assertEqual(order["total_kopecks"], product["price_kopecks"])
        self.assertEqual(self.request(self.staff, "/orders"), [order])
        updated = {p["id"]: p for p in self.request(self.buyer, "/products")}
        self.assertEqual(updated[product["id"]], product | {"stock": product["stock"] - 1})

    def test_buyer_sees_only_own_orders_staff_sees_newest_first(self):
        mine = self.request(self.buyer, "/orders", self.cart)
        with closing(open_store(self.path)) as db:
            db.execute("INSERT INTO users VALUES (3, 'Другой покупатель', 'buyer')")
            other = place_order(db, 3, {2: 1}, "first")
        self.assertEqual(self.request(self.buyer, "/orders"), [mine])
        all_orders = self.request(self.staff, "/orders")
        self.assertEqual([o["id"] for o in all_orders], [other.id, mine["id"]])

    def test_retry_after_price_change_and_rollback_on_new_order(self):
        order = self.request(self.buyer, "/orders", self.cart)
        with closing(open_store(self.path)) as db:
            db.execute("UPDATE products SET price_kopecks = 4100 WHERE id = 2")
        before = self.request(self.buyer, "/products")
        self.assertEqual(self.request(self.buyer, "/orders", self.cart), order)
        self.request(self.buyer, "/orders", self.cart | {"request_id": "new"}, 409)
        self.request(self.buyer, "/orders", self.cart | {"items": self.cart["items"][:1]}, 409)
        self.assertEqual(self.request(self.buyer, "/products"), before)
        self.assertEqual(self.request(self.buyer, "/orders"), [order])

    def test_concurrent_retries_sell_only_once(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.request, self.buyer, "/orders", self.cart) for _ in range(2)]
            first, second = [job.result() for job in jobs]
        self.assertEqual(first, second)
        self.assertEqual(self.request(self.staff, "/orders"), [first])
        products = self.request(self.buyer, "/products")
        self.assertEqual([p["stock"] for p in products[:2]], [22, 39])

    def test_authorization_routing_and_invalid_pack(self):
        self.request(None, "/products", status=401)
        self.request(secrets.token_urlsafe(), "/orders", self.cart, 401)
        self.request(self.staff, "/orders", self.cart, 403)
        self.request(self.buyer, "/orders/1/pack", {}, 403)
        self.request(self.staff, "/orders/1/pack", {"buyer_id": 1}, 400)
        self.request(self.staff, "/orders/1/pack", {}, 404)
        self.request(self.staff, "/orders/1/pack", status=405)
        self.request(self.staff, "/orders", method="DELETE", status=405)
        self.request(self.buyer, "/unknown", status=404)
        self.assertEqual(self.request(self.staff, "/orders"), [])

    def test_invalid_cart_and_insufficient_stock_change_nothing(self):
        before = self.request(self.buyer, "/products")
        line = self.cart["items"][0]
        for body in (b"{", [], {}, self.cart | {"request_id": 123}, self.cart | {"buyer_id": 3},
                     self.cart | {"items": []}, self.cart | {"items": [line, line]}):
            with self.subTest(body=body):
                self.request(self.buyer, "/orders", body, 400)
        for change in ({"product_id": True}, {"product_id": 2**63}, {"quantity": 0},
                       {"quantity": 1.0}, {"quantity": False}, {"unit_price_kopecks": -1},
                       {"unit_price_kopecks": "6000"}, {"unit_price_kopecks": True}):
            with self.subTest(change=change):
                self.request(self.buyer, "/orders", self.cart | {"items": [line | change]}, 400)
        self.cart["items"][1]["quantity"] = 41
        self.request(self.buyer, "/orders", self.cart, 409)
        self.assertEqual(self.request(self.buyer, "/products"), before)
        self.assertEqual(self.request(self.staff, "/orders"), [])

    def test_rejects_external_binding_unsafe_tokens_and_transient_database(self):
        with self.assertRaises(ValueError):
            create_server(self.path, self.buyer, self.staff, host="0.0.0.0")
        with self.assertRaises(ValueError):
            create_server(":memory:", self.buyer, self.staff)
        for token in ("", " ", self.buyer):
            with self.assertRaises(ValueError):
                create_server(self.path, self.buyer, token)
