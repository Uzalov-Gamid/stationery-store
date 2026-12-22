"""Магазин «Лист». Витрина и сборка обращаются к общей службе заказов."""

import argparse
import json
import sys
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from PySide6.QtCore import (
    QCoreApplication, QEvent, QObject, Property, QStandardPaths, QTimer, Signal, Slot,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from client import NoResponse, StoreClient, local_service
from photos import PhotoCache
from reviews import MyReviews, Reviews
from session import Session
from storage import data_folder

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
    inventoryChanged = Signal()
    ordersChanged = Signal()
    busyChanged = Signal()
    purchased = Signal()
    message = Signal(str)
    orderUpdated = Signal()
    profileChanged = Signal()

    def __init__(self, base_url, *, buyer_token=None, staff_token=None,
                 profile_path=None, cache_dir=None):
        super().__init__()
        if bool(buyer_token) == bool(staff_token):
            raise ValueError("Для окна магазина нужна ровно одна роль.")
        self.buyer = StoreClient(base_url, buyer_token, self) if buyer_token else None
        self.staff = StoreClient(base_url, staff_token, self) if staff_token else None
        self._session = Session(self.buyer, profile_path, self) if self.buyer else None
        self._reviews = Reviews(self.buyer, self) if self.buyer else None
        self._my_reviews = MyReviews(self.buyer, self) if self.buyer else None
        if self._session:
            self._reviews.saved.connect(self._review_saved)
            self._session.message.connect(self.message)
            self._session.profileChanged.connect(self.profileChanged)
            self._session.signedIn.connect(self._restore_cart)
            self._session.signedOut.connect(self._reset)
        self._features = []
        self._details = {}
        self._gallery = {}
        self._photos = None
        self._illustrations = {}
        if buyer_token:
            def read(name):
                return json.loads((ROOT / name).read_text(encoding="utf-8"))

            products = read("catalog.json")
            self._features = read("features.json")
            self._details = read("details.json")
            self._gallery = read("gallery.json")
            self._illustrations = {p["sku"]: 0 if p["image"] else p["id"] for p in products}
            if cache_dir is not None:
                self._photos = PhotoCache(cache_dir, self)
                self._photos.prepare(self._features + products)
        self._carts = {}
        self._owner = None
        self.cart = {}
        self._cart_prices = {}
        self._unconfirmed = {}
        self.catalog = {}
        self.request_id = uuid4().hex
        self._orders = []
        self._busy = False
        self.page = 3 if not self.buyer else 6
        self._version = 0
        self._refreshing = None
        self._closed = False
        self.poll = QTimer(self)
        self.poll.setInterval(3000)
        self.poll.timeout.connect(self._poll)

    def _restore_cart(self):
        # Корзина живёт до закрытия приложения и принадлежит одному профилю.
        self._owner = self.profile
        self.cart, self._cart_prices, self.request_id, self._unconfirmed = self._carts.pop(
            self._owner, ({}, {}, uuid4().hex, {})
        )
        self.changed.emit()

    def _reset(self):
        self._version += 1
        self.poll.stop()
        self._reviews.clear()
        self._my_reviews.clear()
        if self.cart:
            self._carts[self._owner] = self.cart, self._cart_prices, self.request_id, self._unconfirmed
        self._owner = None
        self.cart = {}
        self._cart_prices = {}
        self._unconfirmed = {}
        self.request_id = uuid4().hex
        self._orders = []
        self.page = 6
        self._set_busy(False)
        self.ordersChanged.emit()
        self.changed.emit()

    @Property(QObject, constant=True)
    def session(self):
        return self._session

    @Property(QObject, notify=profileChanged)
    def profile(self):
        return self._session.profile if self._session else None

    @Property(QObject, constant=True)
    def reviews(self):
        return self._reviews

    @Property(QObject, constant=True)
    def myReviews(self):
        return self._my_reviews

    def _review_saved(self):
        if self.page == 7 and self._session.authenticated:
            self._my_reviews.refresh()

    @Property("QVariantList", constant=True)
    def features(self):
        return self._features

    @Slot(int)
    def openProduct(self, product_id):
        if not self._session or not self._session.authenticated:
            return
        product = self.catalog.get(product_id)
        if product and self._photos:
            sku = product["sku"]
            self._photos.prepare([
                {"sku": f"{sku}-{i}", "image": url}
                for i, url in enumerate(self._gallery.get(sku, []))
            ])
        self._reviews.load(product_id if product else 0)

    @Property(QObject, constant=True)
    def photos(self):
        return self._photos

    @Property(str, constant=True)
    def role(self):
        return "buyer" if self.buyer else "staff"

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    def _set_busy(self, value):
        self._busy = value
        self.busyChanged.emit()

    @Slot()
    def stop(self):
        if self._closed:
            return
        self._closed = True
        if self._photos is not None:
            self._photos.stop()
        self._version += 1
        self.poll.stop()

    @Slot(int)
    def visit(self, page):
        if self._closed or page not in ((3,) if self.staff else (0, 1, 2, 4, 5, 6, 7)):
            return
        self.page = page
        if page == 7 and self._session.authenticated:
            self._my_reviews.refresh()
        if page != 5:
            self.poll.start()
        else:
            self.poll.stop()
        self.refresh()

    def _poll(self):
        # Медленный ответ должен успеть вернуться до следующего опроса.
        if self._refreshing != self._version:
            self.refresh()

    @Slot()
    def refresh(self):
        self._version += 1
        if self._closed or self.page == 5:
            return
        if self.buyer and (self.busy or not self._session.authenticated):
            return
        version = self._version
        self._refreshing = version
        client = self.staff if self.page == 3 else self.buyer

        def received(rows, error):
            # Не заменять текущую страницу запоздавшим ответом.
            if version != self._version:
                return
            self._refreshing = None
            if error:
                self.message.emit(error)
            elif self.page in (2, 3):
                latest = [receipt(o) for o in rows]
                if latest != self._orders:
                    self._orders = latest
                    self.ordersChanged.emit()
            else:
                catalog = {p["id"]: p for p in rows}
                updated = catalog != self.catalog
                self.catalog = catalog
                notice = self._reconcile_cart()
                if updated:
                    self.inventoryChanged.emit()
                if updated or notice:
                    self.changed.emit()
                if notice:
                    self.message.emit(notice)

        client.request("/orders" if self.page in (2, 3) else "/products", received)

    @Property("QVariantList", notify=ordersChanged)
    def orders(self):
        return self._orders

    @Property("QVariantList", notify=inventoryChanged)
    def categories(self):
        usual = ["Бумага", "Письмо", "Офис", "Хранение"]
        names = {p["category"] for p in self.catalog.values() if p["category"]}
        return [c for c in usual if c in names] + sorted(names.difference(usual), key=str.casefold)

    def _product(self, p):
        sku = p["sku"]
        return {**p, "price": rubles(p["price_kopecks"]),
                "oldPrice": rubles(p["regular_kopecks"]) if "regular_kopecks" in p else "",
                "facts": self._details.get(sku, []),
                "angles": [f"{sku}-{i}" for i in range(len(self._gallery.get(sku, [])))],
                "custom": sku not in self._illustrations,
                "illustration": self._illustrations.get(sku, 0)}

    @Property("QVariantList", notify=inventoryChanged)
    def inventory(self):
        # Изменение количества не пересоздаёт карточки и не сбрасывает прокрутку.
        return sorted((self._product(p) for p in self.catalog.values()),
                      key=lambda item: (not item["custom"], bool(item["illustration"])))

    @Property("QVariantMap", notify=changed)
    def quantities(self):
        return {str(pid): qty for pid, qty in self.cart.items()}

    @Property("QVariantList", notify=changed)
    def products(self):
        return [
            {**self._product(p), "qty": self.cart.get(pid, 0),
             "subtotal": rubles(p["price_kopecks"] * self.cart.get(pid, 0))}
            for pid, p in (self._unconfirmed or self.catalog).items()
        ]

    @Property(bool, notify=changed)
    def unconfirmed(self):
        return bool(self._unconfirmed)

    @Property(int, notify=changed)
    def count(self):
        return sum(self.cart.values())

    @Property(str, notify=changed)
    def total(self):
        return rubles(sum(self._cart_prices[pid] * n for pid, n in self.cart.items()))

    def _new_request(self):
        self.request_id = uuid4().hex
        self._cart_prices = {pid: self.catalog[pid]["price_kopecks"] for pid in self.cart}

    def _reconcile_cart(self):
        if self.unconfirmed:
            return ""
        # Корзину могли восстановить после работы под другим профилем.
        # Сравниваем с ценами покупателя даже при неизменном каталоге.
        removed = reduced = repriced = False
        for pid, quantity in list(self.cart.items()):
            product = self.catalog.get(pid)
            if not product or not product["stock"]:
                del self.cart[pid]
                removed = True
                continue
            if quantity > product["stock"]:
                self.cart[pid] = product["stock"]
                reduced = True
            if self._cart_prices.get(pid) != product["price_kopecks"]:
                repriced = True
        changes = []
        if removed:
            changes.append("Недоступные товары убраны из корзины.")
        if reduced:
            changes.append("Количество уменьшено до остатка.")
        if repriced:
            changes.append("Цены в корзине изменились.")
        if changes:
            self._new_request()
        return " ".join(changes)

    @Slot(int, int)
    def change(self, product_id, delta):
        if (self.busy or self.unconfirmed or not self.buyer or not self._session.authenticated
                or product_id not in self.catalog or delta not in (-1, 1)):
            return
        notice = self._reconcile_cart()
        if notice:
            self.changed.emit()
            self.message.emit(notice)
            return
        quantity = self.cart.get(product_id, 0) + delta
        if delta > 0 and quantity > self.catalog[product_id]["stock"]:
            self.message.emit("Выбрано всё доступное количество")
            return
        if quantity > 0:
            self.cart[product_id] = quantity
        else:
            self.cart.pop(product_id, None)
        self._new_request()
        self.changed.emit()

    @Slot()
    def checkout(self):
        if self.busy or not self.buyer or not self._session.authenticated or not self.cart:
            return
        notice = self._reconcile_cart()
        if notice:
            self.changed.emit()
            self.message.emit(notice)
            return
        body = {"request_id": self.request_id, "items": [
            {"product_id": pid, "quantity": qty,
             "unit_price_kopecks": self._cart_prices[pid]}
            for pid, qty in self.cart.items()
        ]}

        def submitted(order, error):
            self._set_busy(False)
            if isinstance(error, NoResponse):
                # Остаток мог уменьшиться именно из-за этого заказа. До повтора
                # с тем же ключом сохраняем исходный состав и показанные цены.
                if not self.unconfirmed:
                    self._unconfirmed = {pid: self.catalog[pid] for pid in self.cart}
                    self.changed.emit()
                self.message.emit("Нет подтверждения. Повторите отправку в корзине.")
                return
            self._unconfirmed = {}
            if error:
                self.changed.emit()
                self.refresh()
                self.message.emit(error)
                return
            self.cart.clear()
            self._new_request()
            self.changed.emit()
            self.purchased.emit()
            self.orderUpdated.emit()
            self.message.emit(f"Заказ № {order['id']:03} оформлен")

        # Ответ на более ранний опрос не должен менять уже отправленную корзину.
        self._version += 1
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


def open_windows(url, buyer_key, staff_key, pair, profile_path=None, cache_dir=None):
    buyer = Shop(url, buyer_token=buyer_key, profile_path=profile_path, cache_dir=cache_dir)
    shops = [buyer]
    if pair:
        staff = Shop(url, staff_token=staff_key)
        buyer.orderUpdated.connect(staff.refresh)
        staff.orderUpdated.connect(buyer.refresh)
        shops.append(staff)
    engines = [load_window(shop) for shop in shops]
    if sys.platform in ("android", "ios"):
        return shops, engines
    area = QGuiApplication.primaryScreen().availableGeometry()
    width = max(340, min(390, (area.width() - 42) // len(shops)))
    height = max(520, min(844, area.height() - 54))
    left = area.x() + max(0, (area.width() - len(shops) * (width + 14) + 14) // 2)
    for engine in engines:
        window = engine.rootObjects()[0]
        window.setGeometry(left, area.y() + (area.height() - height) // 2 + 10, width, height)
        left += width + 14
    return shops, engines


def close_windows(shops, engines):
    # Сначала закрываем QML, затем его сетевые клиенты. Отложенное
    # освобождение должно завершиться на потоке GUI до остановки сервера.
    for shop in shops:
        shop.stop()
    for engine in engines:
        for window in engine.rootObjects():
            window.close()
    for group in (engines, shops):
        for obj in group:
            obj.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def main():
    parser = argparse.ArgumentParser(description="Магазин канцтоваров «Лист»")
    parser.add_argument("--demo", action="store_true", help="временная база для показа")
    parser.add_argument("--pair", action="store_true", help="два окна с разными ролями")
    parser.add_argument("--data-dir", type=Path, metavar="PATH",
                        help="существующая папка для store.sqlite3, сохраняется после выхода")
    args = parser.parse_args()
    if args.data_dir is not None and not args.data_dir.is_dir():
        parser.error("--data-dir должен указывать на существующую папку")
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("StationeryStore")
    QQuickStyle.setStyle("Basic")
    with ExitStack() as stack:
        if args.data_dir is not None:
            folder = args.data_dir
        elif args.demo:
            folder = Path(stack.enter_context(TemporaryDirectory(prefix="stationery-")))
        else:
            folder = data_folder()
        service = stack.enter_context(local_service(folder / "store.sqlite3"))
        profile = None if args.demo else folder / "customer.json"
        cache_dir = Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation)) / "catalog"
        shops, engines = open_windows(*service, args.pair, profile, cache_dir)
        try:
            return app.exec()
        finally:
            close_windows(shops, engines)


if __name__ == "__main__":
    sys.exit(main())
