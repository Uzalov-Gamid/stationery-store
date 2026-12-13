"""Локальное имя и избранное покупателя. В деморежиме достаточно памяти."""

import json
from pathlib import Path
from unicodedata import category

from PySide6.QtCore import (
    QCoreApplication, QIODevice, QObject, Property, QSaveFile, QTimer, Signal, Slot,
)


def _name(text):
    if not isinstance(text, str) or any(
        category(ch) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for ch in text
    ):
        raise ValueError("Уберите переносы строк и управляющие символы из имени.")
    text = " ".join(text.split())
    if len(text) > 32:
        raise ValueError("Имя может содержать до 32 символов.")
    return text


def _valid_id(value):
    return type(value) is int and 0 < value < 2**31


class CustomerPreferences(QObject):
    displayNameChanged = Signal()
    favoritesChanged = Signal()
    error = Signal(str)

    def __init__(self, path: str | Path | None = None):
        super().__init__()
        self._path = Path(path) if path is not None else None
        self._name = ""
        self._favorites = []
        self._load_error = ""
        if self._path is None:
            return

        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError
            ids = data["favorites"]
            if not isinstance(ids, list) or not all(map(_valid_id, ids)):
                raise ValueError
            self._name = _name(data["displayName"])
            self._favorites = list(dict.fromkeys(ids))
        except FileNotFoundError:
            pass
        except (OSError, KeyError, ValueError, RecursionError):
            # Сохраняем исходный файл, чтобы не потерять данные при ошибке чтения.
            self._load_error = "Не удалось прочитать профиль. Изменения не сохранены."
            if QCoreApplication.instance() is not None:
                QTimer.singleShot(0, self, lambda: self.error.emit(self._load_error))

    @Property(str, notify=displayNameChanged)
    def displayName(self):
        return self._name

    @Property("QVariantList", notify=favoritesChanged)
    def favorites(self):
        return self._favorites.copy()

    def _save(self, name, ids):
        if self._path is None:
            return True
        if self._load_error:
            self.error.emit(self._load_error)
            return False

        data = json.dumps({"displayName": name, "favorites": ids}, ensure_ascii=False)
        payload = data.encode("utf-8")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            file = QSaveFile(str(self._path))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError
            if file.write(payload) != len(payload):
                file.cancelWriting()
                raise OSError
            if not file.commit():
                raise OSError
        except OSError:
            self.error.emit("Не удалось сохранить профиль на устройстве.")
            return False
        return True

    @Slot(str, result=bool)
    def saveName(self, text):
        try:
            name = _name(text)
        except ValueError as exc:
            self.error.emit(str(exc))
            return False
        if name == self._name:
            return True
        if not self._save(name, self._favorites):
            return False
        self._name = name
        self.displayNameChanged.emit()
        return True

    @Slot(int, result=bool)
    def toggleFavorite(self, product_id):
        if not _valid_id(product_id):
            self.error.emit("Неизвестный код товара.")
            return False
        ids = self._favorites.copy()
        if product_id in ids:
            ids.remove(product_id)
        else:
            ids.append(product_id)
        if not self._save(self._name, ids):
            return False
        self._favorites = ids
        self.favoritesChanged.emit()
        return True
