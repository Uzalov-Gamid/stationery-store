"""Проверки данных витрины без загрузки фотографий и запуска сервера."""

import json
import unittest
from urllib.parse import parse_qs, urlsplit

from store import ART_SUPPLY_SKUS, ROOT


def read_data(filename):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{filename}: повторяется ключ {key!r}")
            result[key] = value
        return result

    text = (ROOT / filename).read_text(encoding="utf-8")
    return json.loads(text, object_pairs_hook=unique_keys)


class StorefrontDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = read_data("catalog.json")
        cls.skus = {product["sku"] for product in cls.catalog}
        cls.features = read_data("features.json")

    def check_photo(self, url):
        self.assertIsInstance(url, str)
        self.assertNotRegex(url, r"\s")
        parts = urlsplit(url)
        self.assertEqual((parts.scheme, parts.netloc), ("https", "cdn.shopify.com"))
        self.assertRegex(parts.path, r"^/s/files/.+\.(jpg|jpeg|png|webp)$")
        self.assertEqual(parse_qs(parts.query, keep_blank_values=True).get("width"), ["900"])
        self.assertFalse(parts.fragment)
        return parts.path

    def test_details_cover_every_catalog_sku(self):
        self.assertEqual(len(self.catalog), 36)
        self.assertEqual(len(self.skus), len(self.catalog))
        details = read_data("details.json")
        self.assertIsInstance(details, dict)
        self.assertEqual(set(details), self.skus)
        for sku, rows in details.items():
            with self.subTest(sku=sku):
                self.assertIsInstance(rows, list)
                self.assertGreaterEqual(len(rows), 3)
                labels = set()
                for row in rows:
                    self.assertIsInstance(row, list)
                    self.assertEqual(len(row), 2)
                    for field in row:
                        self.assertIsInstance(field, str)
                        self.assertTrue(field.strip())
                    label = row[0].strip().casefold()
                    self.assertNotIn(label, labels)
                    labels.add(label)

    def test_features_reference_unique_products(self):
        self.assertIsInstance(self.features, list)
        keys = set()
        photos = set()
        for feature in self.features:
            sku = feature["sku"]
            with self.subTest(sku=sku):
                self.assertRegex(sku, r"^feature-[a-z0-9-]+$")
                self.assertNotIn(sku, self.skus | keys)
                keys.add(sku)
                self.assertTrue(feature["title"].strip())
                self.assertRegex(feature["source"], r"^https://www\.muji\.us/products/[\w-]+$")
                photo = self.check_photo(feature["image"])
                self.assertNotIn(photo, photos)
                photos.add(photo)
                if sku != "feature-sale":
                    members = feature["skus"]
                    self.assertIsInstance(members, list)
                    self.assertTrue(members)
                    self.assertEqual(len(members), len(set(members)))
                    self.assertLessEqual(set(members), self.skus)

    def test_sale_products_are_defined_by_store(self):
        sales = [f for f in self.features if f["sku"] == "feature-sale"]
        self.assertEqual(len(sales), 1)
        self.assertEqual(sales[0]["skus"], [])
        self.assertTrue(ART_SUPPLY_SKUS)
        self.assertLessEqual(ART_SUPPLY_SKUS, self.skus)

    def test_gallery_has_only_additional_product_views(self):
        gallery = read_data("gallery.json")
        self.assertIsInstance(gallery, dict)
        self.assertTrue(gallery)
        primary = {p["sku"]: urlsplit(p["image"]).path for p in self.catalog if p["image"]}
        self.assertLessEqual(set(gallery), set(primary))
        # Размер и версия в строке запроса не превращают фото в новый ракурс.
        used = set(primary.values())
        for sku, images in gallery.items():
            with self.subTest(sku=sku):
                self.assertIsInstance(images, list)
                self.assertIn(len(images), range(1, 4))
                for url in images:
                    path = self.check_photo(url)
                    self.assertNotIn(path, used)
                    used.add(path)
