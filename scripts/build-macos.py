"""Сборка «Лист» для Apple Silicon. Запуск из корня проекта через uv.

uv venv --managed-python --python 3.14.10 /tmp/list-env
uv pip install --python /tmp/list-env/bin/python -r requirements.txt pyinstaller==6.22.3
/tmp/list-env/bin/python -B scripts/build-macos.py /tmp/list-release

Нужны macOS 26, инструменты Xcode Command Line Tools и сеть для текстов лицензий.
Каталог результата должен быть новым и находиться за пределами репозитория.
"""

import argparse
import hashlib
import io
import marshal
import os
import platform
import shutil
import subprocess
import sys
import sysconfig
import tarfile
from importlib.metadata import files, version
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from PyInstaller.archive.readers import CArchiveReader
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"
RELEASE = f"List-{VERSION}-macOS-arm64"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def icon(folder):
    source = QSvgRenderer(str(ROOT / "assets/app-icon.svg"))
    if not source.isValid():
        raise ValueError("Повреждён исходник значка")
    images = folder / "List.iconset"
    images.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            side = size * scale
            image = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
            image.fill(0)
            with QPainter(image) as painter:
                source.render(painter)
            suffix = "@2x" if scale == 2 else ""
            if not image.save(str(images / f"icon_{size}x{size}{suffix}.png")):
                raise RuntimeError("Не удалось сохранить значок")
    target = folder / "List.icns"
    run("iconutil", "-c", "icns", "-o", target, images)
    return target


def fetch(url, expected):
    with urlopen(url, timeout=40) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Контрольная сумма не совпадает — {url}")
    return data


def licenses(folder):
    folder.mkdir()
    shutil.copyfile(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", folder / "Python.txt")
    license_file = next(p for p in files("pyinstaller") if p.name == "COPYING.txt")
    shutil.copyfile(license_file.locate(), folder / "PyInstaller.txt")
    qt = "https://raw.githubusercontent.com/qt/qtbase/v6.12.1/LICENSES/"
    for name, digest in (
        ("LGPL-3.0-only.txt", "da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768"),
        ("GPL-3.0-only.txt", "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903"),
    ):
        (folder / name).write_bytes(fetch(qt + name, digest))
    # Из архива сборки CPython берём только уведомления о лицензиях зависимостей.
    source = fetch(
        "https://codeload.github.com/astral-sh/python-build-standalone/tar.gz/refs/tags/20261110",
        "63b8166347616283ee6d3ed449e957bc71b65368bc60945d21ab957e6fcaee49",
    )
    with tarfile.open(fileobj=io.BytesIO(source)) as archive:
        for entry in archive:
            path = Path(entry.name)
            if entry.isfile() and len(path.parts) == 2 and path.name.startswith("LICENSE"):
                (folder / f"Python-{path.name}").write_bytes(archive.extractfile(entry).read())
    shutil.copyfile(ROOT / "scripts/notices.txt", folder / "README.txt")


def verify(folder):
    app = folder / "List.app"
    run("codesign", "--verify", "--deep", "--strict", app)
    run("lipo", app / "Contents/MacOS/List", "-verify_arch", "arm64")
    private = (os.fsencode(Path.home()) + b"/", os.fsencode(ROOT), os.fsencode(sys.prefix))

    def check_bytes(name, data):
        if any(value in data for value in private):
            raise ValueError(f"Локальный путь в файле — {name}")

    # Код Python внутри исполняемого файла сжат отдельно, как и стандартная библиотека.
    bundle = CArchiveReader(str(app / "Contents/MacOS/List"))
    for name in bundle.toc:
        if name != "PYZ.pyz":
            check_bytes(name, bundle.extract(name))
    modules = bundle.open_embedded_archive("PYZ.pyz")
    for name in modules.toc:
        check_bytes(name, marshal.dumps(modules.extract(name)))
    with ZipFile(app / "Contents/Resources/base_library.zip") as base:
        for name in base.namelist():
            check_bytes(name, base.read(name))
    for path in folder.rglob("*"):
        if path.is_symlink():
            if path.readlink().is_absolute() or not path.resolve(strict=True).is_relative_to(app):
                raise ValueError(f"Ссылка за пределы приложения — {path}")
        elif path.is_file():
            if (path.suffix in {".db", ".sqlite", ".sqlite3", ".log", ".py", ".md"}
                    or path.name.startswith(("customer", ".env", ".DS_Store"))):
                raise ValueError(f"Лишний файл — {path}")
            check_bytes(path, path.read_bytes())


def smoke(folder, home, demo):
    home.mkdir()
    executable = folder / ("demo.command" if demo else "List.app/Contents/MacOS/List")
    env = dict(os.environ, HOME=str(home), CFFIXED_USER_HOME=str(home), TMPDIR=str(home),
               QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
               QML_IMPORT_TRACE="1", QT_DEBUG_PLUGINS="1")
    log = home / "launch.log"
    with log.open("wb") as stream:
        with subprocess.Popen([executable], cwd=home, stdout=stream, stderr=stream, env=env) as app:
            try:
                app.wait(4)
                raise RuntimeError(f"Окно закрылось при запуске. См. {log}")
            except subprocess.TimeoutExpired:
                app.terminate()
    output = log.read_text(encoding="utf-8", errors="replace")
    if ('Main.qml "QtQuick.Controls"' not in output or 'libqsvg.dylib" loaded library' not in output
            or "QQmlApplicationEngine failed" in output or "ReferenceError:" in output):
        raise RuntimeError(f"Проверьте загрузку QML и SVG в {log}")
    database = home / "Library/Application Support/StationeryStoreV5/store.sqlite3"
    if database.exists() == demo:
        raise RuntimeError("Неверное расположение БД магазина")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output.resolve()
    if (sys.platform != "darwin" or platform.machine() != "arm64"
            or platform.python_version() != "3.14.10" or version("pyinstaller") != "6.22.3"
            or version("PySide6-Essentials") != "6.12.1"):
        parser.error("Нужны macOS arm64, Python 3.14.10, PyInstaller 6.22.3 и PySide6 6.12.1")
    if out.exists() or out.is_relative_to(ROOT):
        parser.error("Выберите новый каталог за пределами рабочего дерева")
    package = out / RELEASE
    package.mkdir(parents=True)
    env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(out / "cache"),
               PYTHONDONTWRITEBYTECODE="1", LIST_ICON=str(icon(out)),
               LIST_VERSION=VERSION, LIST_MIN_OS="26.0")
    run(sys.executable, "-B", "-m", "PyInstaller", "--workpath", out / "work",
        "--distpath", out / "dist", ROOT / "scripts/list.spec", cwd=ROOT, env=env)
    run("ditto", "--norsrc", out / "dist/List.app", package / "List.app")
    launch = package / "demo.command"
    launch.write_text('#!/bin/zsh -f\nexec "${0:A:h}/List.app/Contents/MacOS/List" --demo --pair\n')
    launch.chmod(0o755)
    licenses(package / "Licenses")
    archive = out / f"{RELEASE}.zip"
    run("ditto", "-c", "-k", "--norsrc", "--keepParent", package, archive)
    run("unzip", "-tq", archive)
    run("ditto", "-x", "-k", archive, out / "check")
    checked = out / "check" / RELEASE
    verify(checked)
    smoke(checked, out / "buyer", False)
    smoke(checked, out / "demo", True)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{checksum}  {archive.name}\n")
    print(f"Готово — {archive}\nSHA-256 {checksum}")


if __name__ == "__main__":
    main()
