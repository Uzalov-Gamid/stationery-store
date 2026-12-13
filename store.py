"""Хранение каталога и заказов. Денежные суммы выражены в копейках."""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent


class OrderError(ValueError):
    """Понятная покупателю или сотруднику причина отказа."""


@dataclass(frozen=True)
class OrderItem:
    product_id: int
    product_name: str
    quantity: int
    unit_price_kopecks: int


@dataclass(frozen=True)
class Order:
    id: int
    buyer_id: int
    created_at: str
    status: str
    items: tuple[OrderItem, ...]

    @property
    def total_kopecks(self) -> int:
        return sum(item.quantity * item.unit_price_kopecks for item in self.items)


def _install_base(db: sqlite3.Connection):
    # Скрипты v1 можно запускать отдельно. Здесь их оборачивает общая
    # транзакция, поэтому выполняем только команды внутри BEGIN и COMMIT.
    for file in ("schema.sql", "demo.sql"):
        script = (ROOT / file).read_text(encoding="utf-8")
        statement = ""
        for line in script.splitlines(keepends=True):
            statement += line
            if sqlite3.complete_statement(statement):
                if statement.strip().upper() not in {"BEGIN IMMEDIATE;", "COMMIT;"}:
                    db.execute(statement)
                statement = ""
        if statement.strip():
            raise OrderError("Не удалось создать таблицы магазина.")


def _catalog():
    try:
        products = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        if (not isinstance(products, list) or len(products) != 36
                or any(not isinstance(p, dict) or type(p["id"]) is not int for p in products)
                or {p["id"] for p in products} != set(range(1, 37))
                or len({p["sku"] for p in products}) != len(products)):
            raise ValueError
        for item in products:
            for field in ("sku", "name", "category", "description"):
                if not isinstance(item[field], str) or not item[field].strip():
                    raise ValueError
            if not isinstance(item["brand"], str):
                raise ValueError
            for field in ("price_kopecks", "stock"):
                if type(item[field]) is not int or not 0 <= item[field] < 2**63:
                    raise ValueError
        return products
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise OrderError("Не удалось загрузить каталог из catalog.json.") from exc


def _upgrade_store(db: sqlite3.Connection):
    with db:
        db.execute("BEGIN IMMEDIATE")
        # Пока ожидали освобождения базы, другой клиент мог закончить обновление.
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 2:
            return
        if version not in (0, 1):
            raise OrderError("Версия базы магазина не поддерживается.")
        if version == 0:
            _install_base(db)

        for column in ("brand", "category", "description"):
            db.execute(f"ALTER TABLE products ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

        # Сначала занимаем свободные ID из каталога. Если ID уже использован
        # другим товаром, SQLite выделит свободный. Связи заказов сохраняются.
        taken = {row[0] for row in db.execute("SELECT id FROM products")}
        for item in sorted(_catalog(), key=lambda p: p["id"] in taken):
            if item["id"] in taken:
                item = item | {"id": None}
            db.execute(
                """INSERT INTO products
                   (id, sku, name, price_kopecks, stock, brand, category, description)
                   VALUES (:id, :sku, :name, :price_kopecks, :stock, :brand, :category, :description)
                   ON CONFLICT(sku) DO UPDATE SET
                   brand = excluded.brand, category = excluded.category,
                   description = excluded.description""", item
            )
        db.execute("PRAGMA user_version = 2")


def open_store(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        if db.execute("PRAGMA user_version").fetchone()[0] != 2:
            _upgrade_store(db)
        return db
    except Exception:
        db.close()
        raise


def _role(db: sqlite3.Connection, user_id: int) -> str:
    if type(user_id) is int:
        user = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user:
            return user["role"]
    raise OrderError("Пользователь не найден.")


def get_order(db: sqlite3.Connection, user_id: int, order_id: int) -> Order:
    role = _role(db, user_id)
    row = db.execute(
        "SELECT id, buyer_id, created_at, status FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if not row or (role != "staff" and row["buyer_id"] != user_id):
        raise OrderError("Заказ не найден.")
    lines = db.execute(
        """SELECT product_id, product_name, quantity, unit_price_kopecks
           FROM order_items WHERE order_id = ? ORDER BY product_id""", (order_id,)
    )
    return Order(**row, items=tuple(OrderItem(**line) for line in lines))


def _reserve(db: sqlite3.Connection, order_id: int, product_id: int, quantity: int,
             expected_price: int | None):
    product = db.execute(
        "SELECT name, price_kopecks, stock FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    if product is None:
        raise OrderError("Один из товаров больше не продаётся.")
    if expected_price is not None and product["price_kopecks"] != expected_price:
        raise OrderError(f"Цена товара «{product['name']}» изменилась. Обновите корзину.")
    changed = db.execute(
        "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
        (quantity, product_id, quantity),
    )
    if changed.rowcount != 1:
        raise OrderError(f"«{product['name']}» в наличии только {product['stock']} шт.")
    db.execute(
        """INSERT INTO order_items
           (order_id, product_id, product_name, quantity, unit_price_kopecks)
           VALUES (?, ?, ?, ?, ?)""",
        (order_id, product_id, product["name"], quantity, product["price_kopecks"]),
    )


def place_order(db: sqlite3.Connection, buyer_id: int, items: dict[int, int],
                request_id: str, *, expected_prices: dict[int, int] | None = None) -> Order:
    if not isinstance(request_id, str) or not request_id.strip():
        raise OrderError("Не задан идентификатор запроса.")
    if not isinstance(items, dict) or not items:
        raise OrderError("Добавьте товары в корзину.")
    if expected_prices is not None and (
        not isinstance(expected_prices, dict)
        or expected_prices.keys() != items.keys()
        or any(type(price) is not int or price < 0 for price in expected_prices.values())
    ):
        raise OrderError("Проверьте цены всех товаров в корзине.")
    for product_id, quantity in items.items():
        if type(product_id) is not int or not 0 < product_id < 2**63:
            raise OrderError("Неверный код товара.")
        if type(quantity) is not int or not 0 < quantity < 2**63:
            raise OrderError("Введите целое количество больше нуля.")

    # Все списания и запись заказа фиксируются вместе при выходе из with.
    with db:
        db.execute("BEGIN IMMEDIATE")
        if _role(db, buyer_id) != "buyer":
            raise OrderError("Оформить заказ может только покупатель.")
        previous = db.execute(
            "SELECT id FROM orders WHERE buyer_id = ? AND request_id = ?",
            (buyer_id, request_id),
        ).fetchone()
        if previous:
            order = get_order(db, buyer_id, previous["id"])
            if {item.product_id: item.quantity for item in order.items} != items:
                raise OrderError("Состав заказа изменился. Подтвердите новый заказ.")
            return order

        cursor = db.execute(
            "INSERT INTO orders (buyer_id, request_id) VALUES (?, ?)",
            (buyer_id, request_id),
        )
        for product_id, quantity in items.items():
            price = expected_prices[product_id] if expected_prices is not None else None
            _reserve(db, cursor.lastrowid, product_id, quantity, price)
        return get_order(db, buyer_id, cursor.lastrowid)


def pack_order(db: sqlite3.Connection, user_id: int, order_id: int) -> Order:
    with db:
        db.execute("BEGIN IMMEDIATE")
        if _role(db, user_id) != "staff":
            raise OrderError("Только сотрудник может подтвердить сборку.")
        db.execute("UPDATE orders SET status = 'packed' WHERE id = ?", (order_id,))
        return get_order(db, user_id, order_id)
