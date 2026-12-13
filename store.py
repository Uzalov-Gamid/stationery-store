"""Хранение каталога и заказов. Денежные суммы выражены в копейках."""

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


def open_store(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            for file in ("schema.sql", "demo.sql"):
                db.executescript((ROOT / file).read_text(encoding="utf-8"))
        elif version != 1:
            raise OrderError("Версия базы магазина не поддерживается.")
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
