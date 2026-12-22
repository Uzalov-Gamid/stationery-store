"""Хранение каталога, отзывов и заказов. Денежные суммы выражены в копейках."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent
SCHEMA_VERSION = 6
ART_SUPPLY_SKUS = frozenset({
    "4547315355471",  # Цветные карандаши
    "4550182110982",  # Скетчбук F4
    "4550344302163",  # Механический карандаш
    "4550002555771",  # Бумага для оригами
})


class OrderError(ValueError):
    """Понятная покупателю или сотруднику причина отказа."""


class ProductNotFound(OrderError):
    """Товар для отзыва отсутствует в каталоге."""


class InvalidReview(OrderError):
    """Оценка или текст отзыва не прошли проверку."""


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


def _upgrade_catalog(db: sqlite3.Connection):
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


def _install_reviews(db: sqlite3.Connection):
    db.execute(
        """CREATE TABLE reviews (
            product_id INTEGER NOT NULL REFERENCES products(id),
            buyer_id INTEGER NOT NULL REFERENCES users(id),
            rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
            text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 700),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (product_id, buyer_id)
        ) STRICT"""
    )


def _install_accounts(db: sqlite3.Connection):
    db.execute(
        """CREATE TABLE accounts (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) CHECK (user_id > 2),
            email TEXT NOT NULL UNIQUE,
            salt BLOB NOT NULL CHECK (length(salt) = 16),
            password_hash BLOB NOT NULL CHECK (length(password_hash) = 32)
        ) STRICT"""
    )


def _install_inventory(db: sqlite3.Connection):
    db.execute(
        """ALTER TABLE products ADD COLUMN archived INTEGER NOT NULL
           DEFAULT 0 CHECK (archived IN (0, 1))"""
    )
    db.execute(
        """ALTER TABLE products ADD COLUMN revision INTEGER NOT NULL
           DEFAULT 0 CHECK (revision >= 0)"""
    )
    # Покупка и правка в панели одинаково делают открытую форму устаревшей.
    # Само изменение revision не запускает этот триггер повторно.
    db.execute(
        """CREATE TRIGGER product_revision
           AFTER UPDATE OF sku, name, brand, category, description, price_kopecks, stock, archived
           ON products
           BEGIN
               UPDATE products SET revision = OLD.revision + 1 WHERE id = NEW.id;
           END"""
    )


def _install_moderation(db: sqlite3.Connection):
    db.execute("""ALTER TABLE accounts ADD COLUMN blocked INTEGER NOT NULL
                  DEFAULT 0 CHECK (blocked IN (0, 1))""")
    db.execute("""ALTER TABLE accounts ADD COLUMN session_version INTEGER NOT NULL
                  DEFAULT 0 CHECK (session_version >= 0)""")
    db.execute("""ALTER TABLE reviews ADD COLUMN hidden INTEGER NOT NULL
                  DEFAULT 0 CHECK (hidden IN (0, 1))""")
    db.execute("""ALTER TABLE reviews ADD COLUMN revision INTEGER NOT NULL
                  DEFAULT 0 CHECK (revision >= 0)""")


def _upgrade_store(db: sqlite3.Connection):
    with db:
        db.execute("BEGIN IMMEDIATE")
        # Пока ожидали освобождения базы, другой клиент мог закончить обновление.
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version not in (0, 1, 2, 3, 4, 5):
            raise OrderError("Версия базы магазина не поддерживается.")
        if version == 0:
            _install_base(db)

        if version < 2:
            _upgrade_catalog(db)
        elif version in (2, 3):
            # Меняем только прежние описания из поставки. Ручные правки сохраняем.
            db.executemany(
                "UPDATE products SET description = ? WHERE sku = ? AND description = ?",
                [
                    ("Подставка из прозрачного акрила для карандашей, маркеров и ручек.",
                     "4550344314241",
                     "Квадратная подставка из прозрачного акрила для карандашей, маркеров и ручек."),
                    ("Диспенсер со сменной клеевой лентой. Запасная кассета продаётся отдельно.",
                     "4550182207873",
                     "Диспенсер со сменной клеевой лентой шириной 8 мм. "
                     "Запасная кассета продаётся отдельно."),
                ],
            )

        if version < 3:
            _install_reviews(db)

        if version < 4:
            _install_accounts(db)

        if version < 5:
            _install_inventory(db)

        if version < 6:
            _install_moderation(db)

        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def open_store(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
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


@contextmanager
def _write(db: sqlite3.Connection):
    # Для запроса из приложения проверка сеанса уже открыла транзакцию.
    if db.in_transaction:
        yield
    else:
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield


def set_customer_blocked(db: sqlite3.Connection, user_id: int, blocked: bool):
    """При блокировке отозвать все ранее выданные сеансы этого покупателя."""
    if type(user_id) is not int or not 2 < user_id < 2**63 or type(blocked) is not bool:
        raise OrderError("Укажите зарегистрированного покупателя.")
    with _write(db):
        changed = db.execute(
            """UPDATE accounts SET blocked = ?,
                   session_version = session_version + CASE WHEN blocked = 0 AND ? THEN 1 ELSE 0 END
               WHERE user_id = ? AND user_id IN (SELECT id FROM users WHERE role = 'buyer')""",
            (blocked, blocked, user_id),
        )
        if not changed.rowcount:
            raise OrderError("Аккаунт покупателя не найден.")


def set_review_hidden(db: sqlite3.Connection, product_id: int, buyer_id: int,
                      revision: int, hidden: bool):
    """Скрыть или вернуть именно ту редакцию, которую прочитал администратор."""
    if (any(type(n) is not int or not 0 < n < 2**63 for n in (product_id, buyer_id))
            or type(revision) is not int or not 0 <= revision < 2**63 or type(hidden) is not bool):
        raise OrderError("Обновите список отзывов.")
    with _write(db):
        changed = db.execute(
            """UPDATE reviews SET hidden = ?, revision = revision + 1
               WHERE product_id = ? AND buyer_id = ? AND revision = ? AND hidden <> ?""",
            (hidden, product_id, buyer_id, revision, hidden),
        )
        if not changed.rowcount:
            raise OrderError("Отзыв изменился или больше недоступен. Обновите список.")


def _selling_price(sku: str, regular_kopecks: int) -> int:
    if sku in ART_SUPPLY_SKUS:
        # Скидка 20% с округлением цены одной штуки до ближайшей копейки.
        return (regular_kopecks * 80 + 50) // 100
    return regular_kopecks


def list_products(db: sqlite3.Connection) -> list[dict]:
    products = []
    for row in db.execute(
        """SELECT id, sku, name, price_kopecks, stock, brand, category, description
           FROM products WHERE archived = 0 ORDER BY id"""
    ):
        product = dict(row)
        price = _selling_price(row["sku"], row["price_kopecks"])
        if price < row["price_kopecks"]:
            product["regular_kopecks"] = row["price_kopecks"]
            product["price_kopecks"] = price
        products.append(product)
    return products


def _active_product(db: sqlite3.Connection, product_id: int) -> sqlite3.Row | None:
    row = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    # В базах до версии 5 все товары активны.
    if row and "archived" in row.keys() and row["archived"]:
        return None
    return row


def _check_review_access(db: sqlite3.Connection, buyer_id: int, product_id: int):
    if _role(db, buyer_id) != "buyer":
        raise OrderError("Отзывы доступны только покупателям.")
    if (type(product_id) is not int or not 0 < product_id < 2**63
            or _active_product(db, product_id) is None):
        raise ProductNotFound("Товар не найден.")


def _review_rows(db: sqlite3.Connection, buyer_id: int, product_id: int) -> list[dict]:
    rows = db.execute(
        """SELECT rating, text, created_at, buyer_id = ? AS mine
           FROM reviews WHERE product_id = ? AND hidden = 0 ORDER BY created_at DESC, rowid DESC""",
        (buyer_id, product_id),
    )
    return [dict(row) | {"mine": bool(row["mine"])} for row in rows]


def list_reviews(db: sqlite3.Connection, buyer_id: int, product_id: int) -> list[dict]:
    _check_review_access(db, buyer_id, product_id)
    return _review_rows(db, buyer_id, product_id)


def list_my_reviews(db: sqlite3.Connection, buyer_id: int) -> list[dict]:
    if _role(db, buyer_id) != "buyer":
        raise OrderError("Отзывы доступны только покупателям.")
    rows = db.execute(
        """SELECT product_id, rating, text, created_at FROM reviews
           WHERE buyer_id = ? AND hidden = 0 AND product_id IN (SELECT id FROM products WHERE archived = 0)
           ORDER BY created_at DESC, rowid DESC""",
        (buyer_id,),
    )
    return [dict(row) for row in rows]


def save_review(db: sqlite3.Connection, buyer_id: int, product_id: int,
                rating: int, text: str) -> list[dict]:
    if type(rating) is not int or not 1 <= rating <= 5:
        raise InvalidReview("Выберите оценку от 1 до 5.")
    text = " ".join(text.split()) if isinstance(text, str) else ""
    if not 1 <= len(text) <= 700 or not text.isprintable():
        raise InvalidReview("Напишите отзыв длиной от 1 до 700 символов.")

    with _write(db):
        _check_review_access(db, buyer_id, product_id)
        saved = db.execute(
            """INSERT INTO reviews (product_id, buyer_id, rating, text) VALUES (?, ?, ?, ?)
               ON CONFLICT(product_id, buyer_id) DO UPDATE SET
               rating = excluded.rating, text = excluded.text, created_at = CURRENT_TIMESTAMP,
               revision = reviews.revision + 1 WHERE reviews.hidden = 0""",
            (product_id, buyer_id, rating, text),
        )
        if not saved.rowcount:
            raise InvalidReview("Администратор скрыл этот отзыв. Изменение временно недоступно.")
        return _review_rows(db, buyer_id, product_id)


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
    product = _active_product(db, product_id)
    if product is None:
        raise OrderError("Один из товаров больше не продаётся.")
    price = _selling_price(product["sku"], product["price_kopecks"])
    if expected_price is not None and price != expected_price:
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
        (order_id, product_id, product["name"], quantity, price),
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

    # Все списания и запись заказа фиксируются вместе.
    with _write(db):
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
