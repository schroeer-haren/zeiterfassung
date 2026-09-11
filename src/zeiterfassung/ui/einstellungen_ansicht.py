"""Reiter „Einstellungen": Arbeitszeit, Urlaub, Feiertage, Darstellung, Sicherung."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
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
from zeiterfassung.services.backup import erstelle_sicherung, liste_sicherungen, stelle_wieder_her
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.styling import farbe_fuer_saldo, formatiere_saldo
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
        layout.addWidget(self._gruppe_sicherung())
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

        self.feld_urlaubsanspruch = DauerEingabe(0)
        formular.addRow("Urlaubsanspruch im Jahr", self.feld_urlaubsanspruch)

        self.feld_uebertrag = DauerEingabe(0)
        formular.addRow("Übertrag aus dem Vorjahr", self.feld_uebertrag)

        self.feld_ueberstunden_start = DauerEingabe(0)
        formular.addRow("Überstunden zu Jahresbeginn", self.feld_ueberstunden_start)

        hinweis = QLabel(
            "Die Angaben gelten für die Dauer in Stunden. Ein halber Urlaubstag wird "
            "beim Erfassen der Abwesenheit angegeben, nicht hier."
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

    def _gruppe_sicherung(self) -> QGroupBox:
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
        layout.addLayout(formular)

        self.anzeige_sicherungen = QLabel()
        self.anzeige_sicherungen.setEnabled(False)
        layout.addWidget(self.anzeige_sicherungen)

        knoepfe = QHBoxLayout()
        knopf_jetzt = QPushButton("Jetzt sichern")
        knopf_jetzt.clicked.connect(self._sichere_jetzt)

        knopf_wiederherstellen = QPushButton("Sicherung einspielen …")
        knopf_wiederherstellen.clicked.connect(self._stelle_wieder_her)

        knopf_ordner = QPushButton("Sicherungsordner öffnen")
        knopf_ordner.clicked.connect(self._oeffne_sicherungsordner)

        knoepfe.addWidget(knopf_jetzt)
        knoepfe.addWidget(knopf_wiederherstellen)
        knoepfe.addWidget(knopf_ordner)
        knoepfe.addStretch()
        layout.addLayout(knoepfe)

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

        # Urlaub wird in halben Tagen geführt; angezeigt werden Stunden eines
        # Achtstundentags — das ist die Einheit, in der Menschen darüber sprechen.
        acht_stunden = 480
        self.feld_urlaubsanspruch.setze_minuten(
            round(arbeitszeit.urlaubsanspruch_halbtage / HALBTAGE_PRO_TAG * acht_stunden)
        )
        self.feld_uebertrag.setze_minuten(
            round(arbeitszeit.uebertrag_halbtage / HALBTAGE_PRO_TAG * acht_stunden)
        )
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
        self.kontext.conn.commit()

        self.kontext.bus.einstellungen_geaendert.emit()
        self.kontext.bus.status_meldung.emit("Einstellungen gespeichert", 4000)

    def _pruefe(self) -> str | None:
        for feld in (
            self.feld_wochenarbeitszeit,
            *self._wochentag_felder,
            self.feld_urlaubsanspruch,
            self.feld_uebertrag,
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
        acht_stunden = 480
        return Arbeitszeit(
            wochenarbeitszeit_min=self.feld_wochenarbeitszeit.minuten(),
            wochentag_soll=tuple(feld.minuten() for feld in self._wochentag_felder),
            bundesland=self.auswahl_bundesland.currentData(),
            urlaubsanspruch_halbtage=round(
                self.feld_urlaubsanspruch.minuten() / acht_stunden * HALBTAGE_PRO_TAG
            ),
            uebertrag_halbtage=round(
                self.feld_uebertrag.minuten() / acht_stunden * HALBTAGE_PRO_TAG
            ),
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

    def _sichere_jetzt(self) -> None:
        try:
            ziel = erstelle_sicherung(conn=self.kontext.conn)
        except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
            QMessageBox.warning(self, "Sicherung", f"Die Sicherung ist fehlgeschlagen:\n\n{fehler}")
            return

        self._aktualisiere_sicherungsanzeige()
        self.kontext.bus.status_meldung.emit(f"Sicherung angelegt: {ziel.name}", 6000)

    def _stelle_wieder_her(self) -> None:
        vorhandene = liste_sicherungen()
        if not vorhandene:
            QMessageBox.information(
                self, "Wiederherstellen", "Es gibt noch keine Sicherung zum Einspielen."
            )
            return

        from zeiterfassung.pfade import datenbank_pfad

        startordner = str(vorhandene[0].parent)
        ausgewaehlt, _ = QFileDialog.getOpenFileName(
            self,
            "Sicherung auswählen",
            startordner,
            "Sicherungen (*.db)",
        )
        if not ausgewaehlt:
            return

        from pathlib import Path

        antwort = QMessageBox.question(
            self,
            "Wiederherstellen",
            "Der aktuelle Datenbestand wird durch die Sicherung ersetzt.\n\n"
            "Der jetzige Stand wird vorher automatisch beiseitegelegt, damit sich "
            "das Einspielen rückgängig machen lässt.\n\nFortfahren?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        try:
            self.kontext.schliessen()
            stelle_wieder_her(Path(ausgewaehlt), ziel=datenbank_pfad())
        except Exception as fehler:  # noqa: BLE001
            QMessageBox.critical(self, "Wiederherstellen", f"Fehlgeschlagen:\n\n{fehler}")
            return

        QMessageBox.information(
            self,
            "Wiederherstellen",
            "Die Sicherung wurde eingespielt. Bitte die Anwendung neu starten.",
        )
        from PySide6.QtWidgets import QApplication

        QApplication.instance().quit()

    def _oeffne_sicherungsordner(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from zeiterfassung.pfade import backup_verzeichnis, stelle_sicher

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(stelle_sicher(backup_verzeichnis()))))


def _als_stunden(minuten: int) -> str:
    """Formatiert Minuten als Stundenangabe mit einer Nachkommastelle."""
    stunden = minuten / 60
    return f"{stunden:.1f} h".replace(".", ",")
