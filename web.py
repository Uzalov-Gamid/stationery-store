"""Локальный запуск панели. Ключи и пароли не передаются в аргументах процесса."""

import argparse
import os
import subprocess
import sys
import webbrowser
from contextlib import ExitStack
from getpass import getpass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from store import open_store

ROOT = Path(__file__).resolve().parent


class PanelServer(ThreadingMixIn, WSGIServer):
    # Браузер может держать свободное соединение параллельно с запросом.
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        # Не записываем в журнал запросы сотрудника и содержимое фильтров.
        pass


def prepare(folder, demo):
    os.environ["LIST_PANEL_DIR"] = str(folder)
    os.environ["LIST_PANEL_DEMO"] = "1" if demo else "0"
    os.environ["DJANGO_SETTINGS_MODULE"] = "panel.settings"

    from django.core.wsgi import get_wsgi_application
    application = get_wsgi_application()
    from django.contrib.auth import get_user_model
    from django.core.management import call_command

    open_store(folder / "store.sqlite3").close()
    call_command("migrate", interactive=False, verbosity=0)
    call_command("clearsessions", verbosity=0)
    users = get_user_model().objects
    if not users.filter(is_active=True, is_staff=True).exists():
        print("Первый вход сотрудника. Имя для входа — manager.")
        while True:
            password = getpass("Задайте пароль от 8 символов (ввод скрыт) → ")
            if len(password.strip()) >= 8 and password == getpass("Повторите пароль → "):
                break
            print("Пароль слишком короткий или значения не совпали.")
        users.create_user(username="manager", password=password, is_staff=True)
    return application


def main():
    parser = argparse.ArgumentParser(description="Панель каталога «Лист»")
    parser.add_argument("--demo", action="store_true", help="временная база для показа")
    parser.add_argument("--pair", action="store_true", help="открыть также оба окна Qt")
    parser.add_argument("--no-browser", action="store_true", help="только показать адрес")
    parser.add_argument("--port", type=int, default=0, help="порт на 127.0.0.1, по умолчанию свободный")
    args = parser.parse_args()
    os.umask(0o077)
    with ExitStack() as stack:
        if args.demo:
            folder = Path(stack.enter_context(TemporaryDirectory(prefix="list-panel-")))
            print("Учебный показ. Товары и пароль сохраняются до закрытия.")
        else:
            from storage import data_folder
            folder = data_folder()
        app = prepare(folder, args.demo)
        server = stack.enter_context(make_server("127.0.0.1", args.port, app, server_class=PanelServer,
                                                  handler_class=QuietHandler))
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Лист · {url}  Вход сотрудника — manager. Остановка — Ctrl+C.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        if not args.pair:
            server.serve_forever()
            return
        command = [sys.executable, str(ROOT / "main.py"), "--pair", "--data-dir", str(folder)]
        if args.demo:
            command.append("--demo")
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with subprocess.Popen(command) as qt:
                try:
                    return qt.wait()
                except KeyboardInterrupt:
                    qt.terminate()
                    raise
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nПанель закрыта.")
