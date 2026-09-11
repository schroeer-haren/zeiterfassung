"""Zugriff auf die Symbole der Anwendung.

Die Bilder liegen als Paketdaten unter ``zeiterfassung/ressourcen``. Sie werden über
den Pfad der Datei geladen und nicht über den Arbeitsordner — sonst wären sie nach
einer Installation als Kommando nicht mehr auffindbar.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QIcon, QPainter, QPixmap

RESSOURCEN = Path(__file__).resolve().parent.parent / "ressourcen"

#: Die Größen, die Qt beim Laden eines Symbols durchprobiert. Werden alle
#: mitgegeben, wählt Qt je nach Bildschirm und Verwendung die passende aus —
#: auf einem Bildschirm mit hoher Pixeldichte etwa die doppelt aufgelöste.
GROESSEN = (16, 24, 32, 48, 64, 128, 256, 512, 1024)


def app_symbol() -> QIcon:
    """Das Anwendungssymbol für Fenster, Taskleiste und Ablage."""
    symbol = QIcon()
    for kante in GROESSEN:
        datei = RESSOURCEN / f"icon_{kante}.png"
        if datei.exists():
            symbol.addFile(str(datei))

    if symbol.isNull():
        # Lieber ein schlichtes Ersatzsymbol als gar keines — die Anwendung soll
        # auch dann starten, wenn die Bilddateien fehlen.
        symbol = _ersatzsymbol()
    return symbol


#: Größen der hellen Fassung für Windows und Linux.
TRAY_GROESSEN = (16, 22, 24, 32, 44, 48, 64)


def tray_symbol() -> QIcon:
    """Das Symbol für Menüleiste bzw. Infobereich.

    **Auf macOS** wird eine Schablone geladen: eine schwarz-weiße Form mit
    Alphakanal, die das System selbst einfärbt — schwarz im hellen Erscheinungsbild,
    weiß im dunklen. Der Dateiname endet deshalb auf ``Template``; das ist die
    Vereinbarung, an der macOS eine Schablone erkennt. Ohne sie bliebe das Symbol
    immer schwarz und wäre im dunklen Erscheinungsbild nicht zu sehen. Qt zieht die
    ``@2x``- und ``@3x``-Fassungen für Bildschirme hoher Dichte von selbst heran.

    **Auf Windows und Linux** gibt es keine Schablonen. Dort ist der Infobereich
    meist dunkel, weshalb die helle Fassung derselben Form geladen wird.

    Die Form stammt aus dem Anwendungslogo und wird von
    ``werkzeuge/erzeuge_icons.py`` abgeleitet.
    """
    import sys

    if sys.platform == "darwin":
        symbol = _lade_template()
        if not symbol.isNull():
            return symbol
    else:
        symbol = _lade_hell()
        if not symbol.isNull():
            return symbol

    # Ohne die abgeleitete Fassung: das Anwendungssymbol — besser als gar keines.
    return app_symbol()


def _lade_template() -> QIcon:
    """Die Schablone für die macOS-Menüleiste."""
    basis = RESSOURCEN / "trayTemplate.png"
    if not basis.exists():
        return QIcon()

    symbol = QIcon(str(basis))
    # Zusätzlich kennzeichnen: Dann behandelt Qt das Bild auch dann als Schablone,
    # wenn die Datei einmal anders heißt.
    symbol.setIsMask(True)
    return symbol


def _lade_hell() -> QIcon:
    """Die helle Fassung für den Infobereich unter Windows und Linux."""
    symbol = QIcon()
    for kante in TRAY_GROESSEN:
        datei = RESSOURCEN / f"tray_hell_{kante}.png"
        if datei.exists():
            symbol.addFile(str(datei))
    return symbol


def _ersatzsymbol() -> QIcon:
    """Ein einfaches Ersatzsymbol, falls die Bilddateien fehlen."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor

    kante = 64
    bild = QPixmap(kante, kante)
    bild.fill(Qt.GlobalColor.transparent)

    maler = QPainter(bild)
    maler.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    maler.setBrush(QColor("#3B82F6"))
    maler.setPen(Qt.PenStyle.NoPen)
    maler.drawEllipse(4, 4, kante - 8, kante - 8)
    maler.end()

    return QIcon(bild)
