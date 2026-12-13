"""Проверки модели QML с управляемым порядком ответов клиента."""

import unittest
from datetime import datetime, timezone
from unittest.mock import Mock

from reviews import Reviews


OTHER = {
    "rating": 4, "text": "Тонкая линия.", "mine": False,
    "created_at": "2026-12-12 23:30:00",
}
MINE = {
    "rating": 5, "text": "Быстро сохнет.", "mine": True,
    "created_at": "2026-12-13 12:00:00",
}


class ReviewModelTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.model = Reviews(self.client)
        self.saved = Mock()
        self.model.saved.connect(self.saved)

    def request(self, product_id, body=None):
        route, callback, payload = self.client.request.call_args.args
        self.assertEqual(route, f"/products/{product_id}/reviews")
        self.assertEqual(payload, body)
        self.assertTrue(self.model.busy)
        self.assertEqual(self.model.error, "")
        return callback

    def test_load_displays_local_date_and_preserves_original_fields(self):
        self.model.load(7)
        self.request(7)([OTHER], None)
        local = datetime(2026, 12, 12, 23, 30, tzinfo=timezone.utc).astimezone()
        self.assertEqual(self.model.rows, [OTHER | {"dateLabel": local.strftime("%d.%m.%Y")}])
        self.assertFalse(self.model.busy)
        self.saved.assert_not_called()

    def test_submit_once_and_use_server_rows_after_save(self):
        self.model.submit(5, "Товар ещё не выбран.")
        self.client.request.assert_not_called()
        self.model.load(7)
        self.model.submit(5, "Ещё загружается.")
        self.request(7)([OTHER], None)
        self.model.submit(5, "Быстро сохнет.")
        self.model.submit(5, "Повторное нажатие.")
        self.assertEqual(self.client.request.call_count, 2)
        self.request(7, {"rating": 5, "text": "Быстро сохнет."})([MINE, OTHER], None)
        self.assertEqual([row["mine"] for row in self.model.rows], [True, False])
        self.assertFalse(self.model.busy)
        self.saved.assert_called_once_with()

    def test_error_preserves_rows_and_clears_on_retry(self):
        self.model.load(9)
        self.request(9)([OTHER], None)
        self.model.submit(4, "")
        self.request(9, {"rating": 4, "text": ""})(None, "Введите текст отзыва.")
        self.assertEqual(self.model.error, "Введите текст отзыва.")
        self.assertEqual(self.model.rows[0]["text"], OTHER["text"])
        self.assertFalse(self.model.busy)
        self.saved.assert_not_called()
        self.model.submit(5, MINE["text"])
        self.request(9, {"rating": 5, "text": MINE["text"]})([MINE, OTHER], None)
        self.saved.assert_called_once_with()

    def test_old_get_and_post_cannot_change_another_product(self):
        self.model.load(7)
        self.request(7)([OTHER], None)
        self.model.submit(5, MINE["text"])
        old_post = self.request(7, {"rating": 5, "text": MINE["text"]})
        self.model.load(8)
        self.assertEqual(self.model.rows, [])
        old_get = self.request(8)
        self.model.load(7)
        old_post([MINE, OTHER], None)
        self.saved.assert_not_called()
        self.assertEqual(self.model.rows, [])
        self.request(7)([MINE], None)
        old_get(None, "Задержка сети.")
        self.assertEqual(self.model.error, "")
        self.assertEqual(self.model.rows[0]["text"], MINE["text"])
        self.assertFalse(self.model.busy)

    def test_reset_ignores_pending_load_and_disables_post(self):
        self.model.load(8)
        late = self.request(8)
        self.model.load(0)
        late([OTHER], None)
        self.model.submit(5, MINE["text"])
        self.client.request.assert_called_once()
        self.assertFalse(self.model.busy)
        self.assertEqual(self.model.rows, [])
