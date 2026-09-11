"""Symbol in der Menüleiste beziehungsweise im Infobereich des Systems.

Eine Zeiterfassung läuft den ganzen Tag mit. Das Symbol hält sie erreichbar,
ohne dass ein Fenster im Weg steht — und es ist der einzige Weg zurück, wenn das
Fenster durch Schließen in den Hintergrund gelegt wurde.

Das Modul ist eine Zugabe: Ohne Symbol bleibt die Anwendung über das Fenster und
das Menü vollständig bedienbar. Deshalb wirft hier nichts, was nicht unbedingt
geworfen werden muss — fehlt die Bilddatei, gibt es ein Ersatzsymbol; fehlt die
Ablage des Systems, gibt es eine Meldung und sonst nichts.

**Das Symbol braucht ein Fenster mit schmaler Schnittstelle** — mehr als das
Folgende wird nicht vorausgesetzt:

* ``zeige_und_aktiviere()`` — Fenster nach vorn und in den Fokus
* ``beenden()`` — die Anwendung wirklich beenden
* ``aktionen["daten.sichern"]`` — die Aktion „Sicherung anlegen" des Fensters

Der letzte Punkt ist bewusst die Aktion des Fensters und nicht ein eigener
Aufruf: So zeigt das Symbol dieselbe Rückmeldung und denselben Fehlerdialog wie
das Menü, und es gibt nur einen Ort, an dem die Sicherung angestoßen wird.

**Zu ``showMessage``:** Sprechblasen des Betriebssystems sind unter macOS
unzuverlässig — sie erscheinen je nach Einstellung gar nicht. Wichtige Hinweise
laufen deshalb über ``bus.status_meldung`` in die Statusleiste des Fensters und
ins Protokoll; ``showMessage`` wird hier für nichts verwendet.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from zeiterfassung.konstanten import APP_NAME

__all__ = ["SYMBOLDATEI", "SYMBOLKANDIDATEN", "TraySymbol"]

_LOG = logging.getLogger(__name__)

#: Die Symboldateien liegen als Paketdaten neben dem Paket — über den Pfad dieser
#: Datei gefunden und nicht über den Arbeitsordner, sonst wären sie nach einer
#: Installation als Kommandozeilenprogramm nicht mehr auffindbar.
RESSOURCEN = Path(__file__).resolve().parent.parent / "ressourcen"

#: Das Symbol der Menüleiste: einfarbig mit transparentem Grund. Als Schablone
#: eingefärbt fügt es sich in jedes Erscheinungsbild ein.
SYMBOLDATEI = RESSOURCEN / "tray.svg"

#: Was der Reihe nach probiert wird.
#:
#: Die einfarbige Datei ist die erste Wahl. Fehlt sie — etwa weil nur die
#: gerasterten Symbole mitgeliefert wurden —, ist das allgemeine
#: Anwendungssymbol immer noch besser als ein gezeichnetes Notbild.
SYMBOLKANDIDATEN = (SYMBOLDATEI, RESSOURCEN / "icon.png")

#: Wie lange eine Meldung in der Statusleiste stehen bleibt.
MELDUNG_DAUER_MS = 8000

#: Kennung der Aktion „Sicherung anlegen" im Fenster (siehe
#: :data:`zeiterfassung.services.tastenkuerzel.STANDARD_KUERZEL`).
AKTION_SICHERN = "daten.sichern"
AKTION_EINSTELLUNGEN = "ansicht.einstellungen"


class TraySymbol(QObject):
    """Das Symbol des Systems samt seinem Menü.

    Das Objekt gehört in den GUI-Thread. :meth:`zeigen` kann mehrfach aufgerufen
    werden: Solange das Symbol steht, passiert nichts; steht es noch nicht, wird
    es erneut versucht.
    """

    def __init__(self, bus, fenster, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._bus = bus
        self._fenster = fenster
        self._symbol: QSystemTrayIcon | None = None
        # Das Menü gehört keinem Widget. Die Referenz muss deshalb hier gehalten
        # werden — sonst räumt der Speicherverwalter von Python es weg, während
        # das Symbol noch darauf zeigt.
        self._menue = self._baue_menue()

    def zeigen(self) -> None:
        """Blendet das Symbol ein.

        Ob das System überhaupt eine Ablage für Symbole hat, wird **hier** geprüft
        und nicht im Konstruktor: Direkt nach dem Start — besonders unter Linux,
        wo die Leiste erst nach der Anmeldung entsteht — meldet Qt mitunter noch
        ``False``, obwohl kurz darauf ein Symbol möglich wäre. Der Aufrufer kann
        es deshalb später erneut versuchen.
        """
        if self._symbol is not None:
            return

        if not QSystemTrayIcon.isSystemTrayAvailable():
            meldung = (
                "Das System bietet keine Ablage für ein Symbol an. Die Anwendung "
                "läuft weiter — erreichbar ist sie über ihr Fenster."
            )
            _LOG.info(meldung)
            self._bus.status_meldung.emit(meldung, MELDUNG_DAUER_MS)
            return

        symbol = QSystemTrayIcon(self._lade_symbol(), self)
        symbol.setToolTip(APP_NAME)
        symbol.setContextMenu(self._menue)
        symbol.activated.connect(self._aktiviert)
        symbol.show()
        self._symbol = symbol

    def beenden(self) -> None:
        """Blendet das Symbol aus.

        Wird beim Beenden der Anwendung aufgerufen. Ein Symbol, das der Prozess
        überlebt, bleibt als Leiche in der Menüleiste stehen und lässt sich nicht
        mehr wegklicken.
        """
        if self._symbol is None:
            return
        # Erst lösen, dann ausblenden: Umgekehrt könnte das Menü noch auf ein
        # Symbol zeigen, das gerade verschwindet.
        self._symbol.setContextMenu(None)
        self._symbol.hide()
        self._symbol = None

    @property
    def sichtbar(self) -> bool:
        """Ob das Symbol gerade steht."""
        return self._symbol is not None and self._symbol.isVisible()

    # -- Menü -----------------------------------------------------------------

    def _baue_menue(self) -> QMenu:
        """Das Menü hinter dem Symbol.

        Es ist der einzige Weg, die Anwendung zu erreichen, wenn das Fenster
        geschlossen ist — deshalb steht hier alles, was man in diesem Zustand
        braucht: öffnen, den heutigen Tag zeigen, in die Einstellungen und beenden.
        """
        menue = QMenu()
        menue.addAction(self._aktion("Fenster anzeigen", self._fenster_zeigen))
        menue.addAction(self._aktion("Heute", self._heute_zeigen))
        menue.addSeparator()
        menue.addAction(self._aktion("Einstellungen …", self._einstellungen_zeigen))
        menue.addAction(self._aktion("Sicherung anlegen", self._sichern))
        menue.addSeparator()
        menue.addAction(self._aktion("Beenden", self._beenden))
        return menue

    def _einstellungen_zeigen(self) -> None:
        """Öffnet das Fenster direkt auf der Seite der Einstellungen."""
        aktion = getattr(self._fenster, "aktionen", {}).get(AKTION_EINSTELLUNGEN)
        ausloesen = getattr(aktion, "trigger", None)
        self._fenster.zeige_und_aktiviere()
        if ausloesen is not None:
            ausloesen()
        else:
            # Ohne die Aktion bleibt es beim geöffneten Fenster — immer noch besser
            # als ein Klick, der gar nichts bewirkt.
            _LOG.warning("Die Aktion %s gibt es am Fenster nicht.", AKTION_EINSTELLUNGEN)

    def _aktion(self, text: str, handler) -> QAction:
        """Eine Menüaktion mit dem Symbol als Elternteil — sie lebt so lange wie es."""
        aktion = QAction(text, self)
        aktion.triggered.connect(handler)
        return aktion

    def _fenster_zeigen(self) -> None:
        self._fenster.zeige_und_aktiviere()

    def _heute_zeigen(self) -> None:
        """Über den Bus, nicht direkt: Das Fenster holt sich zugleich nach vorn."""
        self._bus.heute_angefordert.emit()

    def _sichern(self) -> None:
        """Löst die Aktion des Fensters aus — mit dessen Meldungen und Fehlerbild."""
        aktion = getattr(self._fenster, "aktionen", {}).get(AKTION_SICHERN)
        ausloesen = getattr(aktion, "trigger", None)
        if ausloesen is None:
            # Sollte nicht vorkommen; besser eine Erklärung als ein stummer Klick.
            _LOG.warning("Die Aktion %s gibt es am Fenster nicht.", AKTION_SICHERN)
            self._bus.status_meldung.emit(
                "Die Sicherung ist über das Menü „Datei“ erreichbar.", MELDUNG_DAUER_MS
            )
            return
        ausloesen()

    def _beenden(self) -> None:
        self._fenster.beenden()

    def _aktiviert(self, grund: QSystemTrayIcon.ActivationReason) -> None:
        """Linksklick holt das Fenster nach vorn.

        Unter macOS öffnet ein Klick auf ein Symbol mit Menü dieses Menü — die
        Aktion kommt dort also nicht an. Das ist Systemverhalten, kein Fehler;
        der Menüeintrag „Fenster anzeigen“ führt zum selben Ziel.
        """
        if grund == QSystemTrayIcon.ActivationReason.Trigger:
            self._fenster.zeige_und_aktiviere()

    # -- Symbol ---------------------------------------------------------------

    def _lade_symbol(self) -> QIcon:
        """Das Symbol der Menüleiste, notfalls ein gezeichnetes Ersatzbild."""
        symbol = QIcon()
        for datei in SYMBOLKANDIDATEN:
            if not datei.exists():
                continue
            symbol = QIcon(str(datei))
            if not symbol.isNull():
                break

        if symbol.isNull():
            _LOG.warning(
                "Keine der Symboldateien %s ließ sich laden — es wird eines gezeichnet.",
                ", ".join(str(datei) for datei in SYMBOLKANDIDATEN),
            )
            return _ersatzsymbol()

        if sys.platform == "darwin":
            # Als Schablone behandeln: macOS färbt das Bild dann passend zum
            # hellen oder dunklen Erscheinungsbild ein. Ohne das bliebe es im
            # dunklen Modus ein schwarzer Fleck auf schwarzem Grund — oder ein
            # farbiger Fremdkörper in der Menüleiste.
            symbol.setIsMask(True)
        return symbol


def _ersatzsymbol() -> QIcon:
    """Ein einfaches, gezeichnetes Ersatzsymbol.

    Es wird nur gebraucht, wenn die Bilddatei fehlt oder Qt sie nicht lesen kann.
    Die Anwendung soll dann trotzdem ein Symbole haben, statt mit einem Fehler
    stehen zu bleiben.
    """
    kante = 64
    bild = QPixmap(kante, kante)
    bild.fill(Qt.GlobalColor.transparent)

    # Unter macOS wird das Bild als Schablone eingefärbt und muss dafür schwarz
    # sein; auf den anderen Systemen muss es sich vom Hintergrund abheben.
    farbe = QColor(0, 0, 0) if sys.platform == "darwin" else QColor("#3B82F6")

    maler = QPainter(bild)
    maler.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    maler.setBrush(Qt.BrushStyle.NoBrush)
    stift = QPen(farbe, 5)
    stift.setCapStyle(Qt.PenCapStyle.RoundCap)
    stift.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    maler.setPen(stift)

    # Ein Kreis mit einem Haken darin — dieselbe Aussage wie tray.svg.
    maler.drawEllipse(7, 7, kante - 14, kante - 14)
    maler.drawLine(22, 33, 30, 41)
    maler.drawLine(30, 41, 43, 25)
    maler.end()

    symbol = QIcon(bild)
    if sys.platform == "darwin":
        symbol.setIsMask(True)
    return symbol
