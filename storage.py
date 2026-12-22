"""Общая папка витрины и управления магазином."""

import os
import re
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def _data_root() -> Path:
    # Общий путь для веб-панели и клиента. Для запуска панели Qt не нужен.
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support"
    if sys.platform == "win32":
        return Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local")
    return Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")


def _publish(source: Path, folder: Path):
    # Жёсткая ссылка публикует только готовый файл. При одновременном запуске
    # второй процесс не сможет заменить базу или профиль первого.
    source.chmod(0o600)
    try:
        (folder / source.name).hardlink_to(source)
    except FileExistsError:
        pass


def data_folder() -> Path:
    """При первом запуске перенести копию магазина v4 в отдельную папку."""
    root = _data_root()
    folder = root / "StationeryStoreV5"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    old = root / "StationeryStore" / "store.sqlite3"
    if (folder / old.name).exists() or not old.is_file():
        return folder

    with TemporaryDirectory(dir=folder) as directory:
        stage = Path(directory)
        snapshot = stage / old.name
        with closing(sqlite3.connect(old.as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(snapshot)) as dst:
                src.backup(dst)
        for profile in old.parent.glob("customer*.json"):
            if (re.fullmatch(r"customer(?:-[0-9]+)?\.json", profile.name)
                    and not profile.is_symlink() and profile.is_file()):
                copy = stage / profile.name
                shutil.copyfile(profile, copy)
                _publish(copy, folder)
        _publish(snapshot, folder)
    return folder
