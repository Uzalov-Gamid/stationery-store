import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QGuiApplication

from client import StoreClient, local_service


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication(["test", "-platform", "offscreen"])

    def call(self, client, route, body=None):
        loop = QEventLoop()
        results = []
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        timeout.start(4000)

        def finish(data, error):
            results.append((data, error))
            loop.quit()

        client.request(route, finish, body)
        loop.exec()
        self.assertTrue(results, "Нет ответа от сервера")
        return results[0]

    def test_independent_clients(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "shop.db"
            with local_service(path) as (url, buyer_key, staff_key):
                buyer = StoreClient(url, buyer_key)
                staff = StoreClient(url, staff_key)
                products, error = self.call(buyer, "/products")
                self.assertIsNone(error)
                self.assertEqual(len(products), 36)
                self.assertTrue(products[-1]["category"])
                order, error = self.call(buyer, "/orders", {
                    "request_id": "check",
                    "items": [{"product_id": 1, "quantity": 2, "unit_price_kopecks": 6000}],
                })
                self.assertIsNone(error)
                self.assertEqual(self.call(staff, "/orders"), ([order], None))
                pack = f"/orders/{order['id']}/pack"
                self.assertIsNotNone(self.call(buyer, pack, {})[1])
                self.assertEqual(self.call(staff, pack, {})[0]["status"], "packed")
            with local_service(path) as (url, new_key, _):
                old_client = StoreClient(url, buyer_key)
                new_client = StoreClient(url, new_key)
                self.assertIsNotNone(self.call(old_client, "/orders")[1])
                orders, error = self.call(new_client, "/orders")
                self.assertIsNone(error)
                self.assertEqual(orders[0]["status"], "packed")
