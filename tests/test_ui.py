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

from main import close_windows, open_windows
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
        self.addCleanup(close_windows, self.shops, self.engines)
        for window in self.windows:
            window.resize(390, 780)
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

    def test_buyer_can_order_but_cannot_pack(self):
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
        self.assertNotIn("page-3", self.controls())
        self.assertNotIn("pack-1", self.controls())
        self.assertIsNone(self.shop.staff)
        self.shop.visit(3)
        self.assertEqual(self.shop.page, 2)
        self.assertFalse(self.shop.orders[0]["packed"])

    def test_favorite_and_local_profile(self):
        self.click("favorite-1")
        self.assertEqual(self.shop.profile.favorites, [1])
        self.click("page-4")
        self.assertIn("add-1", self.controls())
        self.assertNotIn("add-2", self.controls())
        self.click("profile")
        self.controls()["customer-name"].setProperty("text", "  Ирина  ")
        self.click("save-profile")
        self.assertEqual(self.shop.profile.displayName, "Ирина")
        self.click("back-profile")
        self.assertEqual(self.window.property("page"), 4)
        self.assertEqual(self.controls()["profile"].property("text"), "И")
        self.click("favorite-1")
        self.assertEqual(self.shop.profile.favorites, [])
        self.click("reset-filters")
        self.assertEqual(self.window.property("page"), 0)

    def test_product_sheet_to_cart(self):
        self.click("details-2")
        self.until(lambda: "detail-add-2" in self.controls())
        self.click("detail-favorite")
        self.click("detail-add-2")
        self.click("detail-cart")
        self.assertEqual(self.window.property("page"), 1)
        self.assertEqual(self.shop.profile.favorites, [2])
        self.assertEqual(self.shop.total, "35 ₽")

    def test_phone_viewport_and_fixed_navigation(self):
        for width, height in [(340, 580), (360, 720), (390, 844), (430, 900)]:
            with self.subTest(width=width):
                self.window.resize(width, height)
                QTest.qWait(40)
                items = self.controls()
                self.assertEqual(items["mobile-viewport"].width(), width)
                scroll = items["scroll"]
                nav = items["cart"]
                first = nav.mapToScene(QPointF(0, 0)).y()
                self.assertEqual(first, height - nav.height())
                scroll.setProperty("contentY", scroll.property("contentHeight") - scroll.height())
                QTest.qWait(30)
                self.assertEqual(first, nav.mapToScene(QPointF(0, 0)).y())
                self.assertLessEqual(items["add-6"].mapToScene(QPointF(0, 48)).y(), first)
                self.click("add-6")
                self.assertEqual(self.shop.count, 1)
                self.click("cart")
                self.assertEqual(scroll.property("contentY"), 0)
                self.click("decrease-6")
                self.assertEqual(self.shop.count, 0)
                self.click("browse-cart")

    def test_sold_out_product_has_no_add_button(self):
        self.shop.catalog[1]["stock"] = 0
        self.shop.changed.emit()
        self.until(lambda: "add-1" not in self.controls())
        QTest.qWait(35)
        self.click("details-1")
        self.assertFalse(self.controls()["detail-add-1"].isEnabled())
        self.assertEqual(self.shop.count, 0)
        self.click("close-detail")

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
