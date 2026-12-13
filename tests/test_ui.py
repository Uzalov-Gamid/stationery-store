"""Проверка видимого пути от каталога до собранного заказа без записи на диск."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from main import open_windows
from client import local_service


def visible_items(root):
    for item in root.childItems():
        if item.isVisible():
            yield item
            yield from visible_items(item)


def setUpModule():
    global app
    app = QGuiApplication.instance() or QGuiApplication([])
    QQuickStyle.setStyle("Basic")


class WindowTestCase(unittest.TestCase):
    pair = False

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.service = self.enterContext(local_service(Path(directory) / "shop.db"))
        self.shops, self.engines = open_windows(*self.service, self.pair)
        self.windows = [engine.rootObjects()[0] for engine in self.engines]
        self.shop = self.shops[0]
        self.window = self.windows[0]
        for window in self.windows:
            self.addCleanup(window.close)
            window.resize(570 if self.pair else 1060, 780)
            self.assertTrue(QTest.qWaitForWindowExposed(window))
        self.until(lambda: len(self.shop.products) == 6)

    def until(self, condition):
        for _ in range(150):
            if condition():
                return
            QTest.qWait(15)
        self.fail("Истекло время ожидания ответа от магазина")

    def click(self, name):
        for item in visible_items(self.window.contentItem()):
            if item.objectName() == name:
                middle = QPointF(item.width() / 2, item.height() / 2)
                QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier,
                                 item.mapToScene(middle).toPoint())
                QTest.qWait(30)
                return
        self.fail(f"Кнопка {name} не найдена")

    def controls(self):
        return {item.objectName(): item for item in visible_items(self.window.contentItem())
                if item.objectName()}


class ShopWindowTests(WindowTestCase):
    def test_search_and_filter_reset(self):
        self.window.resize(390, 780)
        QTest.qWait(30)
        search = self.controls()["search"]
        search.setProperty("text", "nb 48")
        self.until(lambda: "add-2" not in self.controls())
        self.assertIn("add-1", self.controls())
        self.click("filter-2")
        self.assertNotIn("add-1", self.controls())
        self.click("reset-filters")
        self.assertEqual(search.property("text"), "")
        self.assertEqual(self.window.property("category"), 0)
        self.assertIn("add-1", self.controls())
        self.assertIn("add-2", self.controls())

    def test_purchase_and_packing(self):
        self.click("add-1")
        self.click("increase-1")
        self.click("add-2")
        self.click("cart")
        self.assertEqual(self.shop.count, 3)
        self.assertEqual(self.shop.total, "155 ₽")
        self.click("checkout")
        self.until(lambda: self.window.property("page") == 2 and self.shop.orders)
        self.assertEqual(self.shop.count, 0)
        self.assertEqual(self.window.property("page"), 2)
        self.click("page-3")
        self.click("pack-1")
        self.click("page-2")
        self.until(lambda: self.shop.orders[0]["packed"])

    def test_compact_cart(self):
        self.window.resize(390, 780)
        QTest.qWait(30)
        self.click("filter-2")
        self.click("add-2")
        self.click("cart")
        self.assertEqual(self.shop.total, "35 ₽")
        self.click("decrease-2")
        self.assertEqual(self.shop.count, 0)


class PairedWindowTests(WindowTestCase):
    pair = True

    def test_order_moves_between_windows(self):
        buyer, staff = self.shops
        self.assertIsNone(buyer.staff)
        self.assertIsNone(staff.buyer)
        self.assertNotIn("page-3", self.controls())
        self.click("add-1")
        self.click("increase-1")
        self.click("add-2")
        self.click("cart")
        self.click("checkout")
        self.until(lambda: staff.orders and buyer.orders)
        self.assertEqual(staff.orders, buyer.orders)
        self.assertEqual(staff.orders[0]["total"], "155 ₽")
        self.assertFalse(buyer.orders[0]["packed"])
        self.assertNotIn("pack-1", self.controls())

        self.window = self.windows[1]
        self.assertNotIn("cart", self.controls())
        self.click("pack-1")
        self.until(lambda: buyer.orders[0]["packed"] and staff.orders[0]["packed"])
        self.assertEqual(buyer.orders, staff.orders)
        self.assertNotIn("pack-1", self.controls())
