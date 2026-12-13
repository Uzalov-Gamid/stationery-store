"""Проверки кэша с локальным изображением и подменой сети."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice, QObject, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from PySide6.QtTest import QTest

from photos import MAX_BYTES, MAX_DOWNLOADS, PhotoCache


URL = "https://cdn.shopify.com/s/files/photo.jpg?width=720"


class Reply(QObject):
    readyRead = Signal()
    finished = Signal()

    def __init__(self):
        super().__init__()
        self.aborted = False
        self.data = b""

    def setReadBufferSize(self, size):
        self.limit = size

    def bytesAvailable(self):
        return len(self.data)

    def readAll(self):
        return self.data

    def error(self):
        return QNetworkReply.OperationCanceledError if self.aborted else QNetworkReply.NoError

    def attribute(self, key):
        return self.status

    def abort(self):
        self.aborted = True
        self.finished.emit()

    def answer(self, data, status=200):
        self.data = data
        self.status = status
        self.readyRead.emit()
        if not self.aborted:
            self.finished.emit()


class PhotoCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication(["test", "-platform", "offscreen"])
        image = QImage(4, 4, QImage.Format_RGB32)
        image.fill(0xABCDEF)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        assert image.save(buf, "PNG")
        cls.photo = bytes(buf.data())

    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = PhotoCache(self.directory)
        self.addCleanup(self.cache.stop)
        self.replies = []

        def get(request):
            self.assertEqual(request.attribute(QNetworkRequest.RedirectPolicyAttribute),
                             QNetworkRequest.ManualRedirectPolicy)
            reply = Reply()
            self.replies.append(reply)
            return reply

        self.enterContext(patch.object(self.cache._network, "get", side_effect=get))

    def until(self, condition):
        for _ in range(250):
            if condition():
                return
            QTest.qWait(8)
        self.fail("Истекло время ожидания кэша")

    def test_existing_file_is_available_offline(self):
        path = self.cache.path_for(URL)
        path.write_bytes(self.photo)
        self.cache.prepare([{"sku": "A", "image": URL}])
        self.until(lambda: "A" in self.cache.urls)
        self.assertEqual(QUrl(self.cache.urls["A"]).toLocalFile(), str(path))
        self.assertFalse(self.replies)

    def test_repair_and_share_one_photo(self):
        path = self.cache.path_for(URL)
        path.write_bytes(b"bad")
        products = [{"sku": sku, "image": URL} for sku in ("A", "B")]
        self.cache.prepare(products)
        self.cache.prepare(products)
        self.until(lambda: self.replies)
        self.assertFalse(self.cache.urls)
        self.replies[0].answer(self.photo)
        self.until(lambda: len(self.cache.urls) == 2)
        self.assertEqual(path.read_bytes(), self.photo)
        self.assertEqual(self.cache.urls["A"], self.cache.urls["B"])
        self.assertEqual(len(self.replies), 1)

    def test_disallowed_urls_are_skipped(self):
        invalid = ["", None, "file:///tmp/x", "http://cdn.shopify.com/x", "https://other.invalid",
                   "https://cdn.shopify.com:8080/x", "https://cdn.shopify.com.other.invalid/x"]
        self.cache.prepare([{"sku": "A", "image": value} for value in invalid])
        self.assertFalse(self.cache._seen)
        self.assertFalse(self.replies)

    def test_no_retry_for_bad_data_redirect_or_oversize(self):
        products = [{"sku": str(n), "image": URL + f"&v={n}"} for n in range(3)]
        self.cache.prepare(products)
        self.until(lambda: len(self.replies) == 3)
        self.replies[0].answer(b"<svg></svg>")
        self.replies[1].answer(self.photo, 302)
        self.replies[2].answer(b"x" * (MAX_BYTES + 1))
        self.assertTrue(self.replies[2].aborted)
        self.cache.prepare(products)
        self.cache._pool.waitForDone()
        QTest.qWait(20)
        self.assertFalse(self.cache.urls)
        self.assertFalse(list(self.directory.iterdir()))
        self.assertEqual(len(self.replies), 3)

    def test_stop_cancels_pending_and_active_requests(self):
        self.cache.prepare([{"sku": str(i), "image": URL + f"&id={i}"} for i in range(20)])
        self.until(lambda: len(self.replies) == MAX_DOWNLOADS)
        self.cache.stop()
        QTest.qWait(20)
        self.assertTrue(all(reply.aborted for reply in self.replies))
        self.assertEqual(len(self.replies), MAX_DOWNLOADS)
        self.assertFalse(self.cache.urls)
