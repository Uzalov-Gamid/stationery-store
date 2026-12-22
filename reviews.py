"""Отзывы в карточке товара и в профиле покупателя."""

from datetime import datetime, timezone

from PySide6.QtCore import QObject, Property, Signal, Slot


def _review(row):
    # SQLite записывает CURRENT_TIMESTAMP в UTC без указания часового пояса.
    created = datetime.fromisoformat(row["created_at"]).replace(tzinfo=timezone.utc)
    return {**row, "dateLabel": created.astimezone().strftime("%d.%m.%Y")}


class _ReviewList(QObject):
    rowsChanged = Signal()
    busyChanged = Signal()
    errorChanged = Signal()

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self._client = client
        self._route = None
        self._version = 0
        self._polling = None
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

    @Slot()
    def clear(self):
        self._version += 1
        self._route = None
        self._update([], False, "")

    def poll(self):
        # Не прерываем ввод и не мигаем индикатором при модерации открытого отзыва.
        if self._route and not self._busy and not self._error and self._polling != self._version:
            self._request(self._route, background=True)

    def _request(self, route, body=None, on_success=None, *, background=False):
        # URL может совпасть после смены аккаунта или возврата к товару.
        self._version += 1
        version = self._version
        previous = self._rows if route == self._route else []
        self._route = route

        def received(rows, error):
            if version != self._version:
                return
            self._polling = None
            if error:
                if not background:
                    self._update(previous, False, error)
                return
            self._update([_review(row) for row in rows], False, "")
            if on_success is not None and version == self._version:
                on_success()

        if background:
            self._polling = version
        else:
            self._update(previous, True, "")
        self._client.request(route, received, body)


class Reviews(_ReviewList):
    saved = Signal()

    @Slot(int)
    def load(self, product_id):
        if product_id <= 0:
            self.clear()
            return
        self._request(f"/products/{product_id}/reviews")

    @Slot(int, str)
    def submit(self, rating, text):
        if self._route and not self._busy:
            self._request(self._route, {"rating": rating, "text": text}, self.saved.emit)


class MyReviews(_ReviewList):
    @Slot()
    def refresh(self):
        self._request("/me/reviews")
