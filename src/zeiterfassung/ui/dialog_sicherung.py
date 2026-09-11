"""Der Dialog für Sicherungen: anlegen, einspielen, Ordner öffnen.

Sicherungen sind die Rückversicherung der Anwendung — deshalb bekommen sie einen
eigenen Dialog statt einiger Schaltflächen in den Einstellungen. Man sieht, welche
Stände es gibt, wann sie entstanden sind und wie groß sie sind, und kann einen davon
einspielen.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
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

from zeiterfassung.services.backup import liste_sicherungen, sichere_mit_einstellungen
from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar


def _groesse(bytes_anzahl: int) -> str:
    """Formatiert eine Dateigröße lesbar."""
    if bytes_anzahl < 1024:
        return f"{bytes_anzahl} B"
    if bytes_anzahl < 1024 * 1024:
        return f"{bytes_anzahl / 1024:.0f} KB"
    return f"{bytes_anzahl / (1024 * 1024):.1f} MB"


class SicherungDialog(QDialog):
    """Zeigt die vorhandenen Sicherungen und bietet die drei Handlungen an."""

    SPALTEN = ("Zeitpunkt", "Größe", "Datei")

    def __init__(self, kontext: Kontext, *, eltern: QWidget | None = None):
        super().__init__(eltern)
        self.kontext = kontext
        self._neu_gestartet = False

        self.setWindowTitle("Datensicherung")
        self.setMinimumWidth(620)
        self.setMinimumHeight(420)
        self._baue_oberflaeche()
        self.aktualisieren()
        mache_tab_erreichbar(self)

    # -- Aufbau ---------------------------------------------------------------

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        from zeiterfassung.services import einstellungen
        from zeiterfassung.services.backup import STANDARD_BEHALTEN

        tage = einstellungen.lade_backup_alter(self.kontext.conn)
        erklaerung = QLabel(
            "Sicherungen liegen als Dateien neben der Datenbank und bleiben auch "
            "beim Zurücksetzen erhalten. Aufbewahrt werden alle Stände der letzten "
            f"{tage} Tage; die {STANDARD_BEHALTEN} neuesten bleiben in jedem Fall. "
            "Die Dauer lässt sich in den Einstellungen ändern."
        )
        erklaerung.setWordWrap(True)
        erklaerung.setEnabled(False)
        layout.addWidget(erklaerung)

        self.tabelle = QTableWidget(0, len(self.SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(self.SPALTEN)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.itemSelectionChanged.connect(self._aktualisiere_knoepfe)
        self.tabelle.doubleClicked.connect(self._spiele_ein)

        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.tabelle)

        self.anzeige_ordner = QLabel()
        self.anzeige_ordner.setWordWrap(True)
        self.anzeige_ordner.setEnabled(False)
        layout.addWidget(self.anzeige_ordner)

        zeile = QHBoxLayout()
        self.knopf_sichern = QPushButton("Jetzt sichern")
        self.knopf_sichern.setDefault(True)
        self.knopf_sichern.clicked.connect(self._sichere)

        self.knopf_einspielen = QPushButton("Wiederherstellen …")
        self.knopf_einspielen.setToolTip(
            "Spielt die gewählte Sicherung ein. Der jetzige Stand wird vorher\n"
            "beiseitegelegt, damit sich das rückgängig machen lässt."
        )
        self.knopf_einspielen.clicked.connect(self._spiele_ein)

        self.knopf_ordner = QPushButton("Ordner öffnen")
        self.knopf_ordner.clicked.connect(self._oeffne_ordner)

        zeile.addWidget(self.knopf_sichern)
        zeile.addWidget(self.knopf_einspielen)
        zeile.addWidget(self.knopf_ordner)
        zeile.addStretch()

        self.knopf_schliessen = QPushButton("Schließen")
        self.knopf_schliessen.clicked.connect(self.reject)
        zeile.addWidget(self.knopf_schliessen)

        layout.addLayout(zeile)

    # -- Daten ----------------------------------------------------------------

    def aktualisieren(self) -> None:
        """Liest die vorhandenen Sicherungen neu ein."""
        from zeiterfassung.pfade import backup_verzeichnis

        vorhandene = liste_sicherungen()
        self.tabelle.setRowCount(len(vorhandene))

        for zeile, pfad in enumerate(vorhandene):
            stat = pfad.stat()
            zeitpunkt = datetime.fromtimestamp(stat.st_mtime)

            eintrag = QTableWidgetItem(zeitpunkt.strftime("%d.%m.%Y um %H:%M:%S"))
            eintrag.setData(Qt.ItemDataRole.UserRole, str(pfad))
            self.tabelle.setItem(zeile, 0, eintrag)

            groesse = QTableWidgetItem(_groesse(stat.st_size))
            groesse.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tabelle.setItem(zeile, 1, groesse)

            self.tabelle.setItem(zeile, 2, QTableWidgetItem(pfad.name))

        if vorhandene:
            self.anzeige_ordner.setText(f"Ordner: {backup_verzeichnis()}")
            self.tabelle.selectRow(0)
        else:
            self.anzeige_ordner.setText(
                f"Noch keine Sicherung vorhanden. Ordner: {backup_verzeichnis()}"
            )

        self._aktualisiere_knoepfe()

    def _gewaehlte_sicherung(self) -> Path | None:
        zeile = self.tabelle.currentRow()
        if zeile < 0:
            return None
        eintrag = self.tabelle.item(zeile, 0)
        if eintrag is None:
            return None
        return Path(eintrag.data(Qt.ItemDataRole.UserRole))

    def _aktualisiere_knoepfe(self) -> None:
        self.knopf_einspielen.setEnabled(self._gewaehlte_sicherung() is not None)

    # -- Aktionen -------------------------------------------------------------

    def _sichere(self) -> None:
        try:
            ziel = sichere_mit_einstellungen(conn=self.kontext.conn)
        except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
            QMessageBox.warning(self, "Sicherung", f"Die Sicherung ist fehlgeschlagen:\n\n{fehler}")
            return

        self.aktualisieren()
        self.kontext.bus.status_meldung.emit(f"Sicherung angelegt: {ziel.name}", 6000)

    def _spiele_ein(self) -> None:
        sicherung = self._gewaehlte_sicherung()
        if sicherung is None:
            return

        antwort = QMessageBox.warning(
            self,
            "Sicherung einspielen",
            f"Der aktuelle Datenbestand wird durch die Sicherung vom "
            f"{datetime.fromtimestamp(sicherung.stat().st_mtime).strftime('%d.%m.%Y um %H:%M')} "
            "ersetzt.\n\n"
            "Der jetzige Stand wird vorher beiseitegelegt, damit sich das Einspielen "
            "rückgängig machen lässt.\n\nFortfahren?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        try:
            # Die Verbindung muss geschlossen sein, sonst überschreibt man ihr die
            # Datei unter den Füßen weg.
            self.kontext.schliessen()
            ergebnis = stelle_wieder_her_und_aktualisiere(sicherung)
        except Exception as fehler:  # noqa: BLE001
            QMessageBox.critical(self, "Sicherung einspielen", f"Fehlgeschlagen:\n\n{fehler}")
            return

        self._neu_gestartet = True
        QMessageBox.information(self, "Sicherung einspielen", self._meldung(ergebnis))

        # Wirklich neu starten und nicht nur beenden: Der Nutzer hat gerade seine
        # Daten zurückgeholt und soll nicht vor einem leeren Bildschirm sitzen.
        self._starte_neu()

    def _meldung(self, ergebnis) -> str:
        """Was nach dem Einspielen zu berichten ist.

        Stammte die Sicherung aus einer älteren Programmversion, wurden dabei
        Migrationen nachgeholt. Das gehört gesagt — es erklärt, warum der
        wiederhergestellte Stand anders aussieht als erwartet.
        """
        text = "Die Sicherung wurde eingespielt."
        if ergebnis.migriert:
            text += (
                f"\n\nSie stammt aus einer älteren Programmversion (Schema "
                f"{ergebnis.vorherige_version} statt {ergebnis.version}). Die "
                "ausstehenden Migrationen wurden nachgeholt."
            )
        if ergebnis.sicherung is not None:
            text += f"\n\nDer eingespielte Stand wurde vorher gesichert:\n{ergebnis.sicherung.name}"
        return text + "\n\nDie Anwendung startet jetzt neu."

    def _starte_neu(self) -> None:
        """Startet die eingerichtete Fassung neu und beendet diese hier.

        Läuft die Anwendung noch aus dem Quellordner, gibt es kein Kommando zum
        Starten — dann wird wenigstens gesagt, was zu tun ist.
        """
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.services import neustart

        fehler = neustart.starte_installierte()
        if fehler is not None:
            QMessageBox.information(
                self,
                "Sicherung einspielen",
                "Bitte die Anwendung jetzt von Hand neu starten.",
            )
        QApplication.instance().quit()

    def _oeffne_ordner(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from zeiterfassung.pfade import backup_verzeichnis, stelle_sicher

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(stelle_sicher(backup_verzeichnis()))))

    @property
    def neu_gestartet(self) -> bool:
        """Ob eine Sicherung eingespielt wurde und die Anwendung neu starten muss."""
        return self._neu_gestartet
