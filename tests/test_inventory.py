"""Панель товаров и заказы работают с разными соединениями одной временной БД."""

import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from inventory import create_product, management_products, set_archived, update_product
from store import (
    OrderError, ProductNotFound, _install_accounts, _install_base, _install_reviews,
    _upgrade_catalog, get_order, list_my_reviews, list_products, list_reviews, open_store,
    place_order, save_review,
)


FIELDS = dict(name="Блокнот А5", brand="Бумага", category="Блокноты",
              description="В клетку", price_kopecks=10001, stock=7)


class InventoryMigrationTests(unittest.TestCase):
    def test_v4_preserves_accounts_reviews_orders_and_local_stock(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            _install_base(db)
            _upgrade_catalog(db)
            _install_reviews(db)
            _install_accounts(db)
            db.execute("PRAGMA user_version = 4")
            db.execute("INSERT INTO users VALUES (3, 'Покупатель Б', 'buyer')")
            db.execute("INSERT INTO accounts VALUES (3, 'buyer@example.org', "
                       "zeroblob(16), zeroblob(32))")
            db.execute("UPDATE products SET name = 'Блокнот', stock = 12 WHERE id = 1")
            receipt = place_order(db, 3, {1: 2}, "prior")
            db.execute("INSERT INTO reviews (product_id, buyer_id, rating, text) VALUES (1, 3, 4, ?)",
                       ("Подходит для заметок.",))
            reviews = [dict(db.execute("SELECT rating, text, created_at FROM reviews").fetchone(),
                            mine=True)]
            before = [dict(p) for p in db.execute("SELECT * FROM products ORDER BY id")]

        with closing(open_store(path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            after = [dict(p) for p in db.execute("SELECT * FROM products ORDER BY id")]
            self.assertEqual(after, [dict(p, archived=0, revision=0) for p in before])
            self.assertEqual(db.execute("SELECT user_id FROM accounts").fetchone()[0], 3)
            self.assertEqual(get_order(db, 3, receipt.id), receipt)
            self.assertEqual(list_reviews(db, 3, 1), reviews)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE products SET archived = 2 WHERE id = 1")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE products SET revision = -1 WHERE id = 1")
            set_archived(db, 1, 0, True)

        with closing(open_store(path)) as db:
            self.assertEqual(db.total_changes, 0)
            product = management_products(db)[0]
            self.assertEqual((product["archived"], product["revision"], product["stock"]),
                             (1, 1, 10))
            self.assertEqual(place_order(db, 3, {1: 2}, "prior"), receipt)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"
        self.panel = self.enterContext(closing(open_store(self.path)))
        self.shop = self.enterContext(closing(open_store(self.path)))

    def product(self, product_id):
        return next(p for p in management_products(self.panel) if p["id"] == product_id)

    def test_create_and_update_show_in_shop_without_internal_fields(self):
        product_id = create_product(self.panel, sku="New_A5-1", **FIELDS)
        expected = dict(FIELDS, id=product_id, sku="New_A5-1")
        self.assertEqual(list_products(self.shop)[-1], expected)
        self.assertEqual(self.product(product_id),
                         dict(expected, archived=0, revision=0, selling_kopecks=10001))
        update_product(self.panel, product_id, 0, **dict(FIELDS, stock=0, price_kopecks=0))
        self.assertEqual(list_products(self.shop)[-1], dict(expected, stock=0, price_kopecks=0))
        self.assertEqual(self.product(product_id)["revision"], 1)

    def test_discount_uses_updated_base_price_and_keeps_old_receipt(self):
        item = next(p for p in management_products(self.panel)
                    if p["selling_kopecks"] < p["price_kopecks"])
        key = item["id"]
        receipt = place_order(self.shop, 1, {key: 1}, "before")
        self.assertEqual(receipt.total_kopecks, item["selling_kopecks"])
        update_product(self.panel, key, self.product(key)["revision"], **FIELDS)
        product = self.product(key)
        self.assertEqual((product["price_kopecks"], product["selling_kopecks"]), (10001, 8001))
        with self.assertRaisesRegex(OrderError, "Цена"):
            place_order(self.shop, 1, {key: 1}, "after",
                        expected_prices={key: item["selling_kopecks"]})
        order = place_order(self.shop, 1, {key: 1}, "after", expected_prices={key: 8001})
        self.assertEqual(order.total_kopecks, 8001)
        self.assertEqual(get_order(self.shop, 1, receipt.id), receipt)

    def test_purchase_and_other_edits_invalidate_open_form(self):
        original = self.product(1)
        place_order(self.shop, 1, {1: 2}, "sale")
        with self.assertRaisesRegex(OrderError, "остаток"):
            update_product(self.panel, 1, original["revision"], **FIELDS)
        self.assertEqual(self.product(1), dict(original, stock=original["stock"] - 2, revision=1))
        update_product(self.panel, 1, 1, **FIELDS)
        with self.assertRaises(OrderError):
            set_archived(self.panel, 1, 1, True)
        set_archived(self.panel, 1, 2, True)
        with self.assertRaises(OrderError):
            update_product(self.panel, 1, 2, **FIELDS)
        self.assertEqual(self.product(1)["revision"], 3)

    def test_archive_hides_reviews_blocks_new_sale_and_preserves_history(self):
        receipt = place_order(self.shop, 1, {2: 1}, "original")
        reviews = save_review(self.shop, 1, 2, 5, "Хорошая ручка.")
        mine = list_my_reviews(self.shop, 1)
        set_archived(self.panel, 2, 1, True)
        self.assertNotIn(2, {p["id"] for p in list_products(self.shop)})
        self.assertEqual(list_my_reviews(self.shop, 1), [])
        with self.assertRaises(ProductNotFound):
            list_reviews(self.shop, 1, 2)
        with self.assertRaises(ProductNotFound):
            save_review(self.shop, 1, 2, 1, "Другой текст.")
        with self.assertRaises(OrderError):
            create_product(self.panel, sku=self.product(2)["sku"].lower(), **FIELDS)
        before = management_products(self.panel)
        with self.assertRaisesRegex(OrderError, "не продаётся"):
            place_order(self.shop, 1, {1: 1, 2: 1}, "new")
        self.assertEqual(place_order(self.shop, 1, {2: 1}, "original"), receipt)
        self.assertEqual(get_order(self.shop, 2, receipt.id), receipt)
        self.assertEqual(management_products(self.panel), before)
        self.assertEqual(self.shop.execute("SELECT count(*) FROM orders").fetchone()[0], 1)

        set_archived(self.panel, 2, 2, False)
        self.assertIn(2, {p["id"] for p in list_products(self.shop)})
        self.assertEqual(list_reviews(self.shop, 1, 2), reviews)
        self.assertEqual(list_my_reviews(self.shop, 1), mine)
        self.assertNotEqual(place_order(self.shop, 1, {1: 1, 2: 1}, "new").id, receipt.id)

    def test_concurrent_duplicate_skus_create_one_card(self):
        def create(sku):
            with closing(open_store(self.path)) as db:
                try:
                    return create_product(db, sku=sku, **FIELDS)
                except OrderError:
                    return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, ("A_123", "a_123")))
        self.assertEqual(results.count(None), 1)
        self.assertEqual(len([p for p in management_products(self.panel)
                              if p["sku"].lower() == "a_123"]), 1)

    def test_field_limits_and_invalid_inputs(self):
        create_product(self.panel, sku="A", name="А", category="Б", price_kopecks=0, stock=0)
        create_product(self.panel, sku="z" * 40, name="А" * 160, category="Б" * 80,
                       brand="В" * 80, description="Г" * 3000,
                       price_kopecks=999_999_999, stock=999_999)
        before = management_products(self.panel)
        invalid = {
            "sku": ("", "a", "nb-48", "Папка", "A B", "a/b", "b" * 41, None),
            "name": (" ", "a" * 161, None),
            "category": ("", "b" * 81),
            "brand": ("c" * 81, 5),
            "description": ("d" * 3001, "\0"),
            "price_kopecks": (-1, 1.5, True, 1_000_000_000),
            "stock": (-1, 1.5, False, 1_000_000),
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(OrderError):
                    params = dict(FIELDS, sku="NEW")
                    params[field] = value
                    create_product(self.panel, **params)
        for args in ((True, 0, True), (999, 0, True), (1, False, True), (1, 0, 1)):
            with self.subTest(args=args), self.assertRaises(OrderError):
                set_archived(self.panel, *args)
        self.assertEqual(management_products(self.panel), before)
