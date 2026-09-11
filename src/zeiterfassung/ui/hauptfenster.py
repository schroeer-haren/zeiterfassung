"""Das Hauptfenster mit den Reitern der Anwendung."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMainWindow, QMessageBox, QTabWidget, QWidget

from zeiterfassung.konstanten import APP_NAME
from zeiterfassung.system.fenster import setze_dock_sichtbar
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.services.tastenkuerzel import STANDARD_KUERZEL, lade_kuerzel
from zeiterfassung.ui.einstellungen_ansicht import EinstellungenAnsicht
from zeiterfassung.ui.projekt_ansicht import ProjektAnsicht
from zeiterfassung.ui.statistik_ansicht import StatistikAnsicht
from zeiterfassung.ui.urlaub_ansicht import UrlaubAnsicht
from zeiterfassung.ui.tag_ansicht import TagAnsicht
from zeiterfassung.ui.tastenkuerzel_ansicht import TastenkuerzelAnsicht
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar
from zeiterfassung.ui.woche_ansicht import WochenAnsicht


class Hauptfenster(QMainWindow):
    """Fenster mit den Reitern und allen Aktionen der Anwendung."""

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
        self.bus = kontext.bus
        self.log_pfad = log_pfad
        self._systempalette = systempalette
        #: Alle Aktionen, nach Kennung — die Kürzel werden zentral zugewiesen.
        self.aktionen: dict[str, QAction] = {}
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
        self._baue_aktionen()
        self._baue_menue()
        self._baue_statusleiste()
        self._verbinde_signale()
        self._starte_automatische_sicherung()
        mache_tab_erreichbar(self)

    # -- Aufbau ---------------------------------------------------------------

    def _baue_reiter(self) -> None:
        self.tag_ansicht = TagAnsicht(self.kontext)
        self.woche_ansicht = WochenAnsicht(self.kontext)
        self.projekt_ansicht = ProjektAnsicht(self.kontext)
        self.statistik_ansicht = StatistikAnsicht(self.kontext)
        self.urlaub_ansicht = UrlaubAnsicht(self.kontext)
        self.einstellungen_ansicht = EinstellungenAnsicht(self.kontext)
        self.tastenkuerzel_ansicht = TastenkuerzelAnsicht(self.kontext)

        self.reiter.addTab(self.tag_ansicht, "Heute")
        self.reiter.addTab(self.woche_ansicht, "Woche")
        self.reiter.addTab(self.projekt_ansicht, "Projekte")
        self.reiter.addTab(self.statistik_ansicht, "Statistik")
        self.reiter.addTab(self.urlaub_ansicht, "Urlaub")
        self.reiter.addTab(self.einstellungen_ansicht, "Einstellungen")
        self.reiter.addTab(self.tastenkuerzel_ansicht, "Tastenkürzel")

        # Wird ein Reiter geöffnet, soll er den aktuellen Stand zeigen — sonst
        # stünde dort der Stand vom Zeitpunkt des letzten Aufbaus.
        self.reiter.currentChanged.connect(self._reiter_gewechselt)

    def _reiter_gewechselt(self, nummer: int) -> None:
        """Frischt die Ansicht auf, die gerade sichtbar geworden ist."""
        ansicht = self.reiter.widget(nummer)
        aktualisieren = getattr(ansicht, "aktualisieren", None)
        if callable(aktualisieren):
            aktualisieren()

    def _baue_aktionen(self) -> None:
        """Legt für jede Aktion ein QAction-Objekt an.

        Die Aktionen werden am Fenster registriert, damit ihre Kürzel im ganzen
        Fenster greifen — auch wenn der Fokus gerade in einer Tabelle liegt.
        """
        zuordnung = {
            "eintrag.neu": self.tag_ansicht.neuer_eintrag,
            "eintrag.bearbeiten": self.tag_ansicht.bearbeite_eintrag,
            "eintrag.loeschen": self.tag_ansicht.loesche_eintrag,
            "tag.heute": self.zeige_heute,
            "tag.zurueck": lambda: self._verschiebe_tag(-1),
            "tag.vor": lambda: self._verschiebe_tag(1),
            "woche.zurueck": lambda: self._verschiebe_woche(-1),
            "woche.vor": lambda: self._verschiebe_woche(1),
            "ansicht.heute": lambda: self.reiter.setCurrentIndex(0),
            "ansicht.woche": lambda: self.reiter.setCurrentIndex(1),
            "ansicht.projekte": lambda: self.reiter.setCurrentIndex(2),
            "ansicht.statistik": lambda: self.reiter.setCurrentIndex(3),
            "ansicht.urlaub": lambda: self.reiter.setCurrentIndex(4),
            "ansicht.einstellungen": lambda: self.reiter.setCurrentIndex(5),
            "ansicht.kuerzel": lambda: self.reiter.setCurrentIndex(6),
            "projekt.neu": self.projekt_ansicht.neues_projekt,
            "daten.sichern": self._sichere_jetzt,
            "daten.exportieren": self.exportiere_excel,
            # ``close()`` und nicht ``hide()``: Das Schließen geht durch
            # ``closeEvent``, und dort steht die Regel, wann das Fenster in den
            # Hintergrund geht und wann wirklich beendet wird. Sie hier zu
            # wiederholen hieße, zwei Wahrheiten zu pflegen.
            "datei.schliessen": self.close,
            "datei.beenden": self.beenden,
        }

        for definition in STANDARD_KUERZEL:
            aktion = QAction(definition.beschreibung, self)
            # Ohne diese Angabe verschiebt macOS die Einträge in das Apfelmenü.
            aktion.setMenuRole(QAction.MenuRole.NoRole)

            handler = zuordnung.get(definition.kennung)
            if handler is not None:
                aktion.triggered.connect(handler)
            else:
                # Noch nicht belegte Aktionen sollen nicht stumm nichts tun.
                aktion.setEnabled(False)
            self.aktionen[definition.kennung] = aktion
            self.addAction(aktion)

        # Die gespeicherten Kürzel gehören schon beim Aufbau auf die Aktionen.
        # Ohne diesen Aufruf bliebe jede Aktion ohne Kürzel, bis jemand im Reiter
        # „Tastenkürzel" auf Speichern drückt — der Reiter nennt dann Kürzel,
        # die nichts auslösen.
        self.wende_kuerzel_an()

    def wende_kuerzel_an(self) -> None:
        """Setzt die gespeicherten Kürzel auf die Aktionen."""
        gespeichert = lade_kuerzel(self.kontext.conn)
        for kennung, aktion in self.aktionen.items():
            sequenz = gespeichert.get(kennung, "")
            aktion.setShortcut(QKeySequence(sequenz) if sequenz else QKeySequence())

    def _baue_menue(self) -> None:
        datei = self.menuBar().addMenu("&Datei")
        datei.addAction(self.aktionen["eintrag.neu"])
        datei.addAction(self.aktionen["daten.sichern"])
        datei.addAction(self.aktionen["daten.exportieren"])
        datei.addSeparator()
        datei.addAction(self.aktionen["datei.schliessen"])
        datei.addAction(self.aktionen["datei.beenden"])

        bearbeiten = self.menuBar().addMenu("&Bearbeiten")
        bearbeiten.addAction(self.aktionen["eintrag.bearbeiten"])
        bearbeiten.addAction(self.aktionen["eintrag.loeschen"])
        bearbeiten.addSeparator()
        bearbeiten.addAction(self.aktionen["projekt.neu"])

        gehen = self.menuBar().addMenu("&Gehen")
        gehen.addAction(self.aktionen["tag.heute"])
        gehen.addAction(self.aktionen["tag.zurueck"])
        gehen.addAction(self.aktionen["tag.vor"])
        gehen.addSeparator()
        gehen.addAction(self.aktionen["woche.zurueck"])
        gehen.addAction(self.aktionen["woche.vor"])
        gehen.addSeparator()
        for kennung in (
            "ansicht.heute",
            "ansicht.woche",
            "ansicht.projekte",
            "ansicht.statistik",
            "ansicht.urlaub",
            "ansicht.einstellungen",
        ):
            gehen.addAction(self.aktionen[kennung])

        menue_hilfe = self.menuBar().addMenu("&Hilfe")
        menue_hilfe.addAction(self.aktionen["ansicht.kuerzel"])

        aktion_einrichtung = QAction("Einrichtung …", self)
        aktion_einrichtung.setMenuRole(QAction.MenuRole.NoRole)
        aktion_einrichtung.triggered.connect(self.zeige_einrichtung)
        menue_hilfe.addAction(aktion_einrichtung)

        menue_hilfe.addSeparator()
        aktion_log = QAction("Protokolldatei anzeigen", self)
        aktion_log.triggered.connect(self._zeige_logpfad)
        menue_hilfe.addAction(aktion_log)

    def _baue_statusleiste(self) -> None:
        self.statusBar().showMessage("Bereit")

    def _verbinde_signale(self) -> None:
        self.bus.status_meldung.connect(self._zeige_meldung)
        self.bus.heute_angefordert.connect(self.zeige_heute)
        self.bus.darstellung_geaendert.connect(self.wende_darstellung_an)
        self.bus.tastenkuerzel_geaendert.connect(self.wende_kuerzel_an)
        # Nach einem Zurücksetzen fehlt die Marke — dann steht die Einrichtung wieder
        # an, genau wie beim allerersten Start.
        self.bus.daten_neu_geladen.connect(self.zeige_einrichtung_wenn_noetig)

    # -- Aktionen -------------------------------------------------------------

    def _verschiebe_tag(self, tage: int) -> None:
        """Wechselt auf die Tagesansicht und geht dort vor oder zurück.

        Ein Kürzel soll vorhersehbar wirken: Wer „Tag zurück" drückt, will den Tag
        sehen — nicht die Woche, in der er gerade war.
        """
        self.reiter.setCurrentIndex(0)
        self.tag_ansicht.verschiebe_tag(tage)

    def _verschiebe_woche(self, wochen: int) -> None:
        """Wechselt auf die Wochenansicht und geht dort vor oder zurück."""
        self.reiter.setCurrentIndex(1)
        self.woche_ansicht.verschiebe_woche(wochen)

    def exportiere_excel(self) -> None:
        """Wechselt zur Statistik und schreibt den dort gewählten Zeitraum.

        Wie bei „Tag zurück": Wer den Export auslöst, will den Zeitraum sehen, auf
        den er sich bezieht. Der Reiterwechsel sorgt außerdem dafür, dass der
        Dateidialog ein sichtbares Fenster hat, an dem er sich ausrichten kann.
        """
        self.reiter.setCurrentIndex(3)
        self.statistik_ansicht.exportiere()

    def zeige_heute(self) -> None:
        """Holt das Fenster nach vorn und zeigt den heutigen Tag."""
        self.reiter.setCurrentIndex(0)
        self.tag_ansicht.zeige_heute()
        self.woche_ansicht.zeige_heute()
        self.zeige_und_aktiviere()

    def zeige_einrichtung(self) -> None:
        """Öffnet den Einrichtungsdialog.

        Beim allerersten Start erscheint er von selbst; später ist er über das
        Hilfemenü erreichbar, ohne sich aufzudrängen.
        """
        from zeiterfassung.ui.einrichtung import EinrichtungsDialog

        dialog = EinrichtungsDialog(self.kontext, eltern=self)
        # Die Rückmeldung des Hotkey-Dienstes soll im Dialog ankommen, solange er
        # offen ist — sonst erführe man dort nie, ob das Kürzel greift.
        self.bus.hotkey_status_geaendert.connect(dialog.hotkey_status)
        try:
            dialog.exec()
        finally:
            self.bus.hotkey_status_geaendert.disconnect(dialog.hotkey_status)

        self.tag_ansicht.aktualisieren()
        self.woche_ansicht.aktualisieren()
        self.statistik_ansicht.aktualisieren()

    def zeige_einrichtung_wenn_noetig(self) -> None:
        """Zeigt die Einrichtung, wenn sie noch aussteht.

        **Eine Regel an einer Stelle:** Die Marke in den Einstellungen fehlt. Beim
        allerersten Start ist das so — und nach dem Zurücksetzen ebenfalls, weil
        dabei alle Einstellungen geleert werden. Danach ist es wieder wie beim ersten
        Öffnen: Bundesland, Arbeitszeit und typische Stunden werden erneut erfragt.

        Gerufen wird das beim Start und immer dann, wenn die Ansichten neue Daten
        melden. Deshalb wird auch geprüft, ob die Verbindung überhaupt noch offen
        ist — beim Beenden reagieren Ansichten noch auf Signale.
        """
        from zeiterfassung.services import einstellungen

        if not self.kontext.ist_offen:
            return
        if einstellungen.ist_einrichtung_fertig(self.kontext.conn):
            return

        # Verzögert: Wer hier ankommt, ist meist mitten in einem anderen Vorgang —
        # etwa dem Schließen des Zurücksetzen-Dialogs. Ein Fenster darin wäre
        # verschachtelt und ließe sich nicht sauber bedienen.
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, self.zeige_einrichtung)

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

    def _sichere_jetzt(self) -> None:
        """Legt eine Sicherung an — erreichbar über Kürzel und Menü."""
        from zeiterfassung.services.backup import sichere_mit_einstellungen

        try:
            ziel = sichere_mit_einstellungen(conn=self.kontext.conn)
        except Exception as fehler:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Die Sicherung ist fehlgeschlagen:\n\n{fehler}")
            return
        self.bus.status_meldung.emit(f"Sicherung angelegt: {ziel.name}", 6000)

    # -- Automatische Sicherung -----------------------------------------------

    #: Wie oft nachgesehen wird, ob eine Sicherung ansteht. Der Zeitgeber prüft
    #: nur; ob wirklich gesichert wird, entscheidet der Abstand aus den Einstellungen.
    #: So wirkt eine Änderung daran spätestens nach dieser Zeit, ohne Neustart.
    SICHERUNG_PRUEFABSTAND_MS = 15 * 60 * 1000

    def _starte_automatische_sicherung(self) -> None:
        """Richtet den Zeitgeber ein, der die automatischen Sicherungen auslöst.

        Beim Start wird einmal sofort geprüft — hat die Anwendung seit dem
        eingestellten Abstand nicht mehr gesichert, holt sie das jetzt nach. Danach
        sieht sie regelmäßig nach.
        """
        from PySide6.QtCore import QTimer

        self._sicherungsgeber = QTimer(self)
        self._sicherungsgeber.setInterval(self.SICHERUNG_PRUEFABSTAND_MS)
        self._sicherungsgeber.timeout.connect(self._sichere_wenn_faellig)
        self._sicherungsgeber.start()

        # Nicht sofort beim Aufbau: Erst soll das Fenster stehen.
        QTimer.singleShot(3000, self._sichere_wenn_faellig)

    def _sichere_wenn_faellig(self) -> None:
        """Sichert, wenn seit der letzten Sicherung genug Zeit vergangen ist."""
        from zeiterfassung.services import einstellungen
        from zeiterfassung.services.backup import ist_faellig, sichere_mit_einstellungen

        if not self.kontext.ist_offen:
            return

        try:
            abstand = einstellungen.lade_backup_intervall(self.kontext.conn)
            if not ist_faellig(intervall_stunden=abstand):
                return
            ziel = sichere_mit_einstellungen(conn=self.kontext.conn)
        except Exception as fehler:  # noqa: BLE001 — im Hintergrund still bleiben
            # Eine fehlgeschlagene automatische Sicherung darf die Anwendung nicht
            # stören. Gemeldet wird sie trotzdem, damit sie nicht unbemerkt bleibt.
            self.bus.status_meldung.emit(f"Automatische Sicherung fehlgeschlagen: {fehler}", 8000)
            return

        self.bus.status_meldung.emit(f"Sicherung angelegt: {ziel.name}", 6000)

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
        self.bus.status_meldung.emit("Die Zeiterfassung läuft im Hintergrund weiter.", 4000)

    def showEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        """Das Symbol in der Ablage gehört zu einem sichtbaren Fenster.

        Auf macOS steht ein laufendes Programm sonst dauerhaft in der Ablage und im
        Fensterwechsel — auch wenn es nur im Hintergrund wartet. Das ist bei einer
        Anwendung, die den ganzen Tag läuft, nur im Weg.
        """
        super().showEvent(ereignis)
        setze_dock_sichtbar(True)

    def hideEvent(self, ereignis) -> None:  # noqa: N802 — Qt-Vorgabe
        """Ohne Fenster verschwindet auch das Symbol aus der Ablage."""
        super().hideEvent(ereignis)
        setze_dock_sichtbar(False)

    def _tray_verfuegbar(self) -> bool:
        """Ohne Tray-Symbol darf das Fenster nicht verschwinden.

        Sonst wäre die Anwendung nicht mehr erreichbar: kein Fenster, kein Symbol.
        """
        from PySide6.QtWidgets import QSystemTrayIcon

        return QSystemTrayIcon.isSystemTrayAvailable()
