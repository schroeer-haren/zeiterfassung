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


def tray_symbol() -> QIcon:
    """Das Symbol für die Menüleiste.

    Auf macOS wird das Anwendungssymbol als Schablone verwendet: Die Menüleiste
    stellt Symbole einfarbig dar, und ein farbiges Bild würde dort als Fremdkörper
    wirken. Als Schablone eingefärbt fügt es sich in jedes Erscheinungsbild ein.
    """
    import sys

    if sys.platform == "darwin":
        symbol = app_symbol()
        if not symbol.isNull():
            # Als Schablone behandeln: macOS färbt das Symbol dann passend zum
            # hellen oder dunklen Erscheinungsbild ein.
            symbol.setIsMask(True)
        return symbol
    return app_symbol()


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
