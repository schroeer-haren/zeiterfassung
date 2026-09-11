"""Urlaub, Krankheit oder Freizeitausgleich für einen Tag eintragen.

Erreichbar aus der Tagesansicht — dort, wo man sonst seine Zeiten erfasst. Wer
an einem Tag nicht gearbeitet hat, soll das nicht in einem entfernten Menü
suchen müssen.

**Ein Tag hat höchstens eine Abwesenheit.** Zweimal Urlaub an derselben Stelle
einzutragen wäre kein zweiter Urlaubstag, sondern ein Widerspruch: Das Soll
sänke doppelt, und die Urlaubsrechnung zählte zwei Tage. Der Dialog ändert
deshalb den vorhandenen Eintrag, statt einen zweiten anzulegen.

Was der Eintrag bewirkt: Das Tagessoll sinkt anteilig — bei einem halben Tag auf
die Hälfte, bei einem ganzen auf null. Bei Krankheit und Freizeitausgleich
ebenso; nur **Urlaub** verbraucht zusätzlich den Urlaubsanspruch.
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
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.db import repo_abwesenheiten
from zeiterfassung.domain.modelle import HALBTAGE_PRO_TAG, Abwesenheit
from zeiterfassung.konstanten import AbwesenheitsArt
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar

#: Die Arten, die sich hier eintragen lassen — in der Reihenfolge, in der man
#: sie braucht. Urlaub ist der häufigste Fall und steht deshalb oben.
ARTEN = (
    AbwesenheitsArt.URLAUB,
    AbwesenheitsArt.KRANK,
    AbwesenheitsArt.FREIZEITAUSGLEICH,
)

#: Der Umfang, den ein Tag haben kann.
UMFAENGE = (
    ("Ganzer Tag", HALBTAGE_PRO_TAG),
    ("Halber Tag", HALBTAGE_PRO_TAG // 2),
)


class AbwesenheitDialog(QDialog):
    """Trägt eine Abwesenheit für einen Tag ein, ändert oder entfernt sie."""

    def __init__(self, kontext: Kontext, *, datum: date, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._datum = datum
        self._vorhanden = self._lade_vorhandene()

        self.setWindowTitle("Abwesenheit eintragen")
        self.setMinimumWidth(420)
        self._baue_oberflaeche()
        self._fuelle_werte()
        mache_tab_erreichbar(self)

    # -- Aufbau ---------------------------------------------------------------

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)

        erklaerung = QLabel(
            "An einem Tag mit Abwesenheit gilt kein Soll — bei einem halben Tag "
            "die Hälfte davon. Nur Urlaub verbraucht zusätzlich den Anspruch."
        )
        erklaerung.setWordWrap(True)
        erklaerung.setEnabled(False)
        layout.addWidget(erklaerung)

        formular = QFormLayout()

        self.feld_datum = QDateEdit()
        self.feld_datum.setCalendarPopup(True)
        self.feld_datum.setDisplayFormat("dd.MM.yyyy")
        formular.addRow("Datum", self.feld_datum)

        self.auswahl_art = QComboBox()
        for art in ARTEN:
            self.auswahl_art.addItem(art.bezeichnung, art)
        formular.addRow("Grund", self.auswahl_art)

        self.auswahl_umfang = QComboBox()
        for beschriftung, halbtage in UMFAENGE:
            self.auswahl_umfang.addItem(beschriftung, halbtage)
        formular.addRow("Umfang", self.auswahl_umfang)

        self.feld_notiz = QLineEdit()
        self.feld_notiz.setPlaceholderText("optional")
        formular.addRow("Notiz", self.feld_notiz)

        layout.addLayout(formular)

        self.knopfleiste = QDialogButtonBox()
        self.knopfleiste.addButton("Speichern", QDialogButtonBox.ButtonRole.AcceptRole)
        self.knopfleiste.addButton("Abbrechen", QDialogButtonBox.ButtonRole.RejectRole)
        self.knopfleiste.accepted.connect(self._speichere)
        self.knopfleiste.rejected.connect(self.reject)

        # Eine Zeile, nicht zwei: „Entfernen" steht links, abgesetzt von
        # Speichern und Abbrechen. In einer eigenen Zeile darüber läse es sich
        # wie ein Formularfeld statt wie eine Aktion — und die Knopfzeile darunter
        # wirkte abgeschnitten.
        zeile = QHBoxLayout()
        self.knopf_entfernen = QPushButton("Abwesenheit entfernen")
        self.knopf_entfernen.clicked.connect(self._entferne)
        # Nur sichtbar, wenn es etwas zu entfernen gibt.
        self.knopf_entfernen.setVisible(self._vorhanden is not None)
        zeile.addWidget(self.knopf_entfernen)
        zeile.addStretch()
        zeile.addWidget(self.knopfleiste)
        layout.addLayout(zeile)

    def _lade_vorhandene(self) -> Abwesenheit | None:
        """Die Abwesenheit dieses Tages, falls es eine gibt.

        Mehrere sind nicht vorgesehen; sollte es sie dennoch geben, wird die
        erste genommen — der Dialog legt dann keinen weiteren an.
        """
        vorhandene = repo_abwesenheiten.fuer_tag(self.kontext.conn, self._datum)
        return vorhandene[0] if vorhandene else None

    def _fuelle_werte(self) -> None:
        self.feld_datum.setDate(
            QDate(self._datum.year, self._datum.month, self._datum.day)
        )

        if self._vorhanden is None:
            return

        stelle = self.auswahl_art.findData(self._vorhanden.art)
        if stelle >= 0:
            self.auswahl_art.setCurrentIndex(stelle)

        stelle = self.auswahl_umfang.findData(self._vorhanden.halbtage)
        if stelle >= 0:
            self.auswahl_umfang.setCurrentIndex(stelle)

        self.feld_notiz.setText(self._vorhanden.notiz)

    # -- Aktionen -------------------------------------------------------------

    def _gewaehltes_datum(self) -> date:
        qdatum = self.feld_datum.date()
        return date(qdatum.year(), qdatum.month(), qdatum.day())

    def _speichere(self) -> None:
        """Legt an oder ändert — ein zweiter Eintrag entstünde sonst."""
        abwesenheit = Abwesenheit(
            id=self._vorhanden.id if self._vorhanden else None,
            datum=self._gewaehltes_datum(),
            art=self.auswahl_art.currentData(),
            halbtage=self.auswahl_umfang.currentData(),
            notiz=self.feld_notiz.text().strip(),
        )

        if self._vorhanden is None:
            repo_abwesenheiten.anlegen(self.kontext.conn, abwesenheit)
        else:
            repo_abwesenheiten.aktualisieren(self.kontext.conn, abwesenheit)

        self._melde()
        self.accept()

    def _entferne(self) -> None:
        if self._vorhanden is None or self._vorhanden.id is None:
            return
        repo_abwesenheiten.loeschen(self.kontext.conn, self._vorhanden.id)
        self._melde()
        self.accept()

    def _melde(self) -> None:
        """Sagt den Ansichten, dass sich etwas geändert hat.

        Das Soll des Tages hängt an den Abwesenheiten — Tages- und Wochenansicht
        müssen neu rechnen, sonst zeigten sie einen veralteten Saldo.
        """
        self.kontext.bus.abwesenheiten_geaendert.emit()
        self.kontext.bus.daten_neu_geladen.emit()
