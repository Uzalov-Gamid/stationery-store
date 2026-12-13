"""PyInstaller 6.22.3. Сборку запускает build-macos.py из отдельного каталога."""

import os
import sys
from pathlib import Path, PurePosixPath

scripts = Path(SPECPATH)
root = scripts.parent
data = []
for pattern in (
    "catalog.json", "gallery.json", "features.json", "details.json", "schema.sql", "demo.sql",
    "ui/*.qml", "ui/Theme.js", "assets/[1-6].svg", "assets/search.svg",
    "assets/paper/[1-6].svg", "assets/auth/apple.svg", "assets/auth/google.png",
    "assets/auth/yandex.svg",
):
    files = sorted(root.glob(pattern))
    if not files:
        raise FileNotFoundError(pattern)
    for path in files:
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Недопустимый ресурс {path.name}")
        data.append((str(path), str(path.parent.relative_to(root))))

a = Analysis(
    [str(root / "main.py")],
    datas=data,
    hiddenimports=["PySide6.QtQuick", "PySide6.QtSvg"],
    runtime_hooks=[str(scripts / "private-files.py")],
)

# Стандартный hook собирает все стили Qt Quick, примеры дизайнера и модули
# тестирования. Витрина использует стиль Basic и один набор элементов QML.
qml_dirs = {
    "QtQml", "QtQml/Models", "QtQml/WorkerScript", "QtQuick", "QtQuick/Layouts",
    "QtQuick/Window", "QtQuick/Templates", "QtQuick/Controls", "QtQuick/Controls/impl",
    "QtQuick/Controls/Basic", "QtQuick/Controls/Basic/impl",
}
frameworks = {
    "QtCore", "QtDBus", "QtGui", "QtNetwork", "QtOpenGL", "QtQml", "QtQmlMeta",
    "QtQmlModels", "QtQmlWorkerScript", "QtQuick", "QtQuickControls2",
    "QtQuickControls2Basic", "QtQuickControls2BasicStyleImpl", "QtQuickControls2Impl",
    "QtQuickLayouts", "QtQuickTemplates2", "QtSvg",
}


def runtime_file(entry):
    name, source, kind = entry
    prefix = "PySide6/Qt/"
    if kind == "SYMLINK" and name.startswith("Qt"):
        return name in frameworks
    if name.startswith(prefix + "lib/Qt"):
        return name.split("/")[3].split(".")[0] in frameworks
    if name.startswith(prefix + "qml/"):
        path = PurePosixPath(name.removeprefix(prefix + "qml/"))
        return str(path.parent) in qml_dirs and path.suffix != ".qmltypes"
    if name.startswith(prefix + "plugins/"):
        return PurePosixPath(name).name in {
            "libqcocoa.dylib", "libqoffscreen.dylib", "libqjpeg.dylib", "libqwebp.dylib",
            "libqsvg.dylib", "libqsvgicon.dylib", "libqgif.dylib",
            "libqapplenetworkinformation.dylib", "libqsecuretransportbackend.dylib",
        }
    return not name.startswith(prefix + "translations/")


# uv подставляет путь установки Python в константы sysconfig. Поменяем
# префикс только в копии для сборки, не трогая установленный интерпретатор.
pure = []
for name, source, kind in a.pure:
    if name.startswith("_sysconfigdata_"):
        local = Path(os.environ["LIST_ICON"]).parent / f"{name}.py"
        text = Path(source).read_text(encoding="utf-8").replace(sys.base_prefix, "/usr/local")
        local.write_text(text, encoding="utf-8")
        source = str(local)
    pure.append((name, source, kind))
pyz = PYZ(pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="List", console=False,
          target_arch="arm64", upx=False)
coll = COLLECT(exe, list(filter(runtime_file, a.binaries)), list(filter(runtime_file, a.datas)),
               name="List", upx=False)
app = BUNDLE(
    coll, name="List.app", bundle_identifier="com.uzalovgamid.stationery-store",
    icon=os.environ["LIST_ICON"], version=os.environ["LIST_VERSION"],
    info_plist={"CFBundleVersion": os.environ["LIST_VERSION"], "CFBundleDisplayName": "Лист",
                "LSMinimumSystemVersion": os.environ["LIST_MIN_OS"]},
)
