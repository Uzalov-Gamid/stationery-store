"""Смена пользователя, изоляция профилей и работа с локальным сервером."""

import json
import unittest
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QGuiApplication

from client import StoreClient, local_service
from session import Session


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(spec=StoreClient)
        self.session = Session(self.client)

    def respond(self, route, data=None, error=None):
        path, callback, body = self.client.request.call_args.args
        self.assertEqual(path, route)
        self.assertTrue(self.session.busy)
        if route == "/logout":
            self.assertEqual(body, {})
        else:
            self.assertEqual(set(body), {"email", "password"})
        callback(data, error)
        self.assertFalse(self.session.busy)

    def sign_in(self, user_id):
        email = f"buyer{user_id}@example.org"
        token = token_urlsafe()
        self.session.login(email, token_urlsafe())
        self.respond("/login", {"id": user_id, "email": email, "token": token})
        self.assertTrue(self.session.authenticated)
        self.assertEqual(self.session.email, email)
        self.client.set_session_token.assert_called_with(token)

    def sign_out(self):
        self.session.logout()
        self.respond("/logout", {})
        self.assertFalse(self.session.authenticated)
        self.assertEqual(self.session.email, "")
        self.client.set_session_token.assert_called_with(None)

    def test_guest_and_two_demo_accounts_retain_separate_preferences(self):
        session = self.session
        self.assertTrue(session.demo)
        self.assertFalse(session.authenticated)
        events = []
        session.signedIn.connect(lambda: events.append(session.email))
        session.signedOut.connect(lambda: events.append(None))
        session.guest()
        self.assertTrue(session.authenticated)
        guest = session.profile
        guest.saveName("Гость")
        guest.toggleFavorite(4)
        session.logout()
        self.client.request.assert_not_called()
        self.assertEqual(events, ["", None])
        self.sign_in(3)
        self.assertEqual(session.profile.displayName, "")
        session.profile.saveName("Маша")
        session.profile.toggleFavorite(2)
        self.sign_out()
        self.sign_in(4)
        self.assertEqual(session.profile.favorites, [])
        session.profile.saveName("Пётр")
        self.sign_out()
        self.sign_in(3)
        self.assertEqual(session.profile.displayName, "Маша")
        self.assertEqual(session.profile.favorites, [2])
        self.sign_out()
        session.guest()
        self.assertIs(session.profile, guest)
        self.assertEqual(guest.favorites, [4])

    def test_reopening_keeps_original_guest_file_and_only_profile_fields(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        path = folder / "customer.json"
        path.write_text('{"displayName":"Анна","favorites":[1]}', encoding="utf-8")
        self.session = Session(self.client, path)
        self.assertFalse(self.session.demo)
        self.assertEqual(self.session.profile.displayName, "Анна")
        self.sign_in(3)
        self.session.profile.saveName("Яна")
        self.session.profile.toggleFavorite(9)
        self.sign_out()
        self.session = Session(self.client, path)
        self.assertEqual(self.session.profile.favorites, [1])
        self.sign_in(3)
        self.assertEqual(self.session.profile.displayName, "Яна")
        self.assertEqual(self.session.profile.favorites, [9])
        for file in folder.iterdir():
            self.assertEqual(set(json.loads(file.read_text(encoding="utf-8"))),
                             {"displayName", "favorites"})

    def test_pending_login_blocks_double_submit_and_failed_login_can_retry(self):
        session = self.session
        session.login("name@example.org", token_urlsafe())
        session.guest()
        session.register("name@example.org", token_urlsafe())
        self.client.request.assert_called_once()
        self.respond("/login", error="Проверьте почту или пароль.")
        self.assertFalse(session.authenticated)
        self.assertTrue(session.error)
        self.client.set_session_token.assert_not_called()
        session.clearError()
        self.assertEqual(session.error, "")
        self.sign_in(3)

    def test_profile_errors_are_forwarded_and_logout_always_clears_local_account(self):
        messages = []
        self.session.message.connect(messages.append)
        guest = self.session.profile
        self.sign_in(3)
        self.session.profile.saveName("Я" * 33)
        self.assertEqual(len(messages), 1)
        self.session.logout()
        self.respond("/logout", error="Нет связи.")
        self.assertEqual(len(messages), 2)
        self.assertFalse(self.session.authenticated)
        self.assertIs(self.session.profile, guest)
        self.assertEqual(self.session.email, "")
        self.client.set_session_token.assert_called_with(None)


class SessionNetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication(["test", "-platform", "offscreen"])

    def test_register_logout_and_login_on_the_same_client(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        url, buyer, _ = self.enterContext(local_service(folder / "shop.db"))
        client = StoreClient(url, buyer)
        session = Session(client)
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        session.busyChanged.connect(lambda: None if session.busy else loop.quit())

        def wait():
            timer.start(8000)
            loop.exec()
            timer.stop()
            self.assertFalse(session.busy)
            self.assertEqual(session.error, "")

        session.guest()
        stale = Mock()
        client.request("/orders", stale)
        session.logout()
        password = token_urlsafe()
        session.register(" User@Example.org ", password)
        wait()
        self.assertTrue(session.authenticated)
        self.assertEqual(session.email, "user@example.org")
        session.profile.toggleFavorite(12)
        session.logout()
        wait()
        self.assertFalse(session.authenticated)
        self.assertEqual(session.profile.favorites, [])
        session.login("user@example.org", password)
        wait()
        self.assertTrue(session.authenticated)
        self.assertEqual(session.profile.favorites, [12])
        stale.assert_not_called()
