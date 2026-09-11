"""Dialog zum Anlegen und Bearbeiten eines Projekts."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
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

from zeiterfassung.domain.modelle import Projekt
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.styling import projektfarbe
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar


class ProjektDialog(QDialog):
    """Erfasst Name, Beschreibung, Farbe und Aktiv-Zustand eines Projekts."""

    def __init__(
        self,
        kontext: Kontext,
        projekt: Projekt | None = None,
        *,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.kontext = kontext
        self._projekt = projekt

        self.setWindowTitle("Projekt bearbeiten" if projekt else "Neues Projekt")
        self.setMinimumWidth(420)
        self._baue_oberflaeche()
        self._fuelle_werte()
        mache_tab_erreichbar(self)

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)

        formular = QFormLayout()
        self.feld_name = QLineEdit()
        self.feld_name.setPlaceholderText("z. B. Webseite, Kundenprojekt, Fortbildung")
        formular.addRow("Name", self.feld_name)

        self.feld_beschreibung = QLineEdit()
        self.feld_beschreibung.setPlaceholderText("optional")
        formular.addRow("Beschreibung", self.feld_beschreibung)

        farbzeile = QHBoxLayout()
        self.farbvorschau = QLabel()
        self.farbvorschau.setFixedSize(28, 28)
        farbzeile.addWidget(self.farbvorschau)

        knopf_farbe = QPushButton("Farbe wählen …")
        knopf_farbe.clicked.connect(self._waehle_farbe)
        farbzeile.addWidget(knopf_farbe)
        farbzeile.addStretch()

        behaelter = QWidget()
        behaelter.setLayout(farbzeile)
        formular.addRow("Farbe", behaelter)

        self.schalter_aktiv = QCheckBox("Projekt ist aktiv")
        formular.addRow("", self.schalter_aktiv)

        layout.addLayout(formular)

        hinweis = QLabel(
            "Inaktive Projekte erscheinen nicht mehr in der Auswahl neuer Einträge. "
            "Bereits erfasste Zeiten bleiben erhalten."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        layout.addWidget(hinweis)

        knopfleiste = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        knopfleiste.button(QDialogButtonBox.StandardButton.Ok).setText("Speichern")
        knopfleiste.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        knopfleiste.accepted.connect(self._pruefe_und_akzeptiere)
        knopfleiste.rejected.connect(self.reject)
        layout.addWidget(knopfleiste)

        self.feld_name.textChanged.connect(self._aktualisiere_ok_knopf)
        self._knopfleiste = knopfleiste

    def _fuelle_werte(self) -> None:
        if self._projekt is not None:
            self.feld_name.setText(self._projekt.name)
            self.feld_beschreibung.setText(self._projekt.beschreibung)
            self.schalter_aktiv.setChecked(self._projekt.aktiv)
            self._farbe = self._projekt.farbe
        else:
            self._farbe = projektfarbe(self._naechste_farbe())
            self.schalter_aktiv.setChecked(True)

        self._zeige_farbe()
        self._aktualisiere_ok_knopf()

    def _naechste_farbe(self) -> int:
        """Wählt für ein neues Projekt die nächste noch wenig genutzte Farbe."""
        from zeiterfassung.db import repo_projekte

        vorhandene = repo_projekte.alle(self.kontext.conn)
        return len(vorhandene)

    def _zeige_farbe(self) -> None:
        self.farbvorschau.setStyleSheet(
            f"background: {self._farbe}; border-radius: 6px; border: 1px solid #D1D5DB;"
        )

    def _waehle_farbe(self) -> None:
        gewaehlt = QColorDialog.getColor(QColor(self._farbe), self, "Projektfarbe")
        if gewaehlt.isValid():
            self._farbe = gewaehlt.name()
            self._zeige_farbe()

    def _aktualisiere_ok_knopf(self) -> None:
        ok = self._knopfleiste.button(QDialogButtonBox.StandardButton.Ok)
        ok.setEnabled(bool(self.feld_name.text().strip()))

    def _pruefe_und_akzeptiere(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.db import repo_projekte
        from zeiterfassung.domain.fehler import KonfliktFehler

        name = self.feld_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Projekt", "Bitte einen Namen angeben.")
            return

        # Doppelte Namen schon hier abfangen, damit die Meldung im Dialog erscheint
        # und nicht erst beim Speichern in der Liste.
        for vorhandenes in repo_projekte.alle(self.kontext.conn):
            if vorhandenes.name.casefold() == name.casefold() and (
                self._projekt is None or vorhandenes.id != self._projekt.id
            ):
                QMessageBox.warning(
                    self, "Projekt", f"Ein Projekt mit dem Namen „{name}“ gibt es bereits."
                )
                return

        try:
            self._speichere(name)
        except KonfliktFehler as fehler:
            QMessageBox.warning(self, "Projekt", str(fehler))
            return
        self.accept()

    def _speichere(self, name: str) -> None:
        from zeiterfassung.db import repo_projekte

        if self._projekt is None:
            repo_projekte.anlegen(
                self.kontext.conn,
                Projekt(
                    name=name,
                    beschreibung=self.feld_beschreibung.text().strip(),
                    farbe=self._farbe,
                    aktiv=self.schalter_aktiv.isChecked(),
                ),
            )
        else:
            from dataclasses import replace

            repo_projekte.aktualisieren(
                self.kontext.conn,
                replace(
                    self._projekt,
                    name=name,
                    beschreibung=self.feld_beschreibung.text().strip(),
                    farbe=self._farbe,
                    aktiv=self.schalter_aktiv.isChecked(),
                ),
            )
        self.kontext.bus.projekte_geaendert.emit()

    def ergebnis(self) -> Projekt | None:
        """Das gespeicherte Projekt — nach ``accept()`` auslesbar."""
        return self._projekt
