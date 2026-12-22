"""Локальный HTTP-сервис магазина. Клиенты Qt обращаются к заказам через HTTP."""

import hmac
import ipaddress
import json
import re
import socket
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from accounts import EmailTaken, InvalidAccount, LoginFailed, Sessions, login, register
from store import (
    InvalidReview, OrderError, ProductNotFound, get_order, list_my_reviews, list_products,
    list_reviews, open_store, pack_order, place_order, save_review,
)


BUYER, STAFF = 1, 2
MAX_BODY = 64 * 1024


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _checkout(db, user_id, body):
    if (not isinstance(body, dict) or body.keys() != {"request_id", "items"}
            or not isinstance(body["request_id"], str) or not body["request_id"].strip()
            or not isinstance(body["items"], list) or not body["items"]):
        raise RequestError(400, "Передайте идентификатор запроса и список товаров.")

    quantities, prices = {}, {}
    for line in body["items"]:
        if (not isinstance(line, dict)
                or line.keys() != {"product_id", "quantity", "unit_price_kopecks"}
                or any(type(value) is not int or not 0 <= value < 2**63
                       for value in line.values())
                or not line["product_id"] or not line["quantity"]):
            raise RequestError(400, "Проверьте код, количество и цену товара.")
        product_id = line["product_id"]
        if product_id in quantities:
            raise RequestError(400, "Товар указан в корзине дважды.")
        quantities[product_id] = line["quantity"]
        prices[product_id] = line["unit_price_kopecks"]

    return place_order(db, user_id, quantities, body["request_id"], expected_prices=prices)


def _receipt(order):
    return asdict(order) | {"total_kopecks": order.total_kopecks}


class _Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        # Строку запроса и данные авторизации не записываем.
        pass

    def _reply(self, status, data):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def send_error(self, code, message=None, explain=None):
        if code == 501:
            self._reply(405, {"error": "Метод не поддерживается."})
        else:
            self._reply(code, {"error": "Некорректный HTTP-запрос."})

    def _authenticate(self):
        headers = self.headers.get_all("Authorization", [])
        if len(headers) == 1 and headers[0].isascii() and headers[0].startswith("Bearer "):
            token = headers[0].removeprefix("Bearer ")
            for key, user_id in self.server.tokens:
                if hmac.compare_digest(token, key):
                    return user_id, token
            session = self.server.sessions.buyer(token)
            if session is not None:
                user_id, self._session_version = session
                return user_id, token
        raise RequestError(401, "Для доступа нужен действующий токен.")

    def _body(self):
        if self.headers.get_content_type() != "application/json":
            raise RequestError(415, "Передайте данные в формате JSON.")
        sizes = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(sizes) != 1
                or not re.fullmatch("[0-9]+", sizes[0])):
            raise RequestError(400, "Укажите длину запроса.")
        if len(sizes[0]) > 10 or int(sizes[0]) > MAX_BODY:
            raise RequestError(413, "Слишком большой запрос.")
        try:
            size = int(sizes[0])
            payload = self.rfile.read(size)
            if len(payload) != size:
                raise RequestError(400, "Запрос получен не полностью.")
            return json.loads(payload.decode("utf-8"))
        except (ValueError, RecursionError):
            raise RequestError(400, "Некорректный JSON.") from None

    def _account(self, user_id, token):
        if self.command != "POST":
            raise RequestError(405, "Для этой операции нужен POST.")
        if self.path == "/logout":
            if user_id in (BUYER, STAFF):
                raise RequestError(403, "Выйти можно только из аккаунта покупателя.")
            if self._body() != {}:
                raise RequestError(400, "Для выхода передайте пустой объект.")
            self.server.sessions.end(token)
            return {}

        if user_id != BUYER:
            raise RequestError(403, "Вход и регистрация доступны в гостевом режиме.")
        body = self._body()
        if not isinstance(body, dict) or body.keys() != {"email", "password"}:
            raise RequestError(400, "Передайте почту и пароль.")
        action = register if self.path == "/register" else login
        try:
            with closing(open_store(self.server.db_path)) as db:
                buyer_id, email = action(db, body["email"], body["password"])
                version = self._account_version(db, buyer_id)
        except InvalidAccount as exc:
            raise RequestError(400, str(exc)) from exc
        except LoginFailed as exc:
            raise RequestError(401, str(exc)) from exc
        except EmailTaken as exc:
            raise RequestError(409, str(exc)) from exc
        return {"token": self.server.sessions.start(buyer_id, version), "email": email, "id": buyer_id}

    @staticmethod
    def _account_version(db, user_id):
        row = db.execute(
            "SELECT blocked, session_version FROM accounts WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not row or row["blocked"]:
            raise RequestError(401, "Администратор заблокировал аккаунт.")
        return row["session_version"]

    @contextmanager
    def _store(self, user_id):
        # Проверяем сеанс и выполняем операцию в одной транзакции.
        with closing(open_store(self.server.db_path)) as db, db:
            if self.command == "GET":
                db.execute("BEGIN")
            elif user_id not in (BUYER, STAFF):
                db.execute("BEGIN IMMEDIATE")
            if user_id not in (BUYER, STAFF):
                if self._account_version(db, user_id) != self._session_version:
                    raise RequestError(401, "Сеанс завершён. Войдите заново.")
            yield db

    def _reviews(self, user_id, product_id):
        if user_id == STAFF:
            raise RequestError(403, "Отзывы доступны только покупателям.")
        body = None
        if self.command == "POST":
            body = self._body()
            if not isinstance(body, dict) or body.keys() != {"rating", "text"}:
                raise RequestError(400, "Передайте оценку и текст отзыва.")
        with self._store(user_id) as db:
            try:
                if body is None:
                    return list_reviews(db, user_id, product_id)
                return save_review(db, user_id, product_id, body["rating"], body["text"])
            except ProductNotFound as exc:
                raise RequestError(404, str(exc)) from exc
            except InvalidReview as exc:
                raise RequestError(400, str(exc)) from exc

    def _route(self, user_id, token):
        if self.path in ("/register", "/login", "/logout"):
            return self._account(user_id, token)
        if self.path == "/me/reviews":
            if user_id == STAFF:
                raise RequestError(403, "Отзывы доступны только покупателям.")
            if self.command != "GET":
                raise RequestError(405, "Ваши отзывы доступны только для чтения.")
            with self._store(user_id) as db:
                return list_my_reviews(db, user_id)
        reviews = re.fullmatch(r"/products/([1-9][0-9]{0,18})/reviews", self.path)
        if reviews:
            return self._reviews(user_id, int(reviews[1]))
        pack = re.fullmatch(r"/orders/([1-9][0-9]{0,18})/pack", self.path)
        if self.path not in ("/products", "/orders") and not pack:
            raise RequestError(404, "Адрес не найден.")
        if self.command == "POST":
            if self.path == "/products":
                raise RequestError(405, "Каталог доступен только для чтения.")
            if bool(pack) != (user_id == STAFF):
                raise RequestError(403, "Недостаточно прав для этой операции.")
            body = self._body()
            with self._store(user_id) as db:
                if not pack:
                    return _receipt(_checkout(db, user_id, body))
                if body != {} or int(pack[1]) >= 2**63:
                    raise RequestError(400, "Проверьте запрос на сборку заказа.")
                try:
                    return _receipt(pack_order(db, user_id, int(pack[1])))
                except OrderError as exc:
                    raise RequestError(404, str(exc)) from exc

        if pack:
            raise RequestError(405, "Для сборки заказа нужен POST.")
        with self._store(user_id) as db:
            if self.path == "/products":
                return list_products(db)
            orders = db.execute(
                """SELECT id FROM orders WHERE buyer_id = ? OR ?
                   ORDER BY created_at DESC, id DESC""", (user_id, user_id == STAFF)
            )
            return [_receipt(get_order(db, user_id, row["id"])) for row in orders]

    def do_GET(self):
        try:
            result = self._route(*self._authenticate())
        except RequestError as exc:
            self._reply(exc.status, {"error": str(exc)})
        except OrderError as exc:
            self._reply(409, {"error": str(exc)})
        except UnicodeError:
            self._reply(400, {"error": "Некорректная кодировка текста."})
        except sqlite3.Error:
            self._reply(503, {"error": "База магазина временно недоступна."})
        else:
            self._reply(200, result)

    do_POST = do_GET


def create_server(db_path: str | Path, buyer_token: str, staff_token: str,
                  host="127.0.0.1", port=0) -> ThreadingHTTPServer:
    """Подготовить файловую БД и открыть локальный порт без запуска потока."""
    address = ipaddress.ip_address("127.0.0.1" if host == "localhost" else host)
    if not address.is_loopback:
        raise ValueError("Разрешён только локальный адрес.")
    if not db_path or str(db_path) == ":memory:":
        raise ValueError("Укажите файл базы магазина.")
    if buyer_token == staff_token or any(
        not isinstance(token, str) or not re.fullmatch("[!-~]+", token)
        for token in (buyer_token, staff_token)
    ):
        raise ValueError("Нужны два разных непустых токена без пробелов.")

    class LocalServer(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if address.version == 6 else socket.AF_INET

    open_store(db_path).close()
    server = LocalServer((str(address), port), _Handler)
    server.db_path = db_path
    server.tokens = ((buyer_token, BUYER), (staff_token, STAFF))
    server.sessions = Sessions()
    return server
