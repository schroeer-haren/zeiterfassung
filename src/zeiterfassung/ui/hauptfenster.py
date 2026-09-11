"""Das Hauptfenster mit den Reitern der Anwendung."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.konstanten import APP_NAME
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.einstellungen_ansicht import EinstellungenAnsicht
from zeiterfassung.ui.projekt_ansicht import ProjektAnsicht
from zeiterfassung.ui.tag_ansicht import TagAnsicht


class Platzhalter(QWidget):
    """Vorläufiger Reiterinhalt, bis die eigentliche Ansicht steht."""

    def __init__(self, titel: str, hinweis: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        ueberschrift = QLabel(titel)
        schrift = ueberschrift.font()
        schrift.setPointSize(schrift.pointSize() + 4)
        schrift.setBold(True)
        ueberschrift.setFont(schrift)
        ueberschrift.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(ueberschrift)
        if hinweis:
            text = QLabel(hinweis)
            text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text.setEnabled(False)
            layout.addWidget(text)


class Hauptfenster(QMainWindow):
    """Fenster mit den Reitern: Heute, Woche, Projekte, Statistik, Einstellungen."""

    def __init__(
        self,
        kontext: Kontext,
        *,
        log_pfad: Path | None = None,
        systempalette=None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.kontext = kontext
        self.log_pfad = log_pfad
        self._systempalette = systempalette
        #: Wenn die Anwendung wirklich beendet werden soll, nicht nur das Fenster
        #: geschlossen — das Setzen dieser Marke erlaubt das Schließen.
        self._beenden_erlaubt = False

        self.setWindowTitle(APP_NAME)
        self.resize(1060, 720)
        self.setMinimumSize(760, 520)

        self.reiter = QTabWidget()
        self.reiter.setDocumentMode(True)
        self.setCentralWidget(self.reiter)

        self._baue_reiter()
        self._baue_menue()
        self._baue_statusleiste()
        self._verbinde_signale()

    # -- Aufbau ---------------------------------------------------------------

    def _baue_reiter(self) -> None:
        self.tag_ansicht = TagAnsicht(self.kontext)
        self.projekt_ansicht = ProjektAnsicht(self.kontext)
        self.einstellungen_ansicht = EinstellungenAnsicht(self.kontext)

        self.reiter.addTab(self.tag_ansicht, "Heute")
        self.reiter.addTab(
            Platzhalter("Woche", "Alle Tage der Woche im Überblick"), "Woche"
        )
        self.reiter.addTab(self.projekt_ansicht, "Projekte")
        self.reiter.addTab(
            Platzhalter("Statistik", "Auswertungen über Zeiträume"), "Statistik"
        )
        self.reiter.addTab(self.einstellungen_ansicht, "Einstellungen")

    def _baue_menue(self) -> None:
        menue_datei = self.menuBar().addMenu("&Datei")

        aktion_heute = QAction("Heute anzeigen", self)
        aktion_heute.setShortcut(QKeySequence("Ctrl+Alt+T"))
        aktion_heute.triggered.connect(self.zeige_heute)
        menue_datei.addAction(aktion_heute)

        menue_datei.addSeparator()

        aktion_beenden = QAction("Beenden", self)
        aktion_beenden.setShortcut(QKeySequence.StandardKey.Quit)
        aktion_beenden.triggered.connect(self.beenden)
        menue_datei.addAction(aktion_beenden)

        menue_hilfe = self.menuBar().addMenu("&Hilfe")
        aktion_log = QAction("Protokolldatei anzeigen", self)
        aktion_log.triggered.connect(self._zeige_logpfad)
        menue_hilfe.addAction(aktion_log)

    def _baue_statusleiste(self) -> None:
        self.statusBar().showMessage("Bereit")

    def _verbinde_signale(self) -> None:
        self.kontext.bus.status_meldung.connect(self._zeige_meldung)
        self.kontext.bus.heute_angefordert.connect(self.zeige_heute)
        self.kontext.bus.darstellung_geaendert.connect(self.wende_darstellung_an)

    def wende_darstellung_an(self, modus: str) -> None:
        """Setzt Palette und Stylesheet passend zum gewählten Modus.

        Die Systempalette wurde beim Start gemerkt — ohne sie ließe sich „Wie das
        System" nach einem erzwungenen Modus nicht wiederherstellen.
        """
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.ui.styling import wende_darstellung_an as setze_darstellung

        setze_darstellung(
            QApplication.instance(),
            modus,
            systempalette=self._systempalette,
        )

    # -- Aktionen -------------------------------------------------------------

    def zeige_heute(self) -> None:
        """Holt das Fenster nach vorn und wechselt auf den heutigen Tag."""
        self.reiter.setCurrentIndex(0)
        self.tag_ansicht._zeige_heute()
        self.zeige_und_aktiviere()

    def zeige_und_aktiviere(self) -> None:
        """Macht das Fenster sichtbar und gibt ihm den Fokus."""
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def beenden(self) -> None:
        """Beendet die Anwendung wirklich — im Unterschied zum Schließen des Fensters."""
        from PySide6.QtWidgets import QApplication

        self._beenden_erlaubt = True
        QApplication.instance().quit()

    def _zeige_meldung(self, text: str, dauer: int) -> None:
        self.statusBar().showMessage(text, dauer)

    def _zeige_logpfad(self) -> None:
        if self.log_pfad is None:
            QMessageBox.information(self, APP_NAME, "Es ist keine Protokolldatei eingerichtet.")
            return
        QMessageBox.information(self, APP_NAME, f"Protokolldatei:\n{self.log_pfad}")

    # -- Fensterverhalten -----------------------------------------------------

    def closeEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        """Schließen legt das Fenster in den Hintergrund, statt zu beenden.

        Eine Zeiterfassung läuft den ganzen Tag mit; wer das Fenster schließt, will es
        in der Regel nur aus dem Weg haben. Beendet wird über das Menü oder das
        Tray-Symbol.
        """
        if self._beenden_erlaubt or not self._tray_verfuegbar():
            ereignis.accept()
            return

        ereignis.ignore()
        self.hide()
        self.kontext.bus.status_meldung.emit(
            "Die Zeiterfassung läuft im Hintergrund weiter.", 4000
        )

    def _tray_verfuegbar(self) -> bool:
        """Ohne Tray-Symbol darf das Fenster nicht verschwinden.

        Sonst wäre die Anwendung nicht mehr erreichbar: kein Fenster, kein Symbol.
        """
        from PySide6.QtWidgets import QSystemTrayIcon

        return QSystemTrayIcon.isSystemTrayAvailable()
