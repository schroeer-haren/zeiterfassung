"""Übersicht der Tastenkürzel — zum Nachschlagen und Ändern.

Die Anzeige erfolgt in der Schreibweise des jeweiligen Systems: Unter macOS steht
dort ⌘, unter Windows und Linux Strg. Gespeichert wird dagegen immer ``Ctrl``,
damit dieselbe Einstellung auf jeder Plattform das Richtige bedeutet.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QKeySequenceEdit,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.services.kontext import Kontext
from zeiterfassung.services.tastenkuerzel import (
    STANDARD_KUERZEL,
    lade_kuerzel,
    pruefe_kuerzel,
    setze_zurueck,
    speichere_kuerzel,
)


def als_anzeigetext(sequenz: str) -> str:
    """Formatiert ein Kürzel so, wie es das System schreibt.

    Auf macOS wird aus ``Ctrl+N`` das vertraute ``⌘N``. Leere Kürzel werden als
    „nicht belegt" ausgewiesen, damit die Zeile nicht leer wirkt.
    """
    if not sequenz:
        return "nicht belegt"
    return QKeySequence(sequenz).toString(QKeySequence.SequenceFormat.NativeText)


class TastenkuerzelAnsicht(QWidget):
    """Tabelle aller Aktionen mit ihren Tastenkürzeln."""

    SPALTEN = ("Bereich", "Aktion", "Tastenkürzel")

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._felder: dict[str, QKeySequenceEdit] = {}

        layout = QVBoxLayout(self)

        ueberschrift = QLabel("Tastenkürzel")
        schrift = ueberschrift.font()
        schrift.setPointSize(schrift.pointSize() + 3)
        schrift.setBold(True)
        ueberschrift.setFont(schrift)
        layout.addWidget(ueberschrift)

        hinweis = QLabel(
            "Zum Ändern das Feld anklicken und die neue Tastenkombination drücken. "
            "Mit der Rücktaste lässt sich ein Kürzel entfernen — die Aktion bleibt "
            "dann über das Menü erreichbar."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        layout.addWidget(hinweis)

        self.tabelle = QTableWidget(0, len(self.SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(self.SPALTEN)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.verticalHeader().setVisible(False)

        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        kopf.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tabelle)

        knopfzeile = QHBoxLayout()
        self.knopf_zuruecksetzen = QPushButton("Alle auf Vorgabe zurücksetzen")
        self.knopf_zuruecksetzen.clicked.connect(self._setze_zurueck)

        self.knopf_speichern = QPushButton("Speichern")
        self.knopf_speichern.setDefault(True)
        self.knopf_speichern.clicked.connect(self.speichern)

        knopfzeile.addWidget(self.knopf_zuruecksetzen)
        knopfzeile.addStretch()
        knopfzeile.addWidget(self.knopf_speichern)
        layout.addLayout(knopfzeile)

        self.laden()

    # -- Aufbau ---------------------------------------------------------------

    def laden(self) -> None:
        """Baut die Tabelle aus den gespeicherten Kürzeln auf."""
        aktuell = lade_kuerzel(self.kontext.conn)

        self.tabelle.setRowCount(len(STANDARD_KUERZEL))
        self._felder.clear()

        for zeile, definition in enumerate(STANDARD_KUERZEL):
            bereich = QTableWidgetItem(definition.bereich)
            bereich.setForeground(self.palette().windowText())
            self.tabelle.setItem(zeile, 0, bereich)

            self.tabelle.setItem(zeile, 1, QTableWidgetItem(definition.beschreibung))

            feld = QKeySequenceEdit(QKeySequence(aktuell[definition.kennung]))
            # Standardkürzel als Hinweis, falls jemand zurücksetzen möchte.
            feld.setToolTip(f"Vorgabe: {als_anzeigetext(definition.standard)}")
            feld.setClearButtonEnabled(True)
            self._felder[definition.kennung] = feld
            self.tabelle.setCellWidget(zeile, 2, feld)

        self.tabelle.resizeRowsToContents()

    # -- Speichern ------------------------------------------------------------

    def _gesammelte_kuerzel(self) -> dict[str, str]:
        ergebnis: dict[str, str] = {}
        for kennung, feld in self._felder.items():
            text = feld.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
            ergebnis[kennung] = text
        return ergebnis

    def speichern(self) -> None:
        """Prüft alle Kürzel und schreibt sie weg."""
        gesammelt = self._gesammelte_kuerzel()

        # Erst alle prüfen, dann speichern: Eine halb übernommene Änderung wäre
        # verwirrend, wenn das dritte Kürzel abgelehnt wird.
        for kennung, sequenz in gesammelt.items():
            fehler = pruefe_kuerzel(kennung, sequenz, gesammelt)
            if fehler:
                QMessageBox.warning(self, "Tastenkürzel", fehler)
                return

        for kennung, sequenz in gesammelt.items():
            speichere_kuerzel(self.kontext.conn, kennung, sequenz)

        self.kontext.bus.tastenkuerzel_geaendert.emit()
        self.kontext.bus.status_meldung.emit("Tastenkürzel gespeichert", 4000)

    def _setze_zurueck(self) -> None:
        antwort = QMessageBox.question(
            self,
            "Tastenkürzel",
            "Alle Tastenkürzel auf die Vorgabe zurücksetzen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        setze_zurueck(self.kontext.conn)
        self.laden()
        self.kontext.bus.tastenkuerzel_geaendert.emit()
        self.kontext.bus.status_meldung.emit("Tastenkürzel zurückgesetzt", 4000)
