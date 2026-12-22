"""Учётные записи покупателей в SQLite и сеансы локального сервера."""

import hashlib
import re
import secrets
import sqlite3
from threading import BoundedSemaphore, Lock


# Одновременные запросы не должны занимать всю память устройства.
_HASH_SLOTS = BoundedSemaphore(2)


class InvalidAccount(ValueError):
    """Почта или пароль не подходят по формату."""


class EmailTaken(ValueError):
    """Для указанной почты уже существует аккаунт."""


class LoginFailed(ValueError):
    """Пара почты и пароля не подошла."""


def _credentials(email: str, password: str) -> tuple[str, bytes]:
    email = email.strip().lower() if isinstance(email, str) else ""
    local, _, domain = email.partition("@")
    if (len(email) > 254 or not 1 <= len(local) <= 64
            or not re.fullmatch(r"[\w.+%-]+", local)
            or local.startswith(".") or local.endswith(".") or ".." in local
            or "." not in domain
            or any(not 1 <= len(part) <= 63 or part.startswith("-") or part.endswith("-")
                   or not part.replace("-", "").isalnum() for part in domain.split("."))):
        raise InvalidAccount("Укажите почту в формате name@example.ru.")
    if not isinstance(password, str) or not 8 <= len(password) <= 128 or not password.strip():
        raise InvalidAccount("Введите пароль длиной от 8 до 128 символов.")
    return email, password.encode("utf-8")


def _hash_password(password: bytes, salt: bytes) -> bytes:
    # https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#scrypt
    # https://docs.python.org/3.14/library/hashlib.html#hashlib.scrypt
    with _HASH_SLOTS:
        return hashlib.scrypt(password, salt=salt, n=2**15, r=8, p=3,
                              maxmem=64 * 1024 * 1024, dklen=32)


def register(db: sqlite3.Connection, email: str, password: str) -> tuple[int, str]:
    email, password_bytes = _credentials(email, password)
    salt = secrets.token_bytes(16)
    digest = _hash_password(password_bytes, salt)
    with db:
        db.execute("BEGIN IMMEDIATE")
        user_id = db.execute(
            "INSERT INTO users (name, role) VALUES ('Покупатель', 'buyer')"
        ).lastrowid
        inserted = db.execute(
            """INSERT INTO accounts (user_id, email, salt, password_hash) VALUES (?, ?, ?, ?)
               ON CONFLICT(email) DO NOTHING""",
            (user_id, email, salt, digest),
        )
        if not inserted.rowcount:
            raise EmailTaken("Эта почта уже зарегистрирована. Войдите в аккаунт.")
        return user_id, email


def login(db: sqlite3.Connection, email: str, password: str) -> tuple[int, str]:
    email, password_bytes = _credentials(email, password)
    row = db.execute(
        """SELECT a.user_id, a.salt, a.password_hash, a.blocked FROM accounts AS a
           JOIN users AS u ON u.id = a.user_id WHERE a.email = ? AND u.role = 'buyer'""",
        (email,),
    ).fetchone()
    # Для неизвестной почты вычисление и сообщение об ошибке такие же.
    digest = _hash_password(password_bytes, row["salt"] if row else secrets.token_bytes(16))
    if not row or not secrets.compare_digest(row["password_hash"], digest):
        raise LoginFailed("Неверная почта или пароль.")
    if row["blocked"]:
        raise LoginFailed("Администратор заблокировал аккаунт.")
    return row["user_id"], email


class Sessions:
    """Сеансы действуют до выхода или остановки сервера. В БД токены не попадают."""

    def __init__(self):
        self._buyers: dict[str, tuple[int, int]] = {}
        self._lock = Lock()

    def start(self, user_id: int, version: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._buyers[token] = user_id, version
        return token

    def buyer(self, token: str) -> tuple[int, int] | None:
        with self._lock:
            return self._buyers.get(token)

    def end(self, token: str):
        with self._lock:
            self._buyers.pop(token, None)
