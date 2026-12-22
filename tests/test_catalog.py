"""Проверки установки и обновления на временных базах магазина."""

import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from store import (
    ROOT, OrderError, _install_reviews, _upgrade_catalog, get_order, open_store, place_order,
)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "shop.db"

    def legacy_store(self):
        db = sqlite3.connect(self.path, isolation_level=None)
        db.row_factory = sqlite3.Row
        for file in ("schema.sql", "demo.sql"):
            db.executescript((ROOT / file).read_text(encoding="utf-8"))
        return db

    def test_catalog_has_individual_products_and_sources(self):
        rows = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(len({p["name"] for p in rows}), 36)
        new_items = [p for p in rows if p["id"] > 6]
        self.assertEqual(len({p["source"] for p in new_items}), 30)
        self.assertEqual(len({p["image"] for p in new_items}), 30)
        for p in new_items:
            self.assertTrue(p["source"].startswith("https://www.muji.us/products/"))
            self.assertTrue(p["image"].startswith("https://cdn.shopify.com/"))
            self.assertTrue(p["sku"].isdigit())
            self.assertGreater(p["price_kopecks"], 0)

    def test_existing_order_prices_and_stock_survive_upgrade_and_restart(self):
        with closing(self.legacy_store()) as db:
            receipt = place_order(db, 1, {1: 2}, "old")
            db.execute("UPDATE products SET price_kopecks = 7300 WHERE id = 1")
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 36)
            product = db.execute("SELECT * FROM products WHERE id = 1").fetchone()
            self.assertEqual((product["stock"], product["price_kopecks"]), (22, 7300))
            self.assertTrue(product["category"])
            self.assertEqual(get_order(db, 1, receipt.id), receipt)
            db.execute("UPDATE products SET stock = 0, price_kopecks = 100 WHERE id = 7")
        with closing(open_store(self.path)) as db:
            self.assertEqual(db.total_changes, 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 36)
            fields = db.execute("SELECT stock, price_kopecks FROM products WHERE id = 7")
            self.assertEqual(tuple(fields.fetchone()), (0, 100))
            self.assertEqual(get_order(db, 1, receipt.id), receipt)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v2_and_v3_correct_only_original_descriptions(self):
        old = {
            "4550344314241": "Квадратная подставка из прозрачного акрила для карандашей, "
                             "маркеров и ручек.",
            "4550182207873": "Диспенсер со сменной клеевой лентой шириной 8 мм. "
                             "Запасная кассета продаётся отдельно.",
        }
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        current = {p["sku"]: p["description"] for p in catalog}
        for version in (2, 3):
            for custom in old:
                with self.subTest(version=version, custom=custom):
                    self.path = self.path.with_name(f"v{version}-{custom}.db")
                    with closing(self.legacy_store()) as db:
                        _upgrade_catalog(db)
                        if version == 3:
                            _install_reviews(db)
                        db.execute(f"PRAGMA user_version = {version}")
                        db.executemany(
                            "UPDATE products SET description = ?, price_kopecks = 7500, stock = 4 "
                            "WHERE sku = ?",
                            [(text, sku) for sku, text in old.items()],
                        )
                        db.execute("UPDATE products SET description = ? WHERE sku = ?",
                                   (old[custom] + " Моя пометка.", custom))
                        db.execute("UPDATE products SET description = ? WHERE id = 1", (old[custom],))
                        expected = {
                            p["sku"]: dict(p, archived=0, revision=0)
                            for p in db.execute("SELECT * FROM products")
                        }
                        for sku in old.keys() - {custom}:
                            expected[sku]["description"] = current[sku]
                    with closing(open_store(self.path)) as db:
                        rows = {p["sku"]: dict(p) for p in db.execute("SELECT * FROM products")}
                        self.assertEqual(rows, expected)

    def test_conflicting_local_id_and_sku_preserve_local_content(self):
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        by_id = {p["id"]: p for p in catalog}
        with closing(self.legacy_store()) as db:
            db.execute("INSERT INTO products VALUES (7, 'LOCAL', 'Папка А4', 1000, 5)")
            db.execute("INSERT INTO products VALUES (42, ?, 'Локальное имя', 900, 8)",
                       (by_id[8]["sku"],))
            receipt = place_order(db, 1, {7: 1, 42: 2}, "local")
        with closing(open_store(self.path)) as db:
            rows = {r["sku"]: r for r in db.execute("SELECT * FROM products")}
            self.assertEqual(len(rows), 37)
            self.assertNotEqual(rows[by_id[7]["sku"]]["id"], 7)
            local = rows["LOCAL"]
            self.assertEqual((local["id"], local["name"], local["stock"]), (7, "Папка А4", 4))
            local = rows[by_id[8]["sku"]]
            self.assertEqual((local["id"], local["name"], local["price_kopecks"], local["stock"]),
                             (42, "Локальное имя", 900, 6))
            self.assertEqual(get_order(db, 1, receipt.id), receipt)

    def test_invalid_catalog_rolls_back_table_changes(self):
        with closing(self.legacy_store()) as db:
            receipt = place_order(db, 1, {2: 1}, "before")
        with patch("store.ROOT", self.path.parent):
            (self.path.parent / "catalog.json").write_text("[]", encoding="utf-8")
            with self.assertRaises(OrderError):
                open_store(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
            fields = [r["name"] for r in db.execute("PRAGMA table_info(products)")]
            self.assertEqual(fields, ["id", "sku", "name", "price_kopecks", "stock"])
            self.assertEqual(get_order(db, 1, receipt.id), receipt)
        with closing(open_store(self.path)) as db:
            self.assertEqual(get_order(db, 1, receipt.id), receipt)

    def test_concurrent_first_open_seeds_once(self):
        def read_catalog():
            with closing(open_store(self.path)) as db:
                return [dict(r) for r in db.execute("SELECT * FROM products ORDER BY id")]

        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        fields = ("id", "sku", "name", "price_kopecks", "stock", "brand", "category", "description")
        expected = [
            {k: p[k] for k in fields} | {"archived": 0, "revision": 0}
            for p in sorted(catalog, key=lambda p: p["id"])
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(read_catalog) for _ in range(2)]
            for job in jobs:
                self.assertEqual(job.result(), expected)
