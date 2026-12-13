"""Проверка видимого пути от каталога до собранного заказа без записи на диск."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from main import Shop, load_window
from store import open_store


def visible_items(root):
    for item in root.childItems():
        if item.isVisible():
            yield item
            yield from visible_items(item)


class ShopWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        QQuickStyle.setStyle("Basic")

    def setUp(self):
        self.db = open_store(":memory:")
        self.addCleanup(self.db.close)
        self.shop = Shop(self.db)
        self.engine = load_window(self.shop)
        self.window = self.engine.rootObjects()[0]
        self.addCleanup(self.window.close)
        QTest.qWaitForWindowExposed(self.window)
        QTest.qWait(30)

    def click(self, name):
        for item in visible_items(self.window.contentItem()):
            if item.objectName() == name:
                middle = QPointF(item.width() / 2, item.height() / 2)
                QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier,
                                 item.mapToScene(middle).toPoint())
                QTest.qWait(30)
                return
        self.fail(f"Кнопка {name} не найдена")

    def test_purchase_and_packing(self):
        self.click("add-1")
        self.click("increase-1")
        self.click("add-2")
        self.click("cart")
        self.assertEqual(self.shop.count, 3)
        self.assertEqual(self.shop.total, "155 ₽")
        self.click("checkout")
        self.assertEqual(self.shop.count, 0)
        self.assertEqual(self.window.property("page"), 2)
        self.click("page-3")
        self.click("pack-1")
        self.click("page-2")
        self.assertTrue(self.shop.history(False)[0]["packed"])

    def test_compact_cart(self):
        self.window.resize(390, 780)
        QTest.qWait(30)
        self.click("filter-2")
        self.click("add-2")
        self.click("cart")
        self.assertEqual(self.shop.total, "35 ₽")
        self.click("decrease-2")
        self.assertEqual(self.shop.count, 0)
