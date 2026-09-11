"""Reiter „Einstellungen": Arbeitszeit, Urlaub, Feiertage, Darstellung, Sicherung."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.domain.modelle import HALBTAGE_PRO_TAG, Arbeitszeit
from zeiterfassung.konstanten import (
    BUNDESLAENDER,
    DARSTELLUNGS_MODI,
    MODUS_BEZEICHNUNGEN,
    WOCHENTAGE_KURZ,
)
from zeiterfassung.services import einstellungen
from zeiterfassung.services.backup import liste_sicherungen
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.widgets.dauer_eingabe import DauerEingabe


class EinstellungenAnsicht(QWidget):
    """Alle Einstellungen an einer Stelle."""

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._wochentag_felder: list[DauerEingabe] = []

        aeusseres = QVBoxLayout(self)
        aeusseres.setContentsMargins(0, 0, 0, 0)

        inhalt = QWidget()
        layout = QVBoxLayout(inhalt)

        layout.addWidget(self._gruppe_darstellung())
        layout.addWidget(self._gruppe_arbeitszeit())
        layout.addWidget(self._gruppe_urlaub())
        layout.addWidget(self._gruppe_feiertage())
        layout.addWidget(self._gruppe_betrieb())
        layout.addWidget(self._gruppe_installation())
        layout.addWidget(self._gruppe_sicherung())
        layout.addWidget(self._gruppe_zuruecksetzen())
        layout.addStretch()

        blatt = QScrollArea()
        blatt.setWidgetResizable(True)
        blatt.setFrameShape(QScrollArea.Shape.NoFrame)
        blatt.setWidget(inhalt)
        aeusseres.addWidget(blatt)

        aeusseres.addLayout(self._knopfzeile())

        self.laden()

    # -- Gruppen --------------------------------------------------------------

    def _gruppe_darstellung(self) -> QGroupBox:
        gruppe = QGroupBox("Darstellung")
        formular = QFormLayout(gruppe)

        self.auswahl_modus = QComboBox()
        for modus in DARSTELLUNGS_MODI:
            self.auswahl_modus.addItem(MODUS_BEZEICHNUNGEN[modus], modus)
        # Sofort anwenden, damit die Wirkung sichtbar wird, ohne erst zu speichern.
        self.auswahl_modus.currentIndexChanged.connect(self._darstellung_geaendert)
        formular.addRow("Erscheinungsbild", self.auswahl_modus)

        hinweis = QLabel(
            "„Wie das System“ folgt der Einstellung des Betriebssystems und reagiert "
            "auch darauf, wenn sie im Betrieb wechselt."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        formular.addRow("", hinweis)

        return gruppe

    def _gruppe_arbeitszeit(self) -> QGroupBox:
        gruppe = QGroupBox("Arbeitszeit")
        layout = QVBoxLayout(gruppe)

        obere = QFormLayout()
        self.feld_wochenarbeitszeit = DauerEingabe(2400)
        self.feld_wochenarbeitszeit.wert_geaendert.connect(self._wochenarbeitszeit_geaendert)
        self.feld_wochenarbeitszeit.editingFinished.connect(self._verteile_wochenarbeitszeit)
        obere.addRow("Wochenarbeitszeit", self.feld_wochenarbeitszeit)
        layout.addLayout(obere)

        verteilung = QFormLayout()
        for index, name in enumerate(WOCHENTAGE_KURZ):
            feld = DauerEingabe(0)
            feld.wert_geaendert.connect(self._aktualisiere_summe)
            self._wochentag_felder.append(feld)
            verteilung.addRow(name, feld)
        layout.addLayout(verteilung)

        self.anzeige_summe = QLabel()
        self.anzeige_summe.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.anzeige_summe)

        erklaerung = QLabel(
            "Die Wochenarbeitszeit ist die Richtschnur. Ändert man sie, verteilt sie "
            "sich gleichmäßig auf die Tage, an denen bisher gearbeitet wird. Einzelne "
            "Tage lassen sich danach abweichend einstellen — etwa ein kurzer Freitag."
        )
        erklaerung.setWordWrap(True)
        erklaerung.setEnabled(False)
        layout.addWidget(erklaerung)

        return gruppe

    def _gruppe_urlaub(self) -> QGroupBox:
        gruppe = QGroupBox("Urlaub und Überstunden")
        formular = QFormLayout(gruppe)

        # Urlaub wird in **Tagen** angegeben, nicht in Stunden: Niemand sagt
        # „ich habe 240 Stunden Urlaub“. Halbe Tage sind über die Schrittweite
        # von 0,5 möglich.
        self.feld_urlaubsanspruch = _tage_feld()
        formular.addRow("Urlaubsanspruch im Jahr", self.feld_urlaubsanspruch)

        self.feld_uebertrag = _tage_feld()
        formular.addRow("Übertrag aus dem Vorjahr", self.feld_uebertrag)

        self.feld_ueberstunden_start = DauerEingabe(0)
        formular.addRow("Überstunden zu Jahresbeginn", self.feld_ueberstunden_start)

        hinweis = QLabel(
            "Der Urlaub wird in Tagen geführt, halbe Tage sind möglich. "
            "Die Überstunden zu Jahresbeginn sind dagegen eine Zeitangabe."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        formular.addRow("", hinweis)

        return gruppe

    def _gruppe_feiertage(self) -> QGroupBox:
        gruppe = QGroupBox("Feiertage")
        formular = QFormLayout(gruppe)

        self.auswahl_bundesland = QComboBox()
        for kuerzel, name in BUNDESLAENDER.items():
            self.auswahl_bundesland.addItem(name, kuerzel)
        formular.addRow("Bundesland", self.auswahl_bundesland)

        hinweis = QLabel(
            "An Feiertagen sinkt das Tagessoll auf null. Die regionalen Feiertage "
            "hängen vom Bundesland ab."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        formular.addRow("", hinweis)

        return gruppe

    def _gruppe_betrieb(self) -> QGroupBox:
        """Alles, was mit dem Betriebssystem zu tun hat."""
        gruppe = QGroupBox("Betrieb")
        formular = QFormLayout(gruppe)

        hotkey_zeile = QHBoxLayout()
        self.feld_hotkey = QKeySequenceEdit()
        self.feld_hotkey.setClearButtonEnabled(True)
        self.feld_hotkey.setToolTip(
            "Systemweit gültig: holt die Zeiterfassung nach vorn und zeigt den "
            "heutigen Tag. Leer lassen, wenn kein globales Kürzel gewünscht ist."
        )
        hotkey_zeile.addWidget(self.feld_hotkey)

        knopf_hotkey = QPushButton("Übernehmen")
        knopf_hotkey.clicked.connect(self._uebernehme_hotkey)
        hotkey_zeile.addWidget(knopf_hotkey)
        hotkey_zeile.addStretch()

        behaelter = QWidget()
        behaelter.setLayout(hotkey_zeile)
        formular.addRow("Globales Tastenkürzel", behaelter)

        self.anzeige_hotkey = QLabel()
        self.anzeige_hotkey.setWordWrap(True)
        self.anzeige_hotkey.setEnabled(False)
        formular.addRow("", self.anzeige_hotkey)

        # Dieser Knopf erscheint nur, wenn macOS die Freigabe verlangt — dann führt
        # er direkt an die richtige Stelle in den Systemeinstellungen.
        self.knopf_berechtigung = QPushButton("Bedienungshilfen öffnen …")
        self.knopf_berechtigung.clicked.connect(self._oeffne_bedienungshilfen)
        self.knopf_berechtigung.setVisible(False)
        formular.addRow("", self.knopf_berechtigung)

        self.schalter_autostart = QCheckBox("Beim Anmelden automatisch starten")
        self.schalter_autostart.toggled.connect(self._autostart_geaendert)
        formular.addRow("", self.schalter_autostart)

        self.anzeige_autostart = QLabel()
        self.anzeige_autostart.setWordWrap(True)
        self.anzeige_autostart.setEnabled(False)
        formular.addRow("", self.anzeige_autostart)

        self.kontext.bus.hotkey_status_geaendert.connect(self._zeige_hotkey_status)

        return gruppe

    def _gruppe_installation(self) -> QGroupBox:
        """Die Anwendung als Kommando einrichten oder wieder entfernen.

        Der Knopf trägt immer die Handlung, die ansteht. Ein ausgegrauter
        Installieren-Knopf würde nur sagen, dass hier nichts zu tun ist — so steht
        stattdessen die Gegenrichtung da, und man sieht auf einen Blick, woran man
        ist.
        """
        gruppe = QGroupBox("Installation")
        layout = QVBoxLayout(gruppe)

        self.anzeige_installation = QLabel()
        self.anzeige_installation.setWordWrap(True)
        layout.addWidget(self.anzeige_installation)

        zeile = QHBoxLayout()
        self.knopf_installation = QPushButton()
        self.knopf_installation.clicked.connect(self._installationsknopf_gedrueckt)
        zeile.addWidget(self.knopf_installation)
        zeile.addStretch()
        layout.addLayout(zeile)

        self._aktualisiere_installation()

        return gruppe

    def _aktualisiere_installation(self) -> None:
        """Zeigt den Zustand und beschriftet den Knopf mit der nächsten Handlung.

        Gefragt wird das **System** — liegt das Kommando im Suchpfad, steht die
        Anwendung in der Suche? Eine gespeicherte Einstellung würde dauerhaft etwas
        Falsches behaupten, sobald jemand von Hand nachhilft.

        Beide Zustände stehen untereinander, weil beide zusammengehören: Das Kommando
        allein findet keine Systemsuche, und der Sucheintrag ohne Kommando liefe ins
        Leere.
        """
        from zeiterfassung.services import installation

        eingerichtet = installation.ist_eingerichtet()
        verknuepft = installation.ist_verknuepft()
        zeilen = []

        if eingerichtet:
            kommando = installation.finde_kommando()
            zeilen.append(
                f"✓ Kommando <b>{installation.KOMMANDONAME}</b> — "
                f"<span>{kommando}</span>"
            )
        else:
            grund = (
                " Die Anwendung läuft gerade aus dem Quellordner."
                if installation.laeuft_aus_quellordner()
                else ""
            )
            zeilen.append(
                f"✗ Kein Kommando im Suchpfad.{grund} Ohne es hat auch der "
                "automatische Start beim Anmelden nichts, was er starten könnte."
            )

        if verknuepft:
            zeilen.append(
                f"✓ In der Suche des Systems eingetragen "
                f"(<i>{installation.beschreibe_verknuepfung()}</i>) — dort lässt sich "
                "die Anwendung finden und starten."
            )
        else:
            zeilen.append(
                "✗ Nicht in der Suche des Systems. Über Spotlight, das Startmenü "
                "oder die Anwendungsübersicht ist die Anwendung damit nicht zu "
                "finden."
            )

        self.anzeige_installation.setText("<br>".join(zeilen))
        self.anzeige_installation.setTextFormat(Qt.TextFormat.RichText)

        if eingerichtet:
            self.knopf_installation.setText("Deinstallieren")
            self.knopf_installation.setToolTip(
                "Entfernt Kommando und Sucheintrag. Die erfassten Daten bleiben erhalten."
            )
        else:
            self.knopf_installation.setText("Installieren")
            self.knopf_installation.setToolTip(
                f"Richtet die Anwendung als Kommando „{installation.KOMMANDONAME}“ ein "
                "und trägt sie in die Suche des Systems ein."
            )

    def _installationsknopf_gedrueckt(self) -> None:
        """Je nach Zustand einrichten oder entfernen."""
        from zeiterfassung.services import installation

        if installation.ist_eingerichtet():
            self._deinstalliere()
        else:
            self._installiere()

    def _installiere(self) -> None:
        """Richtet Kommando und Sucheintrag ein.

        Erst das Kommando — ohne es hätte der Sucheintrag nichts, worauf er zeigen
        könnte. Scheitert der Sucheintrag danach, ist das Kommando trotzdem
        eingerichtet; das wird auch so gemeldet.
        """
        from zeiterfassung.services import installation

        def beide() -> str | None:
            fehler = installation.installiere()
            if fehler is not None:
                return fehler
            return installation.richte_verknuepfung_ein()

        self._mit_wartenkennung(
            "Wird eingerichtet …",
            beide,
            erfolg=(
                f"Eingerichtet. Die Anwendung lässt sich über das Kommando "
                f"„{installation.KOMMANDONAME}“ starten und über die Suche des "
                "Systems finden."
            ),
        )

    def _deinstalliere(self) -> None:
        """Entfernt Sucheintrag und Kommando, nach Rückfrage."""
        from zeiterfassung.services import installation

        autostart_aktiv = self._autostart_ist_aktiv()
        zusatz = (
            "\n\nDer automatische Start beim Anmelden wird ebenfalls entfernt — er "
            "zeigt auf dieses Kommando und liefe sonst bei jeder Anmeldung ins Leere."
            if autostart_aktiv
            else ""
        )
        antwort = QMessageBox.question(
            self,
            "Deinstallieren",
            f"Die Anwendung wird aus der Suche des Systems und aus dem Suchpfad "
            "entfernt. Das Kommando "
            f"„{installation.KOMMANDONAME}“ gibt es danach nicht mehr.\n\n"
            "Die erfassten Daten bleiben erhalten — Projekte, Zeiten und Sicherungen "
            "sind davon nicht betroffen." + zusatz + "\n\nFortfahren?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        def beide() -> str | None:
            # Erst der Sucheintrag: Zeigt er noch auf das Kommando, während dieses
            # schon weg ist, bliebe ein Eintrag stehen, der beim Anklicken nichts tut.
            fehler = installation.entferne_verknuepfung()
            if fehler is not None:
                return fehler
            return installation.deinstalliere()

        self._mit_wartenkennung(
            "Wird entfernt …",
            beide,
            erfolg=(
                "Entfernt. Die erfassten Daten sind unberührt geblieben."
                + (" Der automatische Start wurde abgeschaltet." if autostart_aktiv else "")
            ),
            nachher=self._entferne_autostart_falls_noetig if autostart_aktiv else None,
        )

    def _mit_wartenkennung(self, text: str, aktion, *, erfolg: str, nachher=None) -> None:
        """Führt eine länger dauernde Aktion aus und berichtet das Ergebnis.

        Beide Installationseingriffe starten einen Unterprozess, der einige Sekunden
        braucht. Ohne sichtbare Rückmeldung sähe das Fenster währenddessen aus, als
        hätte es den Klick verschluckt.
        """
        from PySide6.QtWidgets import QApplication

        vorher = self.knopf_installation.text()
        self.knopf_installation.setEnabled(False)
        self.anzeige_installation.setText(text)
        self.anzeige_installation.setTextFormat(Qt.TextFormat.PlainText)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            meldung = aktion()
        finally:
            QApplication.restoreOverrideCursor()
            self.knopf_installation.setEnabled(True)

        if meldung is not None:
            self.anzeige_installation.setTextFormat(Qt.TextFormat.RichText)
            self.anzeige_installation.setText(
                f'<span style="color:#EF4444">{meldung}</span>'
            )
            self.knopf_installation.setText(vorher)
            return

        if nachher is not None:
            nachher()
        self._aktualisiere_installation()
        self.kontext.bus.status_meldung.emit(erfolg, 6000)

    def _autostart_ist_aktiv(self) -> bool:
        """Ob das System einen Autostart-Eintrag kennt."""
        try:
            from zeiterfassung.system.autostart import backend

            return backend().ist_aktiv()
        except Exception:  # noqa: BLE001 — auf unbekannten Systemen still bleiben
            return False

    def _entferne_autostart_falls_noetig(self) -> None:
        """Schaltet den Autostart ab — über den Schalter, damit alles zusammenbleibt."""
        self.schalter_autostart.setChecked(False)

    def _gruppe_sicherung(self) -> QGroupBox:
        """Die laufende Sicherung und der Weg in den Sicherungsdialog."""
        gruppe = QGroupBox("Datensicherung")
        layout = QVBoxLayout(gruppe)

        formular = QFormLayout()
        self.feld_sicherungsintervall = QComboBox()
        for stunden, beschriftung in (
            (1, "stündlich"),
            (6, "alle 6 Stunden"),
            (24, "täglich"),
            (168, "wöchentlich"),
        ):
            self.feld_sicherungsintervall.addItem(beschriftung, stunden)
        formular.addRow("Automatisch sichern", self.feld_sicherungsintervall)

        self.feld_sicherungsalter = QSpinBox()
        self.feld_sicherungsalter.setRange(0, 3650)
        self.feld_sicherungsalter.setSuffix(" Tage")
        self.feld_sicherungsalter.setSpecialValueText("nur die neuesten behalten")
        self.feld_sicherungsalter.setToolTip(
            "Sicherungen, die älter sind, werden beim Anlegen einer neuen entfernt. "
            "So wächst der Ordner nicht unbegrenzt. Die neuesten bleiben in jedem "
            "Fall — ein alter Stand ist besser als keiner."
        )
        formular.addRow("Aufbewahren für", self.feld_sicherungsalter)
        layout.addLayout(formular)

        self.anzeige_sicherungen = QLabel()
        self.anzeige_sicherungen.setWordWrap(True)
        self.anzeige_sicherungen.setEnabled(False)
        layout.addWidget(self.anzeige_sicherungen)

        knoepfe = QHBoxLayout()
        self.knopf_sicherungen = QPushButton("Sicherungen anzeigen …")
        self.knopf_sicherungen.clicked.connect(self._oeffne_sicherungsdialog)

        knopf_ordner = QPushButton("Ordner öffnen")
        knopf_ordner.clicked.connect(self._oeffne_sicherungsordner)

        knoepfe.addWidget(self.knopf_sicherungen)
        knopf_ordner.setToolTip("Zeigt die Sicherungsdateien im Dateimanager.")
        knoepfe.addWidget(knopf_ordner)
        knoepfe.addStretch()
        layout.addLayout(knoepfe)

        return gruppe

    def _gruppe_zuruecksetzen(self) -> QGroupBox:
        """Die gefährlichste Stelle der Anwendung.

        Sie ist deutlich abgesetzt — eigener Rahmen, rote Schrift — damit sie nicht
        beiläufig angeklickt wird. Die Absicherung übernimmt dann der Dialog: Er zeigt,
        was verloren geht, und verlangt ein Häkchen.

        Der Dialog bekommt deshalb **keinen** zweiten farbigen Rahmen: Zwei
        Umrandungen übereinander sehen nicht nach Warnung aus, sondern nach Versehen.
        """
        gruppe = QGroupBox("Alle Daten zurücksetzen")
        gruppe.setStyleSheet(
            "QGroupBox { border: 1px solid #EF4444; border-radius: 6px; }"
            "QGroupBox::title { color: #EF4444; }"
        )
        layout = QVBoxLayout(gruppe)

        warnung = QLabel(
            "Entfernt alle Projekte, Zeiteinträge und Einstellungen — die Anwendung "
            "ist danach wie am ersten Tag.\n\n"
            "Die Sicherungen bleiben dabei erhalten, sodass sich ein früherer Stand "
            "jederzeit wieder einspielen lässt."
        )
        warnung.setWordWrap(True)
        layout.addWidget(warnung)

        zeile = QHBoxLayout()
        self.knopf_zuruecksetzen = QPushButton("Alle Daten zurücksetzen …")
        self.knopf_zuruecksetzen.clicked.connect(self._oeffne_zuruecksetzen)
        zeile.addWidget(self.knopf_zuruecksetzen)
        zeile.addStretch()
        layout.addLayout(zeile)

        return gruppe

    def _knopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()
        zeile.addStretch()

        self.knopf_verwerfen = QPushButton("Verwerfen")
        self.knopf_verwerfen.clicked.connect(self.laden)

        self.knopf_speichern = QPushButton("Speichern")
        self.knopf_speichern.setDefault(True)
        self.knopf_speichern.clicked.connect(self.speichern)

        zeile.addWidget(self.knopf_verwerfen)
        zeile.addWidget(self.knopf_speichern)
        return zeile

    # -- Laden und Speichern --------------------------------------------------

    def laden(self) -> None:
        """Übernimmt die gespeicherten Werte in die Felder."""
        arbeitszeit = self.kontext.arbeitszeit

        self.feld_wochenarbeitszeit.setze_minuten(arbeitszeit.wochenarbeitszeit_min)
        for index, feld in enumerate(self._wochentag_felder):
            feld.setze_minuten(arbeitszeit.wochentag_soll[index])

        # Urlaub wird intern in halben Tagen geführt und hier in Tagen angezeigt.
        self.feld_urlaubsanspruch.setValue(
            arbeitszeit.urlaubsanspruch_halbtage / HALBTAGE_PRO_TAG
        )
        self.feld_uebertrag.setValue(arbeitszeit.uebertrag_halbtage / HALBTAGE_PRO_TAG)
        self.feld_ueberstunden_start.setze_minuten(arbeitszeit.ueberstunden_start_min)

        stelle = self.auswahl_bundesland.findData(arbeitszeit.bundesland)
        if stelle >= 0:
            self.auswahl_bundesland.setCurrentIndex(stelle)

        modus = einstellungen.lade_darstellung(self.kontext.conn)
        stelle = self.auswahl_modus.findData(modus)
        if stelle >= 0:
            self.auswahl_modus.blockSignals(True)
            self.auswahl_modus.setCurrentIndex(stelle)
            self.auswahl_modus.blockSignals(False)

        intervall = einstellungen.lade_backup_intervall(self.kontext.conn)
        stelle = self.feld_sicherungsintervall.findData(intervall)
        if stelle >= 0:
            self.feld_sicherungsintervall.setCurrentIndex(stelle)

        self.feld_sicherungsalter.setValue(einstellungen.lade_backup_alter(self.kontext.conn))

        self.feld_hotkey.setKeySequence(
            QKeySequence(einstellungen.lade_globalen_hotkey(self.kontext.conn))
        )
        self._aktualisiere_autostart()

        self._aktualisiere_summe()
        self._aktualisiere_sicherungsanzeige()

    def speichern(self) -> None:
        """Prüft die Eingaben und schreibt sie in die Datenbank."""
        fehler = self._pruefe()
        if fehler:
            QMessageBox.warning(self, "Einstellungen", fehler)
            return

        arbeitszeit = self._lese_arbeitszeit()
        self.kontext.arbeitszeit_geaendert(arbeitszeit)

        einstellungen.speichere_darstellung(self.kontext.conn, self.auswahl_modus.currentData())
        self.kontext.conn.execute(
            "INSERT INTO einstellung (schluessel, wert, geaendert_am)"
            " VALUES (?, ?, datetime('now'))"
            " ON CONFLICT(schluessel) DO UPDATE SET wert = excluded.wert,"
            " geaendert_am = excluded.geaendert_am",
            (
                einstellungen.SCHLUESSEL_BACKUP_INTERVALL,
                str(self.feld_sicherungsintervall.currentData()),
            ),
        )
        einstellungen.speichere_backup_alter(
            self.kontext.conn, self.feld_sicherungsalter.value()
        )
        self.kontext.conn.commit()

        self.kontext.bus.einstellungen_geaendert.emit()
        self.kontext.bus.status_meldung.emit("Einstellungen gespeichert", 4000)

    def _pruefe(self) -> str | None:
        # Die Tagesfelder sind Drehfelder und können nichts Ungültiges enthalten;
        # geprüft werden nur die frei eingebbaren Zeitfelder.
        for feld in (
            self.feld_wochenarbeitszeit,
            *self._wochentag_felder,
            self.feld_ueberstunden_start,
        ):
            fehler = feld.pruefe()
            if fehler:
                return fehler

        if self.feld_wochenarbeitszeit.minuten() <= 0:
            return "Die Wochenarbeitszeit muss größer als null sein."

        # Eine Wochentagsverteilung ganz ohne Sollzeit würde dazu führen, dass
        # jeder Tag ein Saldo von null hätte und die Überstundenrechnung sinnlos würde.
        if sum(feld.minuten() for feld in self._wochentag_felder) == 0:
            return "Mindestens ein Wochentag braucht eine Sollzeit."

        return None

    def _lese_arbeitszeit(self) -> Arbeitszeit:
        return Arbeitszeit(
            wochenarbeitszeit_min=self.feld_wochenarbeitszeit.minuten(),
            wochentag_soll=tuple(feld.minuten() for feld in self._wochentag_felder),
            bundesland=self.auswahl_bundesland.currentData(),
            urlaubsanspruch_halbtage=round(
                self.feld_urlaubsanspruch.value() * HALBTAGE_PRO_TAG
            ),
            uebertrag_halbtage=round(self.feld_uebertrag.value() * HALBTAGE_PRO_TAG),
            ueberstunden_start_min=self.feld_ueberstunden_start.minuten(),
        )

    # -- Reaktionen -----------------------------------------------------------

    def _wochenarbeitszeit_geaendert(self) -> None:
        self._aktualisiere_summe()

    def _verteile_wochenarbeitszeit(self) -> None:
        """Verteilt eine geänderte Wochenarbeitszeit gleichmäßig auf die Arbeitstage."""
        neu = self.feld_wochenarbeitszeit.minuten()
        if neu <= 0:
            return
        if neu == sum(feld.minuten() for feld in self._wochentag_felder):
            return

        arbeitszeit = self._lese_arbeitszeit()
        verteilt = arbeitszeit.mit_wochenarbeitszeit(neu)
        for index, feld in enumerate(self._wochentag_felder):
            feld.setze_minuten(verteilt.wochentag_soll[index])
        self._aktualisiere_summe()

    def _aktualisiere_summe(self) -> None:
        summe = sum(feld.minuten() for feld in self._wochentag_felder)
        woche = self.feld_wochenarbeitszeit.minuten()
        differenz = summe - woche

        if differenz == 0:
            self.anzeige_summe.setText(
                f'<span style="color:#10B981">Summe der Wochentage: '
                f"{_als_stunden(summe)} — passt zur Wochenarbeitszeit.</span>"
            )
        else:
            richtung = "über" if differenz > 0 else "unter"
            self.anzeige_summe.setText(
                f'<span style="color:#F59E0B">Summe der Wochentage: {_als_stunden(summe)} — '
                f"{_als_stunden(abs(differenz))} {richtung} der Wochenarbeitszeit.</span>"
            )

    def _darstellung_geaendert(self) -> None:
        self.kontext.bus.darstellung_geaendert.emit(self.auswahl_modus.currentData())

    # -- Betrieb --------------------------------------------------------------

    def _uebernehme_hotkey(self) -> None:
        """Übernimmt ein geändertes systemweites Tastenkürzel sofort.

        Bewusst ohne Speichern-Schaltfläche: Nur so lässt sich ausprobieren, ob die
        Kombination auf diesem System überhaupt greift — und die Rückmeldung kommt
        unmittelbar.
        """
        sequenz = self.feld_hotkey.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )
        einstellungen.speichere_globalen_hotkey(self.kontext.conn, sequenz)
        self.kontext.bus.globaler_hotkey_geaendert.emit(sequenz)

    def _zeige_hotkey_status(self, grund: str, meldung: str) -> None:
        """Zeigt an, ob das Kürzel wirkt — und wenn nicht, warum."""
        farben = {
            "ok": "#10B981",
            "keine_berechtigung": "#F59E0B",
            "wayland": "#F59E0B",
            "ungueltig": "#EF4444",
            "fehler": "#EF4444",
        }
        farbe = farben.get(grund, "#6B7280")
        self.anzeige_hotkey.setText(f'<span style="color:{farbe}">{meldung}</span>')
        self.anzeige_hotkey.setTextFormat(Qt.TextFormat.RichText)

        if grund == "keine_berechtigung":
            self.knopf_berechtigung.setVisible(True)
        else:
            self.knopf_berechtigung.setVisible(False)

    def _oeffne_bedienungshilfen(self) -> None:
        """Öffnet die macOS-Einstellungen für die Bedienungshilfen."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(
            QUrl(
                "x-apple.systempreferences:com.apple.preference.security"
                "?Privacy_Accessibility"
            )
        )

    def _autostart_geaendert(self) -> None:
        """Trägt die Anwendung ins Anmeldeobjekt ein oder entfernt sie wieder."""
        gewuenscht = self.schalter_autostart.isChecked()
        try:
            from zeiterfassung.system.autostart import backend, ermittle_programm

            dienst = backend()
            if gewuenscht:
                programm, argumente = ermittle_programm()
                dienst.aktiviere(programm, argumente)
            else:
                dienst.deaktiviere()
        except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
            QMessageBox.warning(self, "Automatischer Start", str(fehler))
            self.schalter_autostart.setChecked(not gewuenscht)
            return

        einstellungen.speichere_autostart_aktiv(self.kontext.conn, gewuenscht)
        self._aktualisiere_autostart()
        self.kontext.bus.status_meldung.emit(
            "Automatischer Start eingerichtet" if gewuenscht else "Automatischer Start entfernt",
            4000,
        )

    def _aktualisiere_autostart(self) -> None:
        """Zeigt, ob der Eintrag tatsächlich besteht.

        Gefragt wird das **System**, nicht die Einstellung: Wurde der Eintrag von
        Hand gelöscht, würde die Anzeige sonst dauerhaft etwas Falsches behaupten.
        """
        try:
            from zeiterfassung.system.autostart import backend

            dienst = backend()
            aktiv = dienst.ist_aktiv()
            self.schalter_autostart.blockSignals(True)
            self.schalter_autostart.setChecked(aktiv)
            self.schalter_autostart.blockSignals(False)
            self.anzeige_autostart.setText(f"Eingerichtet über: {dienst.beschreibung}")
        except Exception:  # noqa: BLE001 — auf unbekannten Systemen still bleiben
            self.schalter_autostart.setChecked(False)
            self.anzeige_autostart.setText(
                "Auf diesem System lässt sich der automatische Start nicht einrichten."
            )

    def _aktualisiere_sicherungsanzeige(self) -> None:
        vorhandene = liste_sicherungen()
        if not vorhandene:
            self.anzeige_sicherungen.setText("Es gibt noch keine Sicherungen.")
            return

        neueste = vorhandene[0]
        from datetime import datetime

        zeitpunkt = datetime.fromtimestamp(neueste.stat().st_mtime).strftime("%d.%m.%Y um %H:%M")
        self.anzeige_sicherungen.setText(
            f"{len(vorhandene)} Sicherungen vorhanden · zuletzt {zeitpunkt} · "
            f"Ort: {neueste.parent}"
        )

    # -- Sicherung ------------------------------------------------------------

    def _oeffne_sicherungsdialog(self) -> None:
        """Öffnet den Sicherungsdialog: anlegen, einspielen, Ordner öffnen.

        Anlegen und Einspielen liegen bewusst nicht mehr als Schaltflächen in der
        Einstellungsseite: Beides braucht einen Blick auf die vorhandenen Stände —
        welchen spiele ich ein, wann ist er entstanden —, und dafür ist ein Dialog
        der richtige Ort.
        """
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        dialog = SicherungDialog(self.kontext, eltern=self)
        dialog.exec()
        # Auch ohne Einspielen kann sich etwas geändert haben (neue Sicherung).
        self._aktualisiere_sicherungsanzeige()

    def _oeffne_sicherungsordner(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from zeiterfassung.pfade import backup_verzeichnis, stelle_sicher

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(stelle_sicher(backup_verzeichnis()))))

    # -- Zurücksetzen ---------------------------------------------------------

    def _oeffne_zuruecksetzen(self) -> None:
        """Öffnet die Danger-Aktion: alle Daten löschen, Sicherungen behalten."""
        from zeiterfassung.ui.dialog_zuruecksetzen import ZuruecksetzenDialog

        dialog = ZuruecksetzenDialog(self.kontext, eltern=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        geloescht = dialog.geloescht
        if geloescht is not None:
            self.kontext.bus.status_meldung.emit(
                f"Alle Daten zurückgesetzt — {geloescht.zeiteintraege} Zeiteinträge und "
                f"{geloescht.projekte} Projekte entfernt.",
                8000,
            )

        # Das Löschen hat die Einstellungen auf die Vorgaben zurückgesetzt; die
        # Felder dieser Seite zeigen noch die alten Werte.
        self.laden()


def _als_stunden(minuten: int) -> str:
    """Formatiert Minuten als Stundenangabe mit einer Nachkommastelle."""
    stunden = minuten / 60
    return f"{stunden:.1f} h".replace(".", ",")


def _tage_feld() -> QDoubleSpinBox:
    """Ein Eingabefeld für eine Anzahl von Urlaubstagen."""
    feld = QDoubleSpinBox()
    feld.setDecimals(1)
    feld.setSingleStep(0.5)
    feld.setRange(0.0, 365.0)
    feld.setSuffix(" Tage")
    feld.setToolTip("Halbe Tage sind möglich, etwa 2,5 für einen halben Urlaubstag.")
    return feld
