"""Общая папка витрины и управления магазином."""

import re
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QStandardPaths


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
    root = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation))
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
