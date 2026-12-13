"""Магазин «Лист». Витрина и сборка обращаются к общей службе заказов."""

import argparse
import sys
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from PySide6.QtCore import QObject, Property, QStandardPaths, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from client import StoreClient, local_service

ROOT = Path(__file__).parent


def rubles(kopecks: int) -> str:
    amount, change = divmod(kopecks, 100)
    number = f"{amount:,}".replace(",", " ")
    return number + (f",{change:02}" if change else "") + " ₽"


def receipt(order):
    placed = datetime.fromisoformat(order["created_at"]).replace(tzinfo=timezone.utc)
    return {
        "id": order["id"], "title": f"Заказ № {order['id']:03}",
        "placed": placed.astimezone().strftime("%d.%m.%Y  ·  %H:%M"),
        "packed": order["status"] == "packed",
        "total": rubles(order["total_kopecks"]),
        "lines": [f"{i['product_name']}  ·  {i['quantity']} × {rubles(i['unit_price_kopecks'])}"
                  for i in order["items"]],
    }


class Shop(QObject):
    changed = Signal()
    ordersChanged = Signal()
    busyChanged = Signal()
    purchased = Signal()
    message = Signal(str)
    orderUpdated = Signal()

    def __init__(self, base_url, buyer_token=None, staff_token=None):
        super().__init__()
        self.buyer = StoreClient(base_url, buyer_token, self) if buyer_token else None
        self.staff = StoreClient(base_url, staff_token, self) if staff_token else None
        self.cart = {}
        self.catalog = {}
        self.request_id = uuid4().hex
        self._orders = []
        self._busy = False
        self.page = 3 if not self.buyer else 0
        self._version = 0
        self.poll = QTimer(self)
        self.poll.setInterval(3000)
        self.poll.timeout.connect(self.refresh)

    @Property(str, constant=True)
    def role(self):
        if self.buyer and self.staff:
            return "demo"
        return "buyer" if self.buyer else "staff"

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    def _set_busy(self, value):
        self._busy = value
        self.busyChanged.emit()

    @Slot(int)
    def visit(self, page):
        if (page == 3 and not self.staff) or (page != 3 and not self.buyer):
            return
        self.page = page
        if page >= 2:
            self.poll.start()
        else:
            self.poll.stop()
        self.refresh()

    @Slot()
    def refresh(self):
        self._version += 1
        version = self._version
        client = self.staff if self.page == 3 else self.buyer

        def received(rows, error):
            # Не заменять текущую страницу запоздавшим ответом.
            if version != self._version:
                return
            if error:
                self.message.emit(error)
            elif self.page >= 2:
                latest = [receipt(o) for o in rows]
                if latest != self._orders:
                    self._orders = latest
                    self.ordersChanged.emit()
            else:
                self.catalog = {p["id"]: p for p in rows}
                self.changed.emit()

        client.request("/orders" if self.page >= 2 else "/products", received)

    @Property("QVariantList", notify=ordersChanged)
    def orders(self):
        return self._orders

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
        if self.busy or product_id not in self.catalog or delta not in (-1, 1):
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

    @Slot()
    def checkout(self):
        if self.busy or not self.buyer or not self.cart:
            return
        if self.cart.keys() - self.catalog.keys():
            self.message.emit("Товар снят с продажи. Обновите корзину.")
            return
        body = {"request_id": self.request_id, "items": [
            {"product_id": pid, "quantity": qty,
             "unit_price_kopecks": self.catalog[pid]["price_kopecks"]}
            for pid, qty in self.cart.items()
        ]}

        def submitted(order, error):
            self._set_busy(False)
            if error:
                self.refresh()
                self.message.emit(error)
                return
            self.cart.clear()
            self.request_id = uuid4().hex
            self.changed.emit()
            self.purchased.emit()
            self.orderUpdated.emit()
            self.message.emit(f"Заказ № {order['id']:03} оформлен")

        self._set_busy(True)
        self.buyer.request("/orders", submitted, body)

    @Slot(int)
    def pack(self, order_id):
        if self.busy or not self.staff:
            return

        def packed(order, error):
            self._set_busy(False)
            if error:
                self.message.emit(error)
                return
            self.refresh()
            self.orderUpdated.emit()
            self.message.emit(f"Заказ № {order['id']:03} собран")

        self._set_busy(True)
        self.staff.request(f"/orders/{order_id}/pack", packed, {})


def load_window(shop):
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"shop": shop})
    engine.load(str(ROOT / "ui" / "Main.qml"))
    if not engine.rootObjects():
        raise RuntimeError("Не удалось открыть интерфейс магазина")
    return engine


def open_windows(url, buyer_key, staff_key, pair):
    if not pair:
        shops = [Shop(url, buyer_key, staff_key)]
    else:
        buyer = Shop(url, buyer_token=buyer_key)
        staff = Shop(url, staff_token=staff_key)
        buyer.orderUpdated.connect(staff.refresh)
        staff.orderUpdated.connect(buyer.refresh)
        shops = [buyer, staff]
    engines = [load_window(shop) for shop in shops]
    area = QGuiApplication.primaryScreen().availableGeometry()
    width = min(area.width() - 30, 1060)
    height = min(area.height() - 54, 830)
    if pair:
        width = max(340, min(580, (area.width() - 54) // 2))
    left = area.x() + max(0, (area.width() - len(shops) * (width + 14) + 14) // 2)
    for engine in engines:
        window = engine.rootObjects()[0]
        window.setGeometry(left, area.y() + (area.height() - height) // 2 + 10, width, height)
        left += width + 14
    return shops, engines


def main():
    parser = argparse.ArgumentParser(description="Магазин канцтоваров «Лист»")
    parser.add_argument("--demo", action="store_true", help="временная база для показа")
    parser.add_argument("--pair", action="store_true", help="два окна с разными ролями")
    args = parser.parse_args()
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("StationeryStore")
    QQuickStyle.setStyle("Basic")
    with ExitStack() as stack:
        if args.demo:
            folder = Path(stack.enter_context(TemporaryDirectory(prefix="stationery-")))
        else:
            folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
            folder.mkdir(parents=True, exist_ok=True)
        service = stack.enter_context(local_service(folder / "store.sqlite3"))
        shops, engines = open_windows(*service, args.pair)
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
