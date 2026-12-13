"""Локальный кэш фотографий витрины. Загружаем каждый URL один раз за сеанс."""

from collections import deque
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import (
    QBuffer, QIODevice, QObject, Property, QSaveFile, QThreadPool, QTimer, QUrl,
    Qt, Signal, Slot,
)
from PySide6.QtGui import QImageReader
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

MAX_BYTES = 5 * 1024 * 1024
MAX_DOWNLOADS = 4
TIMEOUT_MS = 15_000


def _allowed(url):
    address = QUrl(url, QUrl.StrictMode)
    return (address.isValid() and address.scheme() == "https"
            and address.host() == "cdn.shopify.com" and address.port(443) == 443
            and not address.userInfo() and not address.hasFragment())


def _valid_photo(data):
    if not data or len(data) > MAX_BYTES:
        return False
    # Разрешаем только растровые форматы и проверяем размер до декодирования.
    if data.startswith(b"\xff\xd8\xff"):
        fmt = b"jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        fmt = b"png"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        fmt = b"webp"
    else:
        return False
    source = QBuffer()
    source.setData(data)
    source.open(QIODevice.ReadOnly)
    reader = QImageReader(source, fmt)
    reader.setAutoDetectImageFormat(False)
    size = reader.size()
    return (not size.isEmpty() and size.width() * size.height() <= 16_000_000
            and not reader.read().isNull())


def _check_file(path, data):
    try:
        if data is None:
            if not path.is_file() or path.is_symlink():
                return False
            with path.open("rb") as stream:
                return _valid_photo(stream.read(MAX_BYTES + 1))
        if not _valid_photo(data):
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        target = QSaveFile(str(path))
        if not target.open(QIODevice.WriteOnly):
            return False
        if target.write(data) != len(data):
            target.cancelWriting()
            return False
        return target.commit()
    except OSError:
        return False


class PhotoCache(QObject):
    urlsChanged = Signal()
    _checked = Signal(str, bool, bool)

    def __init__(self, cache_dir: Path, parent=None):
        super().__init__(parent)
        self._dir = Path(cache_dir).absolute()
        self._network = QNetworkAccessManager(self)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._checked.connect(self._on_checked, Qt.QueuedConnection)
        self._catalog = {}
        self._seen = set()
        self._ready = {}
        self._pending = deque()
        self._active = {}
        self._stopped = False

    def path_for(self, url: str) -> Path:
        return self._dir / (sha256(url.encode()).hexdigest() + ".img")

    @Property("QVariantMap", notify=urlsChanged)
    def urls(self):
        return {sku: self._ready[url] for sku, url in self._catalog.items()
                if url in self._ready}

    def prepare(self, products):
        if self._stopped:
            return
        previous = self.urls
        for product in products:
            sku, url = product.get("sku"), product.get("image")
            if not sku or not isinstance(url, str) or not url or not _allowed(url):
                continue
            self._catalog[sku] = url
            if url not in self._seen:
                self._seen.add(url)
                self._check(url)
        if previous != self.urls:
            self.urlsChanged.emit()

    def _check(self, url, data=None):
        path = self.path_for(url)

        def work():
            success = _check_file(path, data)
            self._checked.emit(url, success, data is None)

        self._pool.start(work)

    @Slot(str, bool, bool)
    def _on_checked(self, url, success, from_disk):
        if self._stopped:
            return
        if success:
            self._ready[url] = QUrl.fromLocalFile(str(self.path_for(url))).toString()
            self.urlsChanged.emit()
        elif from_disk:
            self._pending.append(url)
            self._start_downloads()

    def _start_downloads(self):
        while self._pending and len(self._active) < MAX_DOWNLOADS:
            url = self._pending.popleft()
            request = QNetworkRequest(QUrl(url))
            request.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                                 QNetworkRequest.ManualRedirectPolicy)
            request.setRawHeader(b"Accept", b"image/jpeg,image/png,image/webp")
            request.setTransferTimeout(TIMEOUT_MS)
            reply = self._network.get(request)
            self._active[reply] = url
            reply.setReadBufferSize(MAX_BYTES + 1)
            reply.readyRead.connect(self._check_size)
            reply.finished.connect(self._finished)
            QTimer.singleShot(TIMEOUT_MS, reply, reply.abort)

    @Slot()
    def _check_size(self):
        reply = self.sender()
        if reply.bytesAvailable() > MAX_BYTES:
            reply.abort()

    @Slot()
    def _finished(self):
        reply = self.sender()
        url = self._active.pop(reply)
        reply.deleteLater()
        if self._stopped:
            return
        if (reply.error() == QNetworkReply.NoError
                and reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 200
                and 0 < reply.bytesAvailable() <= MAX_BYTES):
            self._check(url, bytes(reply.readAll()))
        self._start_downloads()

    @Slot()
    def stop(self):
        self._stopped = True
        self._pending.clear()
        for reply in list(self._active):
            reply.abort()
        self._pool.clear()
        self._pool.waitForDone()
