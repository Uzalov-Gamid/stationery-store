"""Локальная демонстрация. Роли покупателя и сотрудника выбираются на экране."""

import sqlite3
import sys
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QObject, Property, QStandardPaths, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from store import ROOT, OrderError, get_order, open_store, pack_order, place_order

BUYER, STAFF = 1, 2


def rubles(kopecks: int) -> str:
    amount, change = divmod(kopecks, 100)
    number = f"{amount:,}".replace(",", " ")
    return number + (f",{change:02}" if change else "") + " ₽"


class Shop(QObject):
    changed = Signal()
    message = Signal(str)

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.cart = {}
        self.request_id = uuid4().hex
        self.refresh()

    @Slot()
    def refresh(self):
        self.catalog = {
            p["id"]: dict(p) for p in self.db.execute("SELECT * FROM products ORDER BY id")
        }
        self.changed.emit()

    @Property("QVariantList", notify=changed)
    def products(self):
        return [
            {**p, "price": rubles(p["price_kopecks"]),
             "qty": self.cart.get(pid, 0),
             "subtotal": rubles(p["price_kopecks"] * self.cart.get(pid, 0))}
            for pid, p in self.catalog.items()
        ]

    @Property(int, notify=changed)
    def count(self):
        return sum(self.cart.values())

    @Property(str, notify=changed)
    def total(self):
        return rubles(sum(self.catalog[i]["price_kopecks"] * n
                          for i, n in self.cart.items() if i in self.catalog))

    @Slot(int, int)
    def change(self, product_id, delta):
        if product_id not in self.catalog or delta not in (-1, 1):
            return
        quantity = self.cart.get(product_id, 0) + delta
        if delta > 0 and quantity > self.catalog[product_id]["stock"]:
            self.message.emit("Выбрано всё доступное количество")
            return
        if quantity > 0:
            self.cart[product_id] = quantity
        else:
            self.cart.pop(product_id, None)
        self.request_id = uuid4().hex
        self.changed.emit()

    @Slot(result=bool)
    def checkout(self):
        try:
            order = place_order(self.db, BUYER, self.cart, self.request_id)
        except OrderError as error:
            self.refresh()
            self.message.emit(str(error))
            return False
        except sqlite3.Error:
            self.message.emit("Ошибка записи. Корзина сохранена, повторите попытку.")
            return False
        self.cart.clear()
        self.request_id = uuid4().hex
        self.refresh()
        self.message.emit(f"Заказ № {order.id:03} оформлен")
        return True

    @Slot(bool, result="QVariantList")
    def history(self, staff):
        viewer = STAFF if staff else BUYER
        result = []
        rows = self.db.execute(
            """SELECT id, datetime(created_at, 'localtime') AS placed FROM orders
               WHERE buyer_id = ? OR ? ORDER BY id DESC""", (viewer, staff)
        )
        for row in rows:
            order = get_order(self.db, viewer, row["id"])
            result.append({
                "id": order.id, "title": f"Заказ № {order.id:03}",
                "placed": row["placed"][:16], "packed": order.status == "packed",
                "total": rubles(order.total_kopecks),
                "lines": [f"{i.product_name}  ·  {i.quantity} × {rubles(i.unit_price_kopecks)}"
                          for i in order.items],
            })
        return result

    @Slot(int)
    def pack(self, order_id):
        try:
            pack_order(self.db, STAFF, order_id)
        except OrderError as error:
            self.message.emit(str(error))
        except sqlite3.Error:
            self.message.emit("Не удалось обновить заказ. Повторите попытку.")
        else:
            self.changed.emit()
            self.message.emit(f"Заказ № {order_id:03} собран")


def load_window(shop):
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"shop": shop})
    engine.load(str(ROOT / "ui" / "Main.qml"))
    if not engine.rootObjects():
        raise RuntimeError("Не удалось открыть интерфейс магазина")
    return engine


def main():
    app = QGuiApplication(sys.argv)
    app.setApplicationName("StationeryStore")
    QQuickStyle.setStyle("Basic")
    if "--demo" in sys.argv:
        path = ":memory:"
    else:
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "store.sqlite3"
    db = open_store(path)
    try:
        shop = Shop(db)
        engine = load_window(shop)
        return app.exec()
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
