"""Reiter „Heute": die Zeiteinträge eines Tages."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.db import repo_abwesenheiten, repo_eintraege, repo_projekte
from zeiterfassung.domain.modelle import Zeiteintrag
from zeiterfassung.domain.zeit import formatiere_dauer, formatiere_uhrzeit
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.dialog_eintrag import EintragDialog
from zeiterfassung.ui.lokalisierung import formatiere_datum
from zeiterfassung.ui.styling import farbe_fuer_saldo, formatiere_saldo

EIN_TAG = timedelta(days=1)


class TagAnsicht(QWidget):
    """Zeigt und bearbeitet die Einträge eines einzelnen Tages."""

    SPALTEN = ("Von", "Bis", "Dauer", "Projekt", "Notiz")

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._datum = date.today()

        layout = QVBoxLayout(self)
        layout.addLayout(self._baue_kopfzeile())
        layout.addWidget(self._baue_tabelle())
        layout.addLayout(self._baue_knopfzeile())

        self.kontext.bus.eintraege_geaendert.connect(self.aktualisieren)
        self.kontext.bus.abwesenheiten_geaendert.connect(self.aktualisieren)
        self.kontext.bus.einstellungen_geaendert.connect(self.aktualisieren)
        self.kontext.bus.daten_neu_geladen.connect(self.aktualisieren)

        self.aktualisieren()

    # -- Aufbau ---------------------------------------------------------------

    def _baue_kopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()

        self.knopf_zurueck = QPushButton("◀")
        self.knopf_zurueck.setFixedWidth(40)
        self.knopf_zurueck.setToolTip("Vorheriger Tag")
        self.knopf_zurueck.clicked.connect(lambda: self._verschiebe(-1))

        self.knopf_heute = QPushButton("Heute")
        self.knopf_heute.clicked.connect(self._zeige_heute)

        self.knopf_vor = QPushButton("▶")
        self.knopf_vor.setFixedWidth(40)
        self.knopf_vor.setToolTip("Nächster Tag")
        self.knopf_vor.clicked.connect(lambda: self._verschiebe(1))

        self.anzeige_datum = QLabel()
        schrift = self.anzeige_datum.font()
        schrift.setPointSize(schrift.pointSize() + 3)
        schrift.setBold(True)
        self.anzeige_datum.setFont(schrift)

        zeile.addWidget(self.knopf_zurueck)
        zeile.addWidget(self.knopf_heute)
        zeile.addWidget(self.knopf_vor)
        zeile.addSpacing(12)
        zeile.addWidget(self.anzeige_datum)
        zeile.addStretch()

        self.anzeige_summe = QLabel()
        summen_schrift = self.anzeige_summe.font()
        summen_schrift.setBold(True)
        self.anzeige_summe.setFont(summen_schrift)
        zeile.addWidget(self.anzeige_summe)

        return zeile

    def _baue_tabelle(self) -> QTableWidget:
        self.tabelle = QTableWidget(0, len(self.SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(self.SPALTEN)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.doubleClicked.connect(self._bearbeite)
        self.tabelle.itemSelectionChanged.connect(self._aktualisiere_knoepfe)

        kopf = self.tabelle.horizontalHeader()
        for spalte in range(len(self.SPALTEN) - 1):
            kopf.setSectionResizeMode(spalte, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(len(self.SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)

        return self.tabelle

    def _baue_knopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()

        self.knopf_neu = QPushButton("Eintrag hinzufügen")
        self.knopf_neu.setDefault(True)
        self.knopf_neu.clicked.connect(self._neu)

        self.knopf_bearbeiten = QPushButton("Bearbeiten")
        self.knopf_bearbeiten.clicked.connect(self._bearbeite)

        self.knopf_loeschen = QPushButton("Löschen")
        self.knopf_loeschen.clicked.connect(self._loesche)

        zeile.addWidget(self.knopf_neu)
        zeile.addWidget(self.knopf_bearbeiten)
        zeile.addWidget(self.knopf_loeschen)
        zeile.addStretch()

        self.hinweis_abwesenheit = QLabel()
        self.hinweis_abwesenheit.setStyleSheet("color: #B45309; font-weight: 600;")
        zeile.addWidget(self.hinweis_abwesenheit)

        return zeile

    # -- Daten ----------------------------------------------------------------

    def aktueller_tag(self) -> date:
        return self._datum

    def zeige_datum(self, datum: date) -> None:
        """Wechselt auf einen bestimmten Tag."""
        self._datum = datum
        self.kontext.bus.status_meldung.emit(f"Tag gewechselt: {formatiere_datum(datum, True)}", 5000)
        self.aktualisieren()

    def _verschiebe(self, tage: int) -> None:
        self._datum += timedelta(days=tage)
        self.aktualisieren()

    def _zeige_heute(self) -> None:
        self._datum = date.today()
        self.aktualisieren()

    def aktualisieren(self) -> None:
        """Baut Tabelle und Summen vollständig neu auf."""
        self.anzeige_datum.setText(formatiere_datum(self._datum, mit_wochentag=True))

        eintraege = repo_eintraege.fuer_tag(self.kontext.conn, self._datum)
        self._fuelle_tabelle(eintraege)
        self._aktualisiere_summen(eintraege)
        self._zeige_abwesenheit()
        self._aktualisiere_knoepfe()

    def _fuelle_tabelle(self, eintraege: list[Zeiteintrag]) -> None:
        self.tabelle.setRowCount(len(eintraege))
        for zeile, eintrag in enumerate(eintraege):
            von = QTableWidgetItem(formatiere_uhrzeit(eintrag.start_min))
            von.setData(Qt.ItemDataRole.UserRole, eintrag.id)
            self.tabelle.setItem(zeile, 0, von)

            bis_text = formatiere_uhrzeit(eintrag.ende_min)
            if eintrag.folgetag:
                bis_text += "  (Folgetag)"
            self.tabelle.setItem(zeile, 1, QTableWidgetItem(bis_text))

            dauer = QTableWidgetItem(formatiere_dauer(eintrag.dauer_min))
            dauer.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tabelle.setItem(zeile, 2, dauer)

            projekt = repo_projekte.nach_id(self.kontext.conn, eintrag.projekt_id)
            name = projekt.name if projekt else "— gelöscht —"
            projekt_item = QTableWidgetItem(f"● {name}")
            if projekt is not None:
                projekt_item.setForeground(QColor(projekt.farbe))
            self.tabelle.setItem(zeile, 3, projekt_item)

            self.tabelle.setItem(zeile, 4, QTableWidgetItem(eintrag.notiz))

    def _aktualisiere_summen(self, eintraege: list[Zeiteintrag]) -> None:
        from zeiterfassung.domain.modelle import TagesWert
        from zeiterfassung.domain.soll import tagessoll

        ist = sum(eintrag.dauer_min for eintrag in eintraege)
        arbeitszeit = self.kontext.arbeitszeit
        abwesenheiten = repo_abwesenheiten.fuer_tag(self.kontext.conn, self._datum)
        soll = tagessoll(
            arbeitszeit,
            self._datum,
            feiertage=self.kontext.feiertage,
            abwesenheiten=abwesenheiten,
        )

        wert = TagesWert(datum=self._datum, ist_min=ist, soll_min=soll)
        saldo_farbe = farbe_fuer_saldo(wert.saldo_min)

        feiertag = self.kontext.feiertage.name(self._datum)
        zusatz = f"   ·   {feiertag}" if feiertag else ""
        self.anzeige_summe.setText(
            f"Ist {formatiere_dauer(ist)} h   ·   Soll {formatiere_dauer(soll)} h   ·   "
            f"Saldo <span style='color:{saldo_farbe}'>{formatiere_saldo(wert.saldo_min)}</span>"
            f"{zusatz}"
        )
        self.anzeige_summe.setTextFormat(Qt.TextFormat.RichText)

    def _zeige_abwesenheit(self) -> None:
        """Blendet einen Hinweis ein, wenn der Tag eine Abwesenheit ist."""
        eintraege = repo_abwesenheiten.fuer_tag(self.kontext.conn, self._datum)
        if not eintraege:
            self.hinweis_abwesenheit.setText("")
            return

        texte = []
        for eintrag in eintraege:
            umfang = "ganzer Tag" if eintrag.ist_ganzer_tag else "halber Tag"
            texte.append(f"{eintrag.art.bezeichnung} ({umfang})")
        self.hinweis_abwesenheit.setText(" · ".join(texte))

    def _gewaehlter_eintrag(self) -> Zeiteintrag | None:
        zeile = self.tabelle.currentRow()
        if zeile < 0:
            return None
        element = self.tabelle.item(zeile, 0)
        if element is None:
            return None
        return repo_eintraege.nach_id(self.kontext.conn, element.data(Qt.ItemDataRole.UserRole))

    def _aktualisiere_knoepfe(self) -> None:
        vorhanden = self._gewaehlter_eintrag() is not None
        self.knopf_bearbeiten.setEnabled(vorhanden)
        self.knopf_loeschen.setEnabled(vorhanden)

    # -- Aktionen -------------------------------------------------------------

    def _neu(self) -> None:
        dialog = EintragDialog(self.kontext, datum=self._datum, parent=self)
        dialog.exec()
        self.aktualisieren()

    def _bearbeite(self) -> None:
        eintrag = self._gewaehlter_eintrag()
        if eintrag is None:
            return
        dialog = EintragDialog(self.kontext, datum=eintrag.datum, eintrag=eintrag, parent=self)
        dialog.exec()
        self.aktualisieren()

    def _loesche(self) -> None:
        eintrag = self._gewaehlter_eintrag()
        if eintrag is None or eintrag.id is None:
            return

        antwort = QMessageBox.question(
            self,
            "Eintrag löschen",
            f"Eintrag von {formatiere_uhrzeit(eintrag.start_min)} bis "
            f"{formatiere_uhrzeit(eintrag.ende_min)} wirklich löschen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        repo_eintraege.loeschen(self.kontext.conn, eintrag.id)
        self.kontext.bus.eintraege_geaendert.emit()
        self.kontext.bus.status_meldung.emit("Eintrag gelöscht", 4000)
        self.aktualisieren()
