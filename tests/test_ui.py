"""Проверка пути покупателя от каталога до собранного заказа на временной базе."""

import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from client import local_service
from inventory import create_product, set_archived, update_product
from main import close_window, open_window
from server import STAFF, _Handler
from store import get_order, open_store, pack_order, set_customer_blocked, set_review_hidden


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
    open_catalog = True

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.database = Path(directory) / "shop.db"
        url, buyer_key, _ = self.enterContext(local_service(self.database))
        self.shop, engine = open_window(url, buyer_key)
        self.addCleanup(close_window, self.shop, engine)
        self.window, = engine.rootObjects()
        self.window.resize(390, 780)
        self.assertTrue(QTest.qWaitForWindowExposed(self.window))
        self.assertIn("auth-guest", self.controls())
        if self.open_catalog:
            self.click("auth-guest")
            self.until(lambda: len(self.shop.products) == 36)
            self.assertEqual(self.window.property("page"), 6)
            self.click("page-0")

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
                animated = ("review-product-", "details-", "close-detail", "detail-cart", "sort", "submit-review")
                QTest.qWait(240 if name.startswith(animated) else 35)
                return
        self.fail(f"Кнопка {name} не найдена")

    def controls(self):
        return {item.objectName(): item for item in visible_items(self.window.contentItem())
                if item.objectName()}


class SignInTests(WindowTestCase):
    open_catalog = False

    def fill(self, password):
        self.controls()["auth-email"].setProperty("text", "buyer@example.org")
        self.controls()["auth-password"].setProperty("text", password)
        self.click("auth-submit")
        self.until(lambda: not self.shop.session.busy)

    def test_provider_placeholders_preserve_form_without_signing_in(self):
        request = self.enterContext(patch("client.StoreClient.request"))
        providers = {"auth-google": "Google", "auth-apple": "Apple", "auth-yandex": "Яндекс"}
        for mode in ("Войти", "Зарегистрироваться"):
            email, password = "buyer@example.org", token_urlsafe()
            self.controls()["auth-email"].setProperty("text", email)
            self.controls()["auth-password"].setProperty("text", password)
            for button, provider in providers.items():
                with self.subTest(mode=mode, provider=provider):
                    self.click(button)
                    form = self.controls()
                    self.assertIn(provider, form["auth-provider-hint"].property("text"))
                    self.assertEqual(form["auth-submit"].property("text"), mode)
                    self.assertEqual(form["auth-email"].property("text"), email)
                    self.assertEqual(form["auth-password"].property("text"), password)
                    self.assertFalse(self.shop.session.authenticated)
                    self.assertFalse(self.shop.session.busy)
                    request.assert_not_called()
            self.click("auth-switch")
            self.assertNotIn("auth-provider-hint", self.controls())

    def test_registration_guest_and_returning_account(self):
        self.assertNotIn("cart", self.controls())
        self.assertNotIn("details-7", self.controls())
        password = token_urlsafe()
        self.click("auth-switch")
        self.fill(password)
        self.until(lambda: len(self.shop.products) == 36)
        self.assertEqual(self.window.property("page"), 6)
        self.click("page-0")
        self.click("favorite-7")
        self.click("add-7")
        request_id = self.shop.request_id
        self.click("profile")
        self.assertEqual(self.controls()["profile-email"].property("text"), "buyer@example.org")
        self.controls()["customer-name"].setProperty("text", "Анна")
        self.click("save-profile")
        self.click("logout")
        self.until(lambda: not self.shop.session.authenticated)
        self.assertEqual(self.controls()["auth-password"].property("text"), "")
        self.fill(token_urlsafe())
        self.assertIn("auth-error", self.controls())
        self.click("auth-guest")
        self.assertEqual(self.shop.count, 0)
        self.assertEqual(self.shop.profile.favorites, [])
        self.click("page-0")
        self.click("add-8")
        self.click("profile")
        self.assertEqual(self.controls()["customer-name"].property("text"), "")
        self.click("logout")
        self.fill(password)
        self.assertTrue(self.shop.session.authenticated)
        self.assertEqual(self.shop.cart, {7: 1})
        self.assertEqual(self.shop.request_id, request_id)
        self.assertEqual(self.shop.profile.favorites, [7])
        self.assertEqual(self.shop.profile.displayName, "Анна")
        self.click("profile")
        self.click("logout")
        self.until(lambda: not self.shop.session.authenticated)
        self.click("auth-guest")
        self.assertEqual(self.shop.cart, {8: 1})

    def test_block_dismisses_product_and_lets_another_customer_in(self):
        self.click("auth-switch")
        password = token_urlsafe()
        self.fill(password)
        self.until(lambda: len(self.shop.products) == 36)
        self.click("page-0")
        self.click("add-7")
        self.click("details-7")
        with closing(open_store(self.database)) as db:
            user_id = db.execute("SELECT user_id FROM accounts").fetchone()[0]
            set_customer_blocked(db, user_id, True)
        self.shop.poll.setInterval(100)
        self.until(lambda: not self.shop.session.authenticated)
        QTest.qWait(240)
        self.assertNotIn("close-detail", self.controls())
        self.assertIn("заблокировал", self.controls()["auth-error"].property("text"))
        self.fill(password)
        self.assertFalse(self.shop.session.authenticated)
        self.assertIn("заблокировал", self.controls()["auth-error"].property("text"))
        self.click("auth-switch")
        self.controls()["auth-email"].setProperty("text", "another@example.org")
        self.controls()["auth-password"].setProperty("text", token_urlsafe())
        self.click("auth-submit")
        self.until(lambda: self.shop.session.authenticated)
        self.assertEqual(self.shop.count, 0)

    def test_home_features_and_global_search(self):
        self.window.resize(340, 520)
        QTest.qWait(50)
        self.click("auth-guest")
        self.until(lambda: len(self.shop.products) == 36)
        self.assertIn("stories", self.controls())
        self.assertNotIn("details-7", self.controls())
        self.click("feature-notes")
        self.assertIn("details-31", self.controls())
        self.assertNotIn("details-8", self.controls())
        self.click("clear-feature")
        self.assertEqual(self.controls()["result-count"].property("text"), "36 товаров")
        self.click("page-6")
        self.click("toggle-search")
        self.assertIn("search", self.controls())


class ShopWindowTests(WindowTestCase):
    def test_search_and_filter_reset(self):
        self.window.resize(390, 780)
        QTest.qWait(30)
        self.click("toggle-search")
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
        self.click("add-7")
        self.click("increase-7")
        self.click("add-8")
        self.click("cart")
        self.assertEqual(self.shop.count, 3)
        self.assertEqual(self.shop.total, "2 130 ₽")
        self.click("checkout")
        self.until(lambda: self.window.property("page") == 2 and self.shop.orders)
        self.assertEqual(self.shop.count, 0)
        self.assertEqual(self.window.property("page"), 2)
        self.assertNotIn("page-3", self.controls())
        self.assertNotIn("pack-1", self.controls())
        self.assertFalse(hasattr(self.shop, "staff"))
        self.assertFalse(hasattr(self.shop, "pack"))
        self.shop.visit(3)
        self.assertEqual(self.shop.page, 2)
        self.assertFalse(self.shop.orders[0]["packed"])

    def test_favorite_and_local_profile(self):
        self.click("favorite-7")
        self.assertEqual(self.shop.profile.favorites, [7])
        self.click("page-4")
        self.assertIn("add-7", self.controls())
        self.assertNotIn("add-8", self.controls())
        self.click("profile")
        self.controls()["customer-name"].setProperty("text", "  Ирина  ")
        self.click("save-profile")
        self.assertEqual(self.shop.profile.displayName, "Ирина")
        self.click("back-profile")
        self.assertEqual(self.window.property("page"), 4)
        self.assertEqual(self.controls()["profile"].property("text"), "И")
        self.click("favorite-7")
        self.assertEqual(self.shop.profile.favorites, [])
        self.click("reset-filters")
        self.assertEqual(self.window.property("page"), 0)

    def test_rating_and_review_can_be_revised_and_do_not_leak_between_items(self):
        self.click("details-7")
        self.until(lambda: not self.shop.reviews.busy)
        self.click("see-reviews")
        QTest.qWait(390)
        for index, text in [(3, "<b>Отзыв</b>"), (5, "Хорошая бумага")]:
            self.click("write-review")
            QTest.qWait(190)
            if index == 3:
                self.assertFalse(self.controls()["submit-review"].isEnabled())
            self.click(f"rating-{index}")
            self.controls()["review-input"].setProperty("text", text)
            self.click("submit-review")
            self.until(lambda: not self.shop.reviews.busy)
            QTest.qWait(440)
            self.assertEqual(len(self.shop.reviews.rows), 1)
            self.assertEqual(self.shop.reviews.rows[0]["rating"], index)
            self.assertEqual(self.controls()["my-review"].property("text"), text)
        self.click("close-detail")
        self.click("details-8")
        self.until(lambda: not self.shop.reviews.busy)
        self.assertFalse(self.shop.reviews.rows)
        self.assertNotIn("my-review", self.controls())
        self.click("close-detail")
        self.click("details-7")
        self.until(lambda: bool(self.shop.reviews.rows))
        self.assertEqual(self.controls()["my-review"].property("text"), "Хорошая бумага")

    def test_open_product_reflects_review_moderation(self):
        self.click("details-7")
        self.until(lambda: not self.shop.reviews.busy)
        self.shop.reviews.submit(4, "Гладкая бумага")
        self.until(lambda: bool(self.shop.reviews.rows))
        self.shop.poll.setInterval(100)
        with closing(open_store(self.database)) as db:
            set_review_hidden(db, 7, 1, 0, True)
            self.until(lambda: not self.shop.reviews.rows)
            self.assertNotIn("my-review", self.controls())
            set_review_hidden(db, 7, 1, 1, False)
            self.until(lambda: bool(self.shop.reviews.rows))
        self.assertEqual(self.controls()["my-review"].property("text"), "Гладкая бумага")

    def test_my_reviews_empty_state_returns_to_full_catalog(self):
        self.click("profile")
        self.click("profile-page-7")
        self.until(lambda: not self.shop.myReviews.busy)
        # Дождаться размещения кнопки после смены сообщения о загрузке.
        self.until(lambda: "reviews-browse" in self.controls()
                   and self.controls()["reviews-browse"].y() > self.controls()["reviews-state"].y())
        QTest.qWait(60)
        self.click("reviews-browse")
        self.assertEqual(self.window.property("page"), 0)
        self.assertEqual(self.controls()["result-count"].property("text"), "36 товаров")

    def test_my_reviews_edit_product_navigation_and_logout(self):
        self.shop.reviews.load(7)
        self.until(lambda: not self.shop.reviews.busy)
        self.shop.reviews.submit(4, "Первое впечатление")
        self.until(lambda: bool(self.shop.reviews.rows))
        self.click("profile")
        self.click("profile-page-7")
        self.until(lambda: bool(self.shop.myReviews.rows))
        QTest.qWait(120)
        self.click("review-edit-7")
        self.until(lambda: not self.shop.reviews.busy)
        QTest.qWait(190)
        field = self.controls()["review-input"]
        self.assertEqual(field.property("text"), "Первое впечатление")
        field.setProperty("text", "Плотная бумага")
        self.click("rating-5")
        self.click("submit-review")
        self.until(lambda: self.shop.myReviews.rows[0]["rating"] == 5)
        self.assertEqual(len(self.shop.myReviews.rows), 1)
        self.assertEqual(self.controls()["review-text-7"].property("text"), "Плотная бумага")
        self.click("review-product-7")
        self.until(lambda: bool(self.shop.reviews.rows))
        self.assertEqual(self.controls()["my-review"].property("text"), "Плотная бумага")
        self.assertEqual(self.shop.reviews.rows[0]["rating"], 5)
        self.click("close-detail")
        self.click("back-profile")
        self.assertEqual(self.window.property("page"), 5)
        self.click("back-profile")
        self.assertEqual(self.window.property("page"), 0)
        self.click("profile")
        self.click("logout")
        self.assertEqual(self.shop.myReviews.rows, [])
        self.assertNotIn("review-text-7", self.controls())

    def test_product_page_to_cart(self):
        self.click("details-8")
        self.until(lambda: "detail-add-8" in self.controls())
        self.click("detail-favorite")
        self.click("detail-add-8")
        self.click("detail-cart")
        self.assertEqual(self.window.property("page"), 1)
        self.assertEqual(self.shop.profile.favorites, [8])
        self.assertEqual(self.shop.total, "1 490 ₽")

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
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE products SET stock = 0 WHERE id = 7")
        self.shop.refresh()
        self.until(lambda: "add-7" not in self.controls())
        QTest.qWait(35)
        self.click("details-7")
        self.assertFalse(self.controls()["detail-add-7"].isEnabled())
        self.assertEqual(self.shop.count, 0)
        self.click("close-detail")

    def test_catalog_views_price_order_and_sku(self):
        self.assertEqual(self.controls()["result-count"].property("text"), "36 товаров")
        self.click("view-mode")
        self.click("sort")
        self.click("sort-2")
        self.click("add-20")
        self.assertEqual(self.shop.total, "2 290 ₽")
        self.click("toggle-search")
        search = self.controls()["search"]
        search.setProperty("text", self.shop.catalog[36]["sku"])
        self.until(lambda: "add-7" not in self.controls())
        self.assertEqual(self.controls()["result-count"].property("text"), "1 товар")
        QTest.qWait(40)
        self.click("add-36")
        self.assertEqual(self.shop.total, "2 600 ₽")
        self.click("toggle-search")
        self.click("filter-4")
        self.assertIn("details-20", self.controls())
        self.assertNotIn("details-36", self.controls())

    def test_compact_cart(self):
        self.window.resize(390, 780)
        QTest.qWait(30)
        self.click("filter-2")
        self.click("add-9")
        self.click("cart")
        self.assertEqual(self.shop.total, "952 ₽")
        self.click("decrease-9")
        self.assertEqual(self.shop.count, 0)


class LiveCatalogTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.db = self.enterContext(closing(open_store(self.database)))

    def test_new_category_and_product_follow_live_edits_and_archive(self):
        self.window.resize(340, 580)
        item = create_product(self.db, sku="ART-42", name="Набор пастели", category="Рисование",
                              price_kopecks=48550, stock=5)
        # Ускоряем очередной опрос без ручного обновления и перехода на другую страницу.
        self.assertTrue(self.shop.poll.isActive())
        self.shop.poll.setInterval(200)
        self.until(lambda: item in self.shop.catalog)
        self.shop.poll.setInterval(3000)
        QTest.qWait(70)
        self.assertEqual(self.controls()[f"placeholder-sku-{item}"].property("text"), "ART-42")
        self.assertEqual(self.shop.categories[-1], "Рисование")
        self.click("more-categories")
        self.click("filter-5")
        self.assertEqual(self.controls()["result-count"].property("text"), "1 товар")
        self.click("toggle-search")
        self.controls()["search"].setProperty("text", "art 42")
        self.click(f"details-{item}")
        self.assertEqual(self.controls()["detail-price"].property("text"), "485,50 ₽")
        update_product(self.db, item, 0, name="Мягкая пастель", category="Рисование",
                       price_kopecks=49000, stock=2)
        self.shop.refresh()
        self.until(lambda: self.controls()["detail-title"].property("text") == "Мягкая пастель")
        self.assertEqual(self.controls()["detail-stock"].property("text"), "В наличии 2 шт.")
        self.assertEqual(self.controls()["detail-price"].property("text"), "490 ₽")
        set_archived(self.db, item, 1, True)
        self.shop.refresh()
        self.until(lambda: "close-detail" not in self.controls())
        self.assertEqual(self.window.property("category"), 0)
        self.assertNotIn(f"details-{item}", self.controls())
        self.assertIn("снят с продажи", self.controls()["tip"].property("text"))
        set_archived(self.db, item, 2, False)
        self.shop.refresh()
        self.until(lambda: f"details-{item}" in self.controls())
        QTest.qWait(50)
        self.click(f"details-{item}")
        self.click(f"detail-add-{item}")
        self.click("detail-cart")
        self.assertEqual(self.shop.total, "490 ₽")

    def test_cart_keeps_available_items_and_reconciles_prices_and_quantity(self):
        self.click("add-7")
        self.click("increase-7")
        self.click("add-8")
        self.click("cart")
        initial = self.shop.request_id
        set_archived(self.db, 8, 0, True)
        update_product(self.db, 7, 0, name="Блокнот", category="Бумага", price_kopecks=31520, stock=1)
        self.shop.refresh()
        self.until(lambda: self.shop.cart == {7: 1})
        self.assertNotEqual(self.shop.request_id, initial)
        self.assertEqual(self.shop.total, "315,20 ₽")
        tip = self.controls()["tip"].property("text")
        for word in ("убраны", "остатка", "Цены"):
            self.assertIn(word, tip)
        self.assertNotIn("cart-detail-8", self.controls())
        self.assertFalse(self.controls()["increase-7"].isEnabled())
        current = self.shop.request_id
        set_archived(self.db, 8, 1, False)
        self.shop.refresh()
        self.until(lambda: 8 in self.shop.catalog)
        self.assertEqual(self.shop.request_id, current)
        self.click("checkout")
        self.until(lambda: self.shop.orders)
        self.assertEqual(self.shop.orders[0]["total"], "315,20 ₽")

    def test_stock_runs_out_before_checkout_and_cart_recovers(self):
        self.click("add-7")
        self.click("cart")
        initial = self.shop.request_id
        self.shop.poll.stop()
        self.db.execute("UPDATE products SET stock = 0 WHERE id = 7")
        self.click("checkout")
        self.until(lambda: not self.shop.cart)
        self.assertNotEqual(self.shop.request_id, initial)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)
        self.assertNotIn("checkout", self.controls())
        self.click("browse-cart")
        self.click("add-8")
        self.assertEqual(self.shop.cart, {8: 1})

    def test_lost_confirmation_keeps_request_even_if_last_unit_was_sold(self):
        self.db.execute("UPDATE products SET stock = 1 WHERE id = 7")
        self.click("add-7")
        self.click("cart")
        self.until(lambda: self.shop.catalog[7]["stock"] == 1)
        original = self.shop.request_id
        reply = _Handler._reply

        def drop_confirmation(handler, status, data):
            if handler.path == "/orders" and handler.command == "POST":
                handler.close_connection = True
                return
            reply(handler, status, data)

        with patch.object(_Handler, "_reply", drop_confirmation):
            self.click("checkout")
            self.until(lambda: self.shop.unconfirmed)
        self.shop.refresh()
        self.until(lambda: self.shop.catalog[7]["stock"] == 0)
        self.assertEqual(self.shop.cart, {7: 1})
        self.assertEqual(self.shop.request_id, original)
        self.assertIn("Повторить", self.controls()["checkout"].property("text"))
        self.click("checkout")
        self.until(lambda: self.shop.orders)
        self.assertFalse(self.shop.unconfirmed)
        self.assertFalse(self.shop.cart)
        self.assertEqual(len(self.shop.orders), 1)
        self.assertEqual(self.db.execute("SELECT request_id FROM orders").fetchone()[0], original)


class OrderStatusTests(WindowTestCase):
    def check_packing(self, total):
        self.until(lambda: self.shop.orders)
        order, = self.shop.orders
        self.assertEqual(order["total"], total)
        self.assertFalse(order["packed"])
        indicator = f"order-packed-{order['id']}"
        self.assertFalse(self.controls()[indicator].property("reached"))

        with closing(open_store(self.database)) as db:
            received = get_order(db, STAFF, order["id"])
            self.assertEqual(received.status, "new")
            packed = pack_order(db, STAFF, received.id)
            self.assertEqual(packed.items, received.items)
            self.assertEqual(packed.status, "packed")

        # Окно покупателя узнаёт о сборке при очередном опросе службы заказов.
        self.assertTrue(self.shop.poll.isActive())
        self.shop.poll.setInterval(200)
        self.until(lambda: self.shop.orders[0]["packed"])
        self.assertEqual(self.shop.orders, [order | {"packed": True}])
        self.assertTrue(self.controls()[indicator].property("reached"))
        self.assertNotIn(f"pack-{order['id']}", self.controls())
        return packed

    def test_featured_price_survives_checkout_and_packing(self):
        self.click("page-6")
        self.click("feature-sale")
        self.assertEqual(self.controls()["result-count"].property("text"), "4 товара")
        self.click("details-9")
        self.assertEqual(self.controls()["detail-price"].property("text"), "952 ₽")
        self.click("detail-add-9")
        self.click("detail-cart")
        self.assertEqual(self.shop.total, "952 ₽")
        self.click("checkout")
        packed = self.check_packing("952 ₽")
        self.assertEqual(packed.total_kopecks, 95_200)

    def test_buyer_sees_packing_of_order_with_two_items(self):
        self.click("add-7")
        self.click("increase-7")
        self.click("add-8")
        self.click("cart")
        self.click("checkout")
        packed = self.check_packing("2 130 ₽")
        self.assertEqual(packed.total_kopecks, 213_000)
        self.assertEqual({i.product_id: i.quantity for i in packed.items}, {7: 2, 8: 1})
