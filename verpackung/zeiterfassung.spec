# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller-Rezept für die Zeiterfassung.

Gebaut wird über den Einrichtungsbefehl::

    uv run zeiterfassung-einrichten

Von Hand ginge auch::

    uv run pyinstaller verpackung/zeiterfassung.spec --noconfirm

**Eine Datei für alle drei Systeme.** Die Unterschiede stecken in
``sys.platform``-Abfragen, nicht in getrennten Rezepten. Sonst müssten drei
Fassungen gepflegt werden, und die beiden nicht gebauten veralten still.

Gebaut wird **onedir**, nicht onefile. Der Unterschied ist im Betrieb spürbar:
Bei ``onefile`` entpackt sich das Programm bei *jedem* Start in einen
temporären Ordner. Bei einer Anwendung mit Menüleistensymbol und globalem
Kürzel verzögert das genau die ersten Sekunden nach dem Anmelden — und ein
Kürzel, das dann noch nicht greift, ist ein Fehler, den man schwer findet.

Alle Pfade hängen an ``SPECPATH``, dem Ordner dieser Datei. Sonst lieferte
derselbe Aufruf aus einem anderen Arbeitsverzeichnis ein anderes Ergebnis.
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

PROJEKT = Path(SPECPATH).parent
RESSOURCEN = PROJEKT / "src" / "zeiterfassung" / "ressourcen"
EINSTIEG = PROJEKT / "src" / "zeiterfassung" / "__main__.py"

#: Name des Programms und des Bündels. Muss zu ``konstanten.APP_NAME`` passen:
#: Der Autostart-Eintrag und das Bündel tragen denselben Namen.
APP_NAME = "Zeiterfassung"

#: Kennung in umgekehrter Domain-Schreibweise — dieselbe wie in
#: ``konstanten.BUNDLE_ID``. Sie steht in der ``Info.plist`` und muss dort
#: bleiben: Das System erkennt eine aktualisierte Fassung sonst als andere
#: Anwendung, und die Bedienungshilfen-Freigabe geht verloren.
BUNDLE_ID = "de.zeiterfassung.app"

VERSION = "0.1.0"

# -- Paketdaten --------------------------------------------------------------

# Die Symbole liegen unter ``src/zeiterfassung/ressourcen``. Dieser Aufruf
# spiegelt den Ordner ins Bündel — genau dorthin, wo ``pfade.RESSOURCEN`` sie
# sucht. Weil ``__file__`` auch im Bündel auf die richtige Stelle zeigt, braucht
# der Quelltext dafür keine Fallunterscheidung.
datas = collect_data_files("zeiterfassung")

# ``holidays`` braucht zwei Arten von Nachhilfe, die die Importanalyse nicht
# sieht — beides ist erst im gebündelten Programm zu merken:
#
# 1. Die Länder werden zur Laufzeit über ``importlib`` geladen. Ohne die
#    Untersammlung fehlt jedes einzelne Land, und der Fehler tritt erst beim
#    Aufruf auf.
# 2. Die Übersetzungen der Feiertagsnamen liegen als ``.mo``-Dateien bei. Fehlen
#    sie, bleiben die Namen englisch — und zwar **still**, weil der Aufruf in
#    einem ``try`` steht und auf die Vorgabe zurückfällt.
datas += collect_data_files("holidays")
hiddenimports = collect_submodules("holidays.countries")

# -- Was nicht mitkommt ------------------------------------------------------

# Qt bringt viel mit, das diese Anwendung nicht anfasst. Der wichtigste Hebel
# ist aber nicht diese Liste, sondern die Nachfilterung weiter unten.
excludes = [
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickControls2",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickTest",
    "PySide6.QtDesigner",
    "PySide6.QtUiTools",
    "PySide6.QtHelp",
    "PySide6.QtSql",
    "PySide6.QtTest",
    # Andere Qt-Bindungen: PyInstaller bricht den Bau ab, wenn mehrere im selben
    # Prozess liegen.
    "PyQt5",
    "PyQt6",
    "PySide2",
    "tkinter",
    "lib2to3",
]

# ``pynput`` sammelt seinen Plattform-Rücken über einen Haken ein — also alle,
# auch die fremden. Die ziehen sonst Xlib beziehungsweise win32 mit herein.
_FREMDE_RUECKEN = {
    "darwin": ("_xorg", "_win32", "_uinput"),
    "win32": ("_xorg", "_darwin", "_uinput"),
}.get(sys.platform, ("_darwin", "_win32"))

excludes += [
    f"pynput.{geraet}.{ruecken}"
    for geraet in ("keyboard", "mouse")
    for ruecken in _FREMDE_RUECKEN
]

a = Analysis(
    [str(EINSTIEG)],
    pathex=[str(PROJEKT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# -- Nachfilter --------------------------------------------------------------

# Qt liefert Übersetzungen für über vierzig Sprachen mit. Die Anwendung ist
# deutsch; alles andere ist Ballast von mehreren Megabyte.
_BEHALTENE_UEBERSETZUNGEN = (
    "qtbase_de.qm",
    "qtbase_en.qm",
    "qt_de.qm",
    "qt_en.qm",
)
# Werkzeug-Plugins für Designer, QML-Werkzeuge und Ähnliches laufen hier nie.
_UNGEBRAUCHTE_ORDNER = (
    "PySide6/Qt/translations/",
    "PySide6/Qt/plugins/designer/",
    "PySide6/Qt/plugins/qmltooling/",
    "PySide6/Qt/plugins/qmllint/",
)


#: Sprachen, deren Übersetzungen mitkommen. Die Anwendung ist deutsch; Englisch
#: bleibt als Rückfall, falls ein Name im Deutschen fehlt.
_BEHALTENE_SPRACHEN = ("de", "en")


def _behalten(eintrag: tuple) -> bool:
    ziel = eintrag[0]

    # ``holidays`` liefert Übersetzungen für alle Sprachen mit — gemessen 718
    # Dateien. Gebraucht wird Deutsch.
    if "holidays/locale/" in ziel:
        teile = ziel.split("holidays/locale/", 1)[1].split("/")
        return bool(teile) and teile[0] in _BEHALTENE_SPRACHEN

    if not ziel.startswith(_UNGEBRAUCHTE_ORDNER):
        return True
    if "/translations/" in ziel:
        return ziel.rsplit("/", 1)[-1] in _BEHALTENE_UEBERSETZUNGEN
    return False


# ``platforms/``, ``styles/``, ``imageformats/`` und ``iconengines/`` bleiben
# unangetastet: Ohne ``platforms/`` startet die Oberfläche gar nicht, ohne
# ``imageformats/`` und ``iconengines/`` blieben die Symbole leer.
a.datas = [eintrag for eintrag in a.datas if _behalten(eintrag)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # Kein UPX: Komprimierte Programme bestehen die Prüfung von ``codesign``
    # nicht — und eine Signatur ist auf Apple Silicon Pflicht.
    upx=False,
    # Kein Konsolenfenster. Unter Windows wäre sonst beim Start eines zu sehen.
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

if sys.platform == "darwin":
    # Das Bündel entsteht nur zusammen mit ``console=False``. Die ``Info.plist``
    # bekommt nur, was gebraucht wird:
    #
    # ``NSHighResolutionCapable`` — ohne diesen Schlüssel zeichnet macOS die
    # Oberfläche nicht in voller Auflösung, sie wäre sichtbar unscharf.
    #
    # ``LSUIElement`` wird **nicht** gesetzt. Es würde die Anwendung dauerhaft
    # aus der Ablage nehmen — und genau das soll sie zur Laufzeit selbst
    # entscheiden: sichtbar bei offenem Fenster, verborgen sonst
    # (``system/fenster.py``).
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=str(RESSOURCEN / "icon.icns"),
        bundle_identifier=BUNDLE_ID,
        version=VERSION,
        info_plist={
            "NSPrincipalClass": "NSApplication",
            "NSHighResolutionCapable": True,
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSApplicationCategoryType": "public.app-category.productivity",
        },
    )
