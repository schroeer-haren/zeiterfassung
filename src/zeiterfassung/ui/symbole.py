"""Zugriff auf die Symbole der Anwendung.

Die Bilder liegen als Paketdaten unter ``zeiterfassung/ressourcen``. Sie werden über
den Pfad der Datei geladen und nicht über den Arbeitsordner — sonst wären sie nach
einer Installation als Kommando nicht mehr auffindbar.
"""

from __future__ import annotations

from PySide6.QtGui import QIcon, QPainter, QPixmap

from zeiterfassung.pfade import RESSOURCEN

__all__ = ["GROESSEN", "RESSOURCEN", "app_symbol", "tray_symbol"]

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


#: Größen, in denen die Menüleisten-Fassungen vorliegen.
TRAY_GROESSEN = (18, 22, 36, 44, 66)


def tray_symbol() -> QIcon:
    """Das Symbol für Menüleiste bzw. Infobereich: die weiße Stoppuhr.

    Immer weiß — die Menüleiste ist dunkel genug, dass eine weiße Form überall
    erkennbar ist, und sie stimmt damit mit den übrigen Symbolen dort überein.

    **Warum keine Schablone (``setIsMask``):** Das wäre der systemgerechte Weg für
    macOS — das System färbt die Form dann selbst ein. Hier erwies er sich als
    unbrauchbar: Das Symbol erschien als deckende Fläche statt als Form.
    """
    symbol = QIcon()
    for kante in TRAY_GROESSEN:
        datei = RESSOURCEN / f"tray_dunkel_{kante}.png"
        if datei.exists():
            symbol.addFile(str(datei))

    if not symbol.isNull():
        return symbol

    # Ohne die abgeleitete Fassung: das Anwendungssymbol — besser als gar keines.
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
