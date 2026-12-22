"""Неблокирующий клиент магазина. Каждое окно получает только свои права."""

import json
from contextlib import contextmanager
from secrets import token_urlsafe
from threading import Thread
from weakref import ref

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkRequest

from server import create_server


class NoResponse(str):
    """Запрос мог выполниться, но подтверждения от сервера нет."""


@contextmanager
def local_service(path):
    buyer, staff = token_urlsafe(32), token_urlsafe(32)
    server = create_server(path, buyer, staff)
    thread = Thread(target=server.serve_forever, args=(0.1,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", buyer, staff
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


class StoreClient(QObject):
    sessionExpired = Signal(str)

    def __init__(self, base_url, token, parent=None):
        super().__init__(parent)
        self.base_url = base_url
        self._initial_token = token
        self._token = token
        self._session_version = 0
        self.network = QNetworkAccessManager(self)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))

    def set_session_token(self, token=None):
        """Переключить аккаунт или вернуть исходные права этого окна."""
        self._token = self._initial_token if token is None else token
        self._session_version += 1

    def request(self, route, callback, body=None):
        client_ref = ref(self)
        version = self._session_version
        request = QNetworkRequest(QUrl(self.base_url + route))
        request.setRawHeader(b"Authorization", b"Bearer " + self._token.encode("ascii"))
        request.setTransferTimeout(6500)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                             QNetworkRequest.ManualRedirectPolicy)
        if body is None:
            reply = self.network.get(request)
        else:
            request.setHeader(QNetworkRequest.ContentTypeHeader, "application/json")
            reply = self.network.post(request, json.dumps(body).encode("utf-8"))

        def finished():
            status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0
            raw = bytes(reply.readAll())
            reply.deleteLater()
            # Не удерживаем владельца запроса и не показываем данные прошлой сессии.
            client = client_ref()
            if client is None or version != client._session_version:
                return
            try:
                content = json.loads(raw)
            except (ValueError, UnicodeError):
                callback(None, NoResponse("Нет ответа от магазина. Повторите попытку."))
                return
            if status != 200:
                error = content.get("error", "Не удалось выполнить запрос.")
                if status == 401 and client._token != client._initial_token:
                    client.sessionExpired.emit(error)
                    if version != client._session_version:
                        return
                callback(None, NoResponse(error) if status >= 500 else error)
                return
            callback(content, None)

        reply.finished.connect(finished)
