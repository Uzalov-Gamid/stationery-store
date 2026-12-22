"""Проверки общего каталога данных при обычном запуске и демонстрации."""

import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main import main
from storage import data_folder


class SharedFolderTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("storage._data_root", return_value=self.root))

    def test_import_only_once_including_parallel_start_and_profiles(self):
        old = self.root / "StationeryStore"
        old.mkdir()
        database = old / "store.sqlite3"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=4")
            db.execute("CREATE TABLE products (name TEXT)")
            db.execute("INSERT INTO products VALUES ('Блокнот')")
        original = database.read_bytes()
        (old / "customer.json").write_text('{"displayName":"Анна"}', encoding="utf-8")
        (old / "customer-3.json").write_text('{"favorites":[1]}', encoding="utf-8")
        (old / "customer-test.json").write_text("{}", encoding="utf-8")

        with ThreadPoolExecutor(max_workers=2) as pool:
            folders = list(pool.map(lambda _: data_folder(), range(2)))
        new = self.root / "StationeryStoreV5"
        self.assertEqual(folders, [new, new])
        self.assertEqual({p.name for p in new.iterdir()},
                         {"store.sqlite3", "customer.json", "customer-3.json"})
        self.assertEqual((new / "customer-3.json").read_bytes(), (old / "customer-3.json").read_bytes())
        with closing(sqlite3.connect(new / database.name)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 4)
            self.assertEqual(db.execute("SELECT name FROM products").fetchone()[0], "Блокнот")
            db.execute("UPDATE products SET name='Тетрадь'")
        (new / "customer.json").write_text("{}", encoding="utf-8")
        with closing(sqlite3.connect(data_folder() / database.name)) as db:
            self.assertEqual(db.execute("SELECT name FROM products").fetchone()[0], "Тетрадь")
        self.assertEqual((new / "customer.json").read_text(encoding="utf-8"), "{}")
        self.assertEqual(database.read_bytes(), original)
        self.assertEqual((old / "customer.json").read_text(encoding="utf-8"), '{"displayName":"Анна"}')

    def test_shared_demo_keeps_database_and_uses_in_memory_profile(self):
        for extra in ([], ["--pair"]):
            args = ["main.py", "--demo", "--data-dir", str(self.root), *extra]
            with (self.subTest(args=extra), patch("sys.argv", args),
                  patch("main.QGuiApplication"), patch("main.QQuickStyle"),
                  patch("main.QStandardPaths") as paths, patch("main.data_folder") as persistent,
                  patch("main.open_window", return_value=(object(), object())) as window,
                  patch("main.close_window") as close):
                paths.writableLocation.return_value = str(self.root)
                main()
                persistent.assert_not_called()
                window.assert_called_once()
                self.assertEqual(window.call_args.args[2:], (None, self.root / "catalog"))
                close.assert_called_once_with(*window.return_value)
        database = self.root / "store.sqlite3"
        self.assertTrue(database.is_file())
        with closing(sqlite3.connect(database)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 36)
        self.assertFalse((self.root / "customer.json").exists())
