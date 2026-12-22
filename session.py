"""Вход покупателя и выбор его локальных настроек для витрины."""

from pathlib import Path

from PySide6.QtCore import QObject, Property, Signal, Slot

from preferences import CustomerPreferences


class Session(QObject):
    authenticatedChanged = Signal()
    busyChanged = Signal()
    errorChanged = Signal()
    emailChanged = Signal()
    profileChanged = Signal()
    signedIn = Signal()
    signedOut = Signal()
    message = Signal(str)

    def __init__(self, client, profile_path=None, parent=None):
        super().__init__(parent)
        self._client = client
        client.sessionExpired.connect(self._expire)
        self._path = Path(profile_path) if profile_path is not None else None
        self._profiles = {}
        self._profile = self._preferences(None)
        self._authenticated = False
        self._busy = False
        self._error = ""
        self._email = ""

    def _preferences(self, user_id):
        # У гостя остаётся прежний customer.json. В деморежиме все профили в памяти.
        if user_id not in self._profiles:
            path = self._path
            if path is not None and user_id is not None:
                path = path.with_stem(f"{path.stem}-{user_id}")
            profile = CustomerPreferences(path)
            profile.setParent(self)
            profile.error.connect(self.message)
            self._profiles[user_id] = profile
        return self._profiles[user_id]

    @Property(bool, constant=True)
    def demo(self):
        return self._path is None

    @Property(bool, notify=authenticatedChanged)
    def authenticated(self):
        return self._authenticated

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    @Property(str, notify=errorChanged)
    def error(self):
        return self._error

    @Property(str, notify=emailChanged)
    def email(self):
        return self._email

    @Property(QObject, notify=profileChanged)
    def profile(self):
        return self._profile

    def _status(self, busy, error=""):
        old_busy, old_error = self._busy, self._error
        self._busy, self._error = busy, error
        if old_error != error:
            self.errorChanged.emit()
        if old_busy != busy:
            self.busyChanged.emit()

    @Slot()
    def clearError(self):
        self._status(self._busy)

    def _switch(self, authenticated, *, user_id=None, email="", token=None):
        old_profile, old_email = self._profile, self._email
        self._client.set_session_token(token)
        self._profile = self._preferences(user_id)
        self._authenticated = authenticated
        self._email = email
        self._status(False)
        if old_profile is not self._profile:
            self.profileChanged.emit()
        if old_email != email:
            self.emailChanged.emit()
        self.authenticatedChanged.emit()
        if authenticated:
            self.signedIn.emit()
        else:
            self.signedOut.emit()

    def _expire(self, reason):
        if self._authenticated and self._email:
            self._switch(False)
            self._status(False, reason)

    def _sign_in(self, route, email, password):
        if self._busy or self._authenticated:
            return

        def received(account, error):
            if error:
                self._status(False, error)
                return
            if (not isinstance(account, dict)
                    or type(account.get("id")) is not int or account["id"] <= 0
                    or not isinstance(account.get("email"), str) or not account["email"]
                    or not isinstance(account.get("token"), str) or not account["token"]
                    or not account["token"].isascii() or not account["token"].isprintable()):
                self._status(False, "Магазин не подтвердил вход. Повторите попытку.")
                return
            self._switch(True, user_id=account["id"], email=account["email"],
                         token=account["token"])

        self._status(True)
        self._client.request(route, received, {"email": email.strip(), "password": password})

    @Slot(str, str)
    def login(self, email, password):
        self._sign_in("/login", email, password)

    @Slot(str, str)
    def register(self, email, password):
        self._sign_in("/register", email, password)

    @Slot()
    def guest(self):
        if not self._busy and not self._authenticated:
            self._switch(True)

    @Slot()
    def logout(self):
        if self._busy or not self._authenticated:
            return
        if not self._email:
            self._switch(False)
            return

        def received(_, error):
            # Не оставляем данные аккаунта в окне при потере связи с сервером.
            self._switch(False)
            if error:
                self.message.emit("Вы вышли на устройстве. Сервер не подтвердил выход.")

        self._status(True)
        self._client.request("/logout", received, {})
