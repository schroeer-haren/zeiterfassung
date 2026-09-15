"""Dialog zum Erfassen und Bearbeiten eines Zeiteintrags."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.db import repo_eintraege, repo_projekte
from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.modelle import Zeiteintrag
from zeiterfassung.domain.zeit import (
    dauer_minuten,
    formatiere_dauer,
    formatiere_uhrzeit,
)
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.lokalisierung import formatiere_datum
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar
from zeiterfassung.ui.widgets.zeit_eingabe import ZeitEingabe


#: Welches Feld den Fokus bekommt, wenn der Dialog aus dieser Spalte der Tabelle
#: heraus geöffnet wurde. Wer in die Notizspalte doppelklickt, will die Notiz
#: ändern — nicht sich erst durchtabben. Spalten ohne eigenes Feld (Farbe, Dauer)
#: stehen nicht darin.
FELD_JE_SPALTE = {
    0: "feld_von",
    1: "feld_bis",
    3: "feld_projekt",
    4: "feld_notiz",
}


class EintragDialog(QDialog):
    """Erfasst Von, Bis, Projekt und Notiz eines Zeiteintrags.

    Beim Speichern wird geprüft, ob sich der Block mit einem bestehenden überschneidet.
    Gewarnt wird, aber nicht blockiert: Wer eine falsch erfasste Zeit korrigieren
    will, muss das tun können.
    """

    def __init__(
        self,
        kontext: Kontext,
        *,
        datum: date,
        eintrag: Zeiteintrag | None = None,
        vorschlag: tuple[int, int] | None = None,
        fokus: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.kontext = kontext
        self._eintrag = eintrag
        self._start_datum = datum
        #: Vorbelegung für einen neuen Eintrag. Beim Bearbeiten ohne Wirkung —
        #: dort zählen die Werte des Eintrags.
        self._vorschlag = vorschlag
        #: Name des Feldes, das den Fokus bekommen soll — oder ``None``.
        #: Ein neuer Eintrag beginnt bei „Von": Das Datum ist beim Erfassen schon
        #: gewählt, der erste Handgriff ist die Startzeit. Beim Bearbeiten ohne
        #: Angabe bleibt es bei der Vorgabe von Qt.
        if fokus is None and eintrag is None:
            fokus = "feld_von"
        self._fokus = fokus
        #: Erst beim Speichern gesetzt; der Löschen-Knopf nutzt es nicht.
        self.knopf_loeschen = None

        self.setWindowTitle("Eintrag bearbeiten" if eintrag else "Neuer Eintrag")
        self.setMinimumWidth(460)
        self._baue_oberflaeche()
        self._fuelle_werte()
        self._aktualisiere_dauer()
        self._setze_fokus()
        mache_tab_erreichbar(self)

    # -- Aufbau ---------------------------------------------------------------

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)
        formular = QFormLayout()

        self.feld_datum = QDateEdit()
        self.feld_datum.setCalendarPopup(True)
        self.feld_datum.setDisplayFormat("dd.MM.yyyy")
        self.feld_datum.dateChanged.connect(self._aktualisiere_dauer)
        formular.addRow("Datum", self.feld_datum)

        zeiten = QHBoxLayout()
        # Ohne Ränder: Das Layout sitzt in einem eigenen Behälter, und dessen
        # Standardrand rückte „Von" gegenüber den anderen Feldern nach rechts ein.
        zeiten.setContentsMargins(0, 0, 0, 0)
        self.feld_von = ZeitEingabe(480)
        self.feld_von.wert_geaendert.connect(self._aktualisiere_dauer)
        self.feld_bis = ZeitEingabe(660, erlaubt_24_uhr=True)
        self.feld_bis.wert_geaendert.connect(self._aktualisiere_dauer)

        zeiten.addWidget(self.feld_von)
        zeiten.addWidget(QLabel("bis"))
        zeiten.addWidget(self.feld_bis)

        # Die Dauer steht rechts neben den Zeiten und rechnet beim Tippen mit —
        # so sieht man sofort, was man gerade einträgt, ohne den Blick zu senken.
        zeiten.addSpacing(16)
        self.anzeige_dauer = QLabel()
        schrift = self.anzeige_dauer.font()
        schrift.setBold(True)
        self.anzeige_dauer.setFont(schrift)
        zeiten.addWidget(self.anzeige_dauer)
        zeiten.addStretch()

        behaelter = QWidget()
        behaelter.setLayout(zeiten)
        formular.addRow("Von – bis", behaelter)

        self.feld_projekt = QComboBox()
        formular.addRow("Projekt", self.feld_projekt)

        self.feld_notiz = QLineEdit()
        self.feld_notiz.setPlaceholderText("optional")
        formular.addRow("Notiz", self.feld_notiz)

        layout.addLayout(formular)

        self.anzeige_hinweis = QLabel()
        self.anzeige_hinweis.setWordWrap(True)
        layout.addWidget(self.anzeige_hinweis)

        knopfleiste = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        knopfleiste.button(QDialogButtonBox.StandardButton.Ok).setText("Speichern")
        knopfleiste.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        knopfleiste.accepted.connect(self._pruefe_und_akzeptiere)
        knopfleiste.rejected.connect(self.reject)

        self.knopfleiste = knopfleiste

        # Löschen steht **links**, abgesetzt von Speichern und Abbrechen: Die
        # beiden liegen nebeneinander, und ein dritter Knopf in dieser Reihe
        # wäre der, den man versehentlich trifft. Angeboten wird er nur beim
        # Bearbeiten — bei einem neuen Eintrag gäbe es nichts zu löschen.
        knopfzeile = QHBoxLayout()
        if self._eintrag is not None:
            self.knopf_loeschen = QPushButton("Löschen")
            self.knopf_loeschen.setToolTip("Diesen Eintrag entfernen")
            # Am eigenen ``clicked`` und nicht an ``accepted`` der Box: Ein Knopf
            # mit ``DestructiveRole`` löst dort nichts aus.
            self.knopf_loeschen.clicked.connect(self._loesche)
            knopfzeile.addWidget(self.knopf_loeschen)
        knopfzeile.addStretch()
        knopfzeile.addWidget(knopfleiste)
        layout.addLayout(knopfzeile)

    def _setze_fokus(self) -> None:
        """Setzt den Fokus in das Feld, das zur angeklickten Spalte gehört.

        Ohne Angabe geschieht nichts — dann entscheidet Qt, und der Dialog
        beginnt wie bisher beim ersten Feld. Ein unbekannter Name wird
        übergangen: Lieber kein Fokus als ein Absturz beim Öffnen.
        """
        if not self._fokus:
            return
        feld = getattr(self, self._fokus, None)
        if feld is None:
            return
        feld.setFocus()
        # Ein Textfeld wird dabei ausgewählt: Wer die Notiz ändern will, tippt
        # meist etwas anderes, als schon dasteht.
        if isinstance(feld, QLineEdit):
            feld.selectAll()

    def _loesche(self) -> None:
        """Entfernt den Eintrag — nach Rückfrage.

        Die Rückfrage steht hier genauso wie in der Tagesansicht: Gelöscht ist
        gelöscht, und ein Eintrag kann Arbeitszeit über Stunden sein.
        """
        if self._eintrag is None or self._eintrag.id is None:
            return

        antwort = QMessageBox.question(
            self,
            "Eintrag löschen",
            f"Eintrag von {formatiere_uhrzeit(self._eintrag.start_min)} bis "
            f"{formatiere_uhrzeit(self._eintrag.ende_min)} wirklich löschen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        repo_eintraege.loeschen(self.kontext.conn, self._eintrag.id)
        self.kontext.bus.eintraege_geaendert.emit()
        self.kontext.bus.status_meldung.emit("Eintrag gelöscht", 4000)
        self.accept()

    def _fuelle_werte(self) -> None:
        self._fuelle_projekte()

        if self._eintrag is not None:
            self.feld_datum.setDate(QDate(self._eintrag.datum.year, self._eintrag.datum.month, self._eintrag.datum.day))
            self.feld_von.setze_minuten(self._eintrag.start_min)
            self.feld_bis.setze_minuten(self._eintrag.ende_min)
            self.feld_notiz.setText(self._eintrag.notiz)
            self._waehle_projekt(self._eintrag.projekt_id)
        else:
            heute = self._start_datum
            self.feld_datum.setDate(QDate(heute.year, heute.month, heute.day))
            if self._vorschlag is not None:
                # Vorbelegt, nicht festgelegt: Der Vorschlag knüpft an den letzten
                # Eintrag des Tages an oder an die übliche Startzeit. Beides ist
                # meistens richtig und immer änderbar.
                self.feld_von.setze_minuten(self._vorschlag[0])
                self.feld_bis.setze_minuten(self._vorschlag[1])
            self._waehle_projekt(None)

    def _fuelle_projekte(self) -> None:
        """Füllt die Auswahl mit den aktiven Projekten.

        Beim Bearbeiten eines alten Eintrags kann das Projekt inzwischen inaktiv sein.
        Es wird dann zusätzlich aufgenommen, sonst ginge die Zuordnung beim Speichern
        verloren.
        """
        self.feld_projekt.clear()
        aktive = repo_projekte.alle(self.kontext.conn, nur_aktive=True)

        ids = {projekt.id for projekt in aktive}
        if self._eintrag is not None and self._eintrag.projekt_id not in ids:
            altes = repo_projekte.nach_id(self.kontext.conn, self._eintrag.projekt_id)
            if altes is not None:
                aktive = [altes, *aktive]

        for projekt in aktive:
            self.feld_projekt.addItem(projekt.name, projekt.id)

        if not aktive:
            self.feld_projekt.addItem("— kein aktives Projekt —", None)

    def _waehle_projekt(self, projekt_id: int | None) -> None:
        if projekt_id is None:
            return
        stelle = self.feld_projekt.findData(projekt_id)
        if stelle >= 0:
            self.feld_projekt.setCurrentIndex(stelle)

    # -- Live-Anzeige ---------------------------------------------------------

    def _datum(self) -> date:
        qt_datum = self.feld_datum.date()
        return date(qt_datum.year(), qt_datum.month(), qt_datum.day())

    def _aktualisiere_dauer(self) -> None:
        """Zeigt die Dauer des Blocks und warnt bei Überschneidungen."""
        von = self.feld_von.minuten()
        bis = self.feld_bis.minuten()

        try:
            dauer = dauer_minuten(von, bis)
        except ValidierungsFehler:
            self.anzeige_dauer.setText("—")
            self.anzeige_hinweis.setText("")
            return

        zusatz = " (über Mitternacht, zählt zum Starttag)" if bis < von else ""
        self.anzeige_dauer.setText(f"Dauer: {formatiere_dauer(dauer)} h{zusatz}")

        ueberschneidung = self._finde_ueberschneidung(von, bis)
        if ueberschneidung is not None:
            projekt = repo_projekte.nach_id(self.kontext.conn, ueberschneidung.projekt_id)
            name = projekt.name if projekt else "unbekannt"
            self.anzeige_hinweis.setText(
                f"⚠ Überschneidet sich mit {name} "
                f"({formatiere_dauer(ueberschneidung.start_min)}–"
                f"{formatiere_dauer(ueberschneidung.ende_min)}). "
                "Speichern ist möglich."
            )
            self.anzeige_hinweis.setStyleSheet("color: #B45309;")
        else:
            self.anzeige_hinweis.setText("")

    def _finde_ueberschneidung(self, von: int, bis: int) -> Zeiteintrag | None:
        """Sucht einen bestehenden Eintrag, der sich mit dem neuen überschneidet."""
        vorlaeufig = Zeiteintrag(
            datum=self._datum(),
            start_min=von,
            ende_min=bis,
            projekt_id=0,
            id=self._eintrag.id if self._eintrag else None,
        )
        for vorhanden in repo_eintraege.fuer_tag(self.kontext.conn, self._datum()):
            if self._eintrag is not None and vorhanden.id == self._eintrag.id:
                continue
            if vorlaeufig.ueberlappt(vorhanden):
                return vorhanden
        return None

    # -- Speichern ------------------------------------------------------------

    def _pruefe_und_akzeptiere(self) -> None:
        von = self.feld_von.minuten()
        bis = self.feld_bis.minuten()

        fehler = self.feld_von.pruefe() or self.feld_bis.pruefe()
        if fehler:
            QMessageBox.warning(self, "Eintrag", fehler)
            return

        try:
            dauer_minuten(von, bis)
        except ValidierungsFehler as fehler:
            QMessageBox.warning(self, "Eintrag", str(fehler))
            return

        projekt_id = self.feld_projekt.currentData()
        if projekt_id is None:
            QMessageBox.warning(
                self,
                "Eintrag",
                "Bitte zuerst ein Projekt anlegen — Zeiten werden immer auf ein "
                "Projekt gebucht.",
            )
            return

        self._speichere(von, bis, projekt_id)
        self.accept()

    def _speichere(self, von: int, bis: int, projekt_id: int) -> None:
        if self._eintrag is None:
            repo_eintraege.anlegen(
                self.kontext.conn,
                Zeiteintrag(
                    datum=self._datum(),
                    start_min=von,
                    ende_min=bis,
                    projekt_id=projekt_id,
                    notiz=self.feld_notiz.text().strip(),
                ),
            )
        else:
            from dataclasses import replace

            repo_eintraege.aktualisieren(
                self.kontext.conn,
                replace(
                    self._eintrag,
                    datum=self._datum(),
                    start_min=von,
                    ende_min=bis,
                    projekt_id=projekt_id,
                    notiz=self.feld_notiz.text().strip(),
                ),
            )

        self.kontext.bus.eintraege_geaendert.emit()
        self.kontext.bus.status_meldung.emit(
            f"Eintrag für {formatiere_datum(self._datum())} gespeichert", 4000
        )
