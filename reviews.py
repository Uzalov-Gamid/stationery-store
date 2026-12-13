"""Отзывы о товаре, открытом в окне покупателя."""

from datetime import datetime, timezone

from PySide6.QtCore import QObject, Property, Signal, Slot


def _review(row):
    # SQLite записывает CURRENT_TIMESTAMP в UTC без указания часового пояса.
    created = datetime.fromisoformat(row["created_at"]).replace(tzinfo=timezone.utc)
    return {**row, "dateLabel": created.astimezone().strftime("%d.%m.%Y")}


class Reviews(QObject):
    rowsChanged = Signal()
    busyChanged = Signal()
    errorChanged = Signal()
    saved = Signal()

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self._client = client
        self._product_id = 0
        self._version = 0
        self._rows = []
        self._busy = False
        self._error = ""

    @Property("QVariantList", notify=rowsChanged)
    def rows(self):
        return self._rows

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    @Property(str, notify=errorChanged)
    def error(self):
        return self._error

    def _update(self, rows, busy, error):
        old_rows, old_busy, old_error = self._rows, self._busy, self._error
        self._rows, self._busy, self._error = rows, busy, error
        if old_rows != rows:
            self.rowsChanged.emit()
        if old_busy != busy:
            self.busyChanged.emit()
        if old_error != error:
            self.errorChanged.emit()

    @Slot(int)
    def load(self, product_id):
        self._request(product_id)

    @Slot(int, str)
    def submit(self, rating, text):
        if self._product_id > 0 and not self._busy:
            self._request(self._product_id, {"rating": rating, "text": text})

    def _request(self, product_id, body=None):
        # Код товара может совпасть при переходе из A в B и обратно в A.
        self._version += 1
        version = self._version
        previous = self._rows if product_id == self._product_id else []
        self._product_id = product_id
        if product_id <= 0:
            self._update([], False, "")
            return

        def received(rows, error):
            if version != self._version:
                return
            if error:
                self._update(previous, False, error)
                return
            self._update([_review(row) for row in rows], False, "")
            if body is not None and version == self._version:
                self.saved.emit()

        self._update(previous, True, "")
        self._client.request(f"/products/{product_id}/reviews", received, body)
