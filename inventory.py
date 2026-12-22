"""Управление товарами в общей базе магазина. Цены хранятся в копейках."""

import re
import sqlite3

from store import OrderError, _selling_price


def management_products(db: sqlite3.Connection) -> list[dict]:
    """Вернуть все карточки, включая архивные, с базовой и продажной ценой."""
    return [
        dict(row) | {"selling_kopecks": _selling_price(row["sku"], row["price_kopecks"])}
        for row in db.execute("SELECT * FROM products ORDER BY id")
    ]


def _text(value: str, label: str, limit: int, *, required: bool = True) -> str:
    if not isinstance(value, str) or "\0" in value:
        raise OrderError(f"Проверьте поле «{label}».")
    value = value.strip()
    if required and not value:
        raise OrderError(f"Заполните поле «{label}».")
    if len(value) > limit:
        raise OrderError(f"В поле «{label}» допустимо до {limit} символов.")
    return value


def _fields(name, brand, category, description, price_kopecks, stock) -> tuple:
    if type(price_kopecks) is not int or not 0 <= price_kopecks <= 999_999_999:
        raise OrderError("Введите цену от 0 до 999 999 999 копеек целым числом.")
    if type(stock) is not int or not 0 <= stock <= 999_999:
        raise OrderError("Введите остаток от 0 до 999 999 штук целым числом.")
    return (
        _text(name, "Название", 160),
        _text(brand, "Бренд", 80, required=False),
        _text(category, "Категория", 80),
        _text(description, "Описание", 3000, required=False),
        price_kopecks,
        stock,
    )


def create_product(db: sqlite3.Connection, *, sku: str, name: str, brand: str = "",
                   category: str, description: str = "", price_kopecks: int, stock: int) -> int:
    if not isinstance(sku, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", sku):
        raise OrderError("Артикул должен содержать от 1 до 40 латинских букв, цифр, "
                         "дефисов или знаков подчёркивания.")
    values = _fields(name, brand, category, description, price_kopecks, stock)
    with db:
        # Проверяем артикул и вставляем товар под одной блокировкой. Сохраняем
        # старые записи, даже если в прежней базе регистр артикулов различался.
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM products WHERE sku = ? COLLATE NOCASE", (sku,)).fetchone():
            raise OrderError("Товар с таким артикулом уже есть в каталоге или архиве.")
        return db.execute(
            """INSERT INTO products
               (sku, name, brand, category, description, price_kopecks, stock)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (sku, *values),
        ).lastrowid


def _check_revision(db: sqlite3.Connection, product_id: int, revision: int):
    """Вызывать внутри BEGIN IMMEDIATE, чтобы до записи остаток не изменился."""
    if type(product_id) is not int or not 0 < product_id < 2**63:
        raise OrderError("Неверный код товара.")
    row = db.execute("SELECT revision FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        raise OrderError("Товар не найден.")
    if type(revision) is not int or revision != row["revision"]:
        raise OrderError("Товар или его остаток уже изменились. Обновите страницу и повторите правку.")


def update_product(db: sqlite3.Connection, product_id: int, revision: int, *,
                   name: str, brand: str = "", category: str, description: str = "",
                   price_kopecks: int, stock: int) -> None:
    values = _fields(name, brand, category, description, price_kopecks, stock)
    with db:
        db.execute("BEGIN IMMEDIATE")
        _check_revision(db, product_id, revision)
        db.execute(
            """UPDATE products SET name = ?, brand = ?, category = ?, description = ?,
               price_kopecks = ?, stock = ? WHERE id = ?""",
            (*values, product_id),
        )


def set_archived(db: sqlite3.Connection, product_id: int, revision: int, archived: bool) -> None:
    if type(archived) is not bool:
        raise OrderError("Укажите, нужно ли убрать товар в архив.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        _check_revision(db, product_id, revision)
        db.execute("UPDATE products SET archived = ? WHERE id = ?", (archived, product_id))
