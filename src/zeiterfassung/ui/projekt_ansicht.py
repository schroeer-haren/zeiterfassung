"""Reiter „Projekte": Projekte anlegen, bearbeiten, stilllegen."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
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

from zeiterfassung.db import repo_eintraege, repo_projekte
from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.dialog_projekt import ProjektDialog
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar


class ProjektAnsicht(QWidget):
    """Liste aller Projekte mit Aktiv-Zustand."""

    SPALTEN = ("", "Name", "Beschreibung", "Status", "Stunden")

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        #: Das markierte Projekt, gemerkt über seinen Schlüssel statt über seine
        #: Zeilennummer. Die Liste ist alphabetisch sortiert; ein umbenanntes
        #: Projekt steht danach woanders, und die Zeilennummer zeigte auf ein
        #: fremdes — „Löschen" träfe das falsche.
        self._gewaehlt_id: int | None = None
        #: Wohin die Auswahl fällt, wenn es das gemerkte Projekt nicht mehr gibt.
        self._gewaehlt_zeile = 0
        #: Beim Neuaufbau meldet Qt Auswahländerungen, die niemand ausgelöst hat.
        self._im_aufbau = False

        layout = QVBoxLayout(self)

        kopfzeile = QHBoxLayout()
        ueberschrift = QLabel("Projekte")
        schrift = ueberschrift.font()
        schrift.setPointSize(schrift.pointSize() + 3)
        schrift.setBold(True)
        ueberschrift.setFont(schrift)
        kopfzeile.addWidget(ueberschrift)
        kopfzeile.addStretch()

        self.schalter_inaktive = QCheckBox("Inaktive anzeigen")
        self.schalter_inaktive.toggled.connect(self.aktualisieren)
        kopfzeile.addWidget(self.schalter_inaktive)
        layout.addLayout(kopfzeile)

        self.tabelle = QTableWidget(0, len(self.SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(self.SPALTEN)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setTabKeyNavigation(True)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.verticalHeader().setVisible(False)
        # Nur ``itemActivated``, nicht zusätzlich ``doubleClicked``: Ein
        # Doppelklick meldet auf macOS **beide** Signale nacheinander. Der erste
        # Aufruf öffnet den Dialog, der beim Speichern die Liste neu aufbaut —
        # der zweite öffnete danach einen zweiten. Unter Windows und Linux deckt
        # ``activated`` zusätzlich die Eingabetaste mit ab.
        self.tabelle.itemActivated.connect(self.bearbeite_projekt)
        self.tabelle.itemSelectionChanged.connect(self._merke_auswahl)
        self.tabelle.itemSelectionChanged.connect(self._aktualisiere_knoepfe)
        self.tabelle.setAccessibleName("Projektliste")

        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tabelle.setColumnWidth(0, 28)
        kopf.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        kopf.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tabelle)

        knopfzeile = QHBoxLayout()
        self.knopf_neu = QPushButton("Neues Projekt")
        self.knopf_neu.clicked.connect(self.neues_projekt)
        self.knopf_bearbeiten = QPushButton("Bearbeiten")
        self.knopf_bearbeiten.clicked.connect(self.bearbeite_projekt)
        self.knopf_aktiv = QPushButton("Stilllegen")
        self.knopf_aktiv.clicked.connect(self._schalte_aktiv)
        self.knopf_loeschen = QPushButton("Löschen")
        self.knopf_loeschen.clicked.connect(self.loesche_projekt)

        knopfzeile.addWidget(self.knopf_neu)
        knopfzeile.addWidget(self.knopf_bearbeiten)
        knopfzeile.addWidget(self.knopf_aktiv)
        knopfzeile.addWidget(self.knopf_loeschen)
        knopfzeile.addStretch()
        layout.addLayout(knopfzeile)

        self.hinweis = QLabel()
        self.hinweis.setEnabled(False)
        self.hinweis.setWordWrap(True)
        layout.addWidget(self.hinweis)

        self.kontext.bus.projekte_geaendert.connect(self.aktualisieren)
        self.kontext.bus.eintraege_geaendert.connect(self.aktualisieren)
        self.aktualisieren()
        mache_tab_erreichbar(self)

    # -- Daten ----------------------------------------------------------------

    def aktualisieren(self) -> None:
        """Baut die Liste vollständig neu auf."""
        # Beim Beenden wird die Datenbank geschlossen; danach darf nichts mehr
        # nachgeladen werden.
        if not self.kontext.ist_offen:
            return
        nur_aktive = not self.schalter_inaktive.isChecked()
        projekte = repo_projekte.alle(self.kontext.conn, nur_aktive=nur_aktive)

        gemerkt = self._gewaehlt_id
        vorherige_zeile = self._gewaehlt_zeile

        # Während die Zeilen entstehen, meldet Qt Auswahländerungen, die aus dem
        # Neuaufbau stammen. Sie dürfen den Merker nicht überschreiben.
        self._im_aufbau = True
        try:
            self._fuelle_zeilen(projekte)
        finally:
            self._im_aufbau = False

        if projekte:
            # Über den Schlüssel, nicht über die Zeile: Ein umbenanntes Projekt
            # steht an einer anderen Stelle, und die Zeilennummer zeigte danach
            # auf ein fremdes — „Löschen" träfe das falsche.
            zeile = self._zeile_von(projekte, gemerkt)
            if zeile < 0:
                zeile = min(vorherige_zeile, len(projekte) - 1)
            self.tabelle.setCurrentCell(zeile, max(0, self.tabelle.currentColumn()))
            self._merke_auswahl()
        else:
            self._gewaehlt_id = None
            self._gewaehlt_zeile = 0

        self._aktualisiere_knoepfe()

    def _fuelle_zeilen(self, projekte) -> None:
        """Schreibt die Zeilen der Liste."""
        self.tabelle.setRowCount(len(projekte))
        for zeile, projekt in enumerate(projekte):
            farbpunkt = QTableWidgetItem()
            farbpunkt.setBackground(QColor(projekt.farbe))
            farbpunkt.setToolTip(projekt.farbe)
            self.tabelle.setItem(zeile, 0, farbpunkt)

            name = QTableWidgetItem(projekt.name)
            name.setData(Qt.ItemDataRole.UserRole, projekt.id)
            self.tabelle.setItem(zeile, 1, name)

            self.tabelle.setItem(zeile, 2, QTableWidgetItem(projekt.beschreibung))
            self.tabelle.setItem(zeile, 3, QTableWidgetItem("aktiv" if projekt.aktiv else "inaktiv"))

            stunden = self._stunden(projekt.id)
            stunden_item = QTableWidgetItem(f"{stunden:.1f} h")
            stunden_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.tabelle.setItem(zeile, 4, stunden_item)

        if not projekte:
            self.hinweis.setText(
                "Noch keine Projekte angelegt. Zeiten lassen sich erst buchen, "
                "wenn es mindestens ein Projekt gibt."
            )
        else:
            self.hinweis.setText("")

        self._aktualisiere_knoepfe()

    def _stunden(self, projekt_id: int) -> float:
        """Summe aller je erfassten Stunden dieses Projekts."""
        eintraege = repo_eintraege.fuer_projekt(self.kontext.conn, projekt_id)
        return sum(eintrag.dauer_min for eintrag in eintraege) / 60.0

    def _gewaehltes_projekt(self):
        zeile = self.tabelle.currentRow()
        if zeile < 0:
            return None
        element = self.tabelle.item(zeile, 1)
        if element is None:
            return None
        return repo_projekte.nach_id(self.kontext.conn, element.data(Qt.ItemDataRole.UserRole))

    def _merke_auswahl(self) -> None:
        """Hält fest, was markiert ist — das Projekt, nicht die Zeile."""
        if self._im_aufbau:
            return
        zeile = self.tabelle.currentRow()
        if zeile < 0:
            return
        element = self.tabelle.item(zeile, 1)
        if element is None:
            return
        self._gewaehlt_id = element.data(Qt.ItemDataRole.UserRole)
        self._gewaehlt_zeile = zeile

    def _zeile_von(self, projekte, projekt_id: int | None) -> int:
        """Die Zeile, in der dieses Projekt steht — ``-1``, wenn es fehlt."""
        if projekt_id is None:
            return -1
        for zeile, projekt in enumerate(projekte):
            if projekt.id == projekt_id:
                return zeile
        return -1

    def _aktualisiere_knoepfe(self) -> None:
        projekt = self._gewaehltes_projekt()
        vorhanden = projekt is not None
        self.knopf_bearbeiten.setEnabled(vorhanden)
        self.knopf_loeschen.setEnabled(vorhanden)
        self.knopf_aktiv.setEnabled(vorhanden)
        self.knopf_aktiv.setText("Stilllegen" if vorhanden and projekt.aktiv else "Aktivieren")

    # -- Aktionen -------------------------------------------------------------

    def neues_projekt(self) -> None:
        dialog = ProjektDialog(self.kontext, parent=self)
        dialog.exec()
        self.aktualisieren()

    def bearbeite_projekt(self) -> None:
        projekt = self._gewaehltes_projekt()
        if projekt is None:
            return
        dialog = ProjektDialog(self.kontext, projekt, parent=self)
        dialog.exec()
        self.aktualisieren()

    def _schalte_aktiv(self) -> None:
        projekt = self._gewaehltes_projekt()
        if projekt is None or projekt.id is None:
            return
        repo_projekte.setze_aktiv(self.kontext.conn, projekt.id, not projekt.aktiv)
        self.kontext.bus.projekte_geaendert.emit()
        self.aktualisieren()

    def loesche_projekt(self) -> None:
        projekt = self._gewaehltes_projekt()
        if projekt is None or projekt.id is None:
            return

        stunden = self._stunden(projekt.id)
        if stunden > 0:
            QMessageBox.information(
                self,
                "Projekt löschen",
                f"„{projekt.name}“ hat bereits erfasste Zeiten und kann deshalb nicht "
                "gelöscht werden.\n\nStattdessen stilllegen: Das Projekt verschwindet "
                "aus der Auswahl, die Zeiten bleiben erhalten.",
            )
            return

        antwort = QMessageBox.question(
            self,
            "Projekt löschen",
            f"„{projekt.name}“ wirklich löschen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        try:
            repo_projekte.loeschen(self.kontext.conn, projekt.id)
        except DomaenenFehler as fehler:
            QMessageBox.warning(self, "Projekt löschen", str(fehler))
            return

        self.kontext.bus.projekte_geaendert.emit()
        self.aktualisieren()
