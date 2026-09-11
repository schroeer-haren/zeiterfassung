"""Urlaub oder Krankheit für einen ganzen Zeitraum eintragen.

Für die zwei Wochen Sommerurlaub: von einem Datum bis zum anderen, ein Grund —
fertig. Einzeltage mit halbem Umfang bleiben im Tagesdialog; hier geht es um
ganze Tage über eine Spanne.

**Angesagt wird vorher, was geschieht.** Wer einen Zeitraum wählt, sieht sofort,
wie viele Arbeitstage eingetragen werden und wie viele Tage übersprungen werden
— Wochenenden und Feiertage. Sonst wunderte er sich über eine kürzere
Urlaubsliste als erwartet.
"""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.konstanten import AbwesenheitsArt
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.services.urlaubszeitraum import beschreibe_zeitraum, trage_zeitraum_ein
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar

#: Die Arten, die sich hier eintragen lassen. Urlaub steht oben — der häufige Fall.
ARTEN = (
    AbwesenheitsArt.URLAUB,
    AbwesenheitsArt.KRANK,
    AbwesenheitsArt.FREIZEITAUSGLEICH,
)

#: Wie viele Tage die Vorschau höchstens umfasst. Wer ein ganzes Jahr einträgt,
#: wartet sonst auf eine Rechnung, die niemand liest.
HOECHSTDAUER_TAGE = 400


class UrlaubszeitraumDialog(QDialog):
    """Fragt Von, Bis und den Grund ab und trägt danach die Arbeitstage ein."""

    def __init__(
        self,
        kontext: Kontext,
        *,
        von: date | None = None,
        bis: date | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.kontext = kontext
        self._eingetragen = 0

        self.setWindowTitle("Zeitraum eintragen")
        self.setMinimumWidth(460)
        self._baue_oberflaeche()

        start = von or date.today()
        self.feld_von.setDate(QDate(start.year, start.month, start.day))
        ende = bis or start
        self.feld_bis.setDate(QDate(ende.year, ende.month, ende.day))
        self._aktualisiere_vorschau()
        mache_tab_erreichbar(self)

    # -- Aufbau ---------------------------------------------------------------

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)

        erklaerung = QLabel(
            "Eingetragen wird nur an Arbeitstagen. Wochenenden und Feiertage "
            "bekommen keinen Urlaub — das Soll ist dort ohnehin null, ein "
            "Eintrag würde nur den Anspruch verbrauchen."
        )
        erklaerung.setWordWrap(True)
        erklaerung.setEnabled(False)
        layout.addWidget(erklaerung)

        formular = QFormLayout()

        self.feld_von = QDateEdit()
        self.feld_von.setCalendarPopup(True)
        self.feld_von.setDisplayFormat("dd.MM.yyyy")
        self.feld_von.dateChanged.connect(self._aktualisiere_vorschau)
        formular.addRow("Von", self.feld_von)

        self.feld_bis = QDateEdit()
        self.feld_bis.setCalendarPopup(True)
        self.feld_bis.setDisplayFormat("dd.MM.yyyy")
        self.feld_bis.dateChanged.connect(self._aktualisiere_vorschau)
        formular.addRow("Bis", self.feld_bis)

        self.auswahl_art = QComboBox()
        for art in ARTEN:
            self.auswahl_art.addItem(art.bezeichnung, art)
        formular.addRow("Grund", self.auswahl_art)

        self.feld_notiz = QLineEdit()
        self.feld_notiz.setPlaceholderText("optional")
        formular.addRow("Notiz", self.feld_notiz)

        layout.addLayout(formular)

        self.anzeige_vorschau = QLabel()
        self.anzeige_vorschau.setWordWrap(True)
        schrift = self.anzeige_vorschau.font()
        schrift.setBold(True)
        self.anzeige_vorschau.setFont(schrift)
        layout.addWidget(self.anzeige_vorschau)

        knoepfe = QDialogButtonBox()
        self.knopf_speichern = knoepfe.addButton(
            "Eintragen", QDialogButtonBox.ButtonRole.AcceptRole
        )
        knoepfe.addButton("Abbrechen", QDialogButtonBox.ButtonRole.RejectRole)
        knoepfe.accepted.connect(self._trage_ein)
        knoepfe.rejected.connect(self.reject)
        layout.addWidget(knoepfe)

    # -- Werte ----------------------------------------------------------------

    def _als_datum(self, feld: QDateEdit) -> date:
        qdatum = feld.date()
        return date(qdatum.year(), qdatum.month(), qdatum.day())

    def von(self) -> date:
        return self._als_datum(self.feld_von)

    def bis(self) -> date:
        return self._als_datum(self.feld_bis)

    def _aktualisiere_vorschau(self) -> None:
        """Sagt an, was das Eintragen bewirken würde — noch vor dem Klick."""
        if (self.bis() - self.von()).days > HOECHSTDAUER_TAGE:
            self.anzeige_vorschau.setText(
                "Der Zeitraum ist länger als ein Jahr. Bitte eingrenzen."
            )
            self.knopf_speichern.setEnabled(False)
            return

        self.knopf_speichern.setEnabled(True)
        self.anzeige_vorschau.setText(
            beschreibe_zeitraum(self.kontext, von=self.von(), bis=self.bis())
        )

    # -- Aktionen -------------------------------------------------------------

    def _trage_ein(self) -> None:
        self._eingetragen = trage_zeitraum_ein(
            self.kontext,
            von=self.von(),
            bis=self.bis(),
            art=self.auswahl_art.currentData(),
            notiz=self.feld_notiz.text().strip(),
        )
        self.accept()

    @property
    def eingetragen(self) -> int:
        """Wie viele Tage eingetragen wurden — nach ``accept()`` auslesbar."""
        return self._eingetragen
