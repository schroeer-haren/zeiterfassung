"""Reiter „Urlaub": das Urlaubsjahr auf einen Blick — und zum Eintragen.

Zwei Dinge an einer Stelle, die zusammengehören: der **Stand** des Jahres
(Anspruch, Übertrag, genommen, geplant, Rest) und die **Tage**, aus denen er
sich errechnet. Wer sieht, dass der Rest nicht stimmt, will meistens einen Tag
ergänzen oder berichtigen — und soll das hier tun können, ohne den Reiter zu
wechseln.

Gerechnet wird in ``domain/urlaub``. Diese Ansicht zeigt nur an und reicht
weiter; sie enthält keine eigene Rechenlogik.
"""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGroupBox,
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

from zeiterfassung.db import repo_abwesenheiten, repo_urlaubskonto
from zeiterfassung.domain.modelle import Abwesenheit, Urlaubskonto
from zeiterfassung.domain.urlaub import berechne_uebersicht
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar

#: Die Spalten der Tabelle. „Umfang" steht neben dem Datum, weil es die Angabe
#: ist, die man beim Überfliegen sucht — halber oder ganzer Tag.
SPALTEN = ("Datum", "Umfang", "Grund", "Notiz")

#: Die Positionen der Übersicht, in der Reihenfolge, in der man sie liest:
#: erst woher der Anspruch kommt, dann was davon weg ist, zuletzt der Rest.
UEBERSICHT = (
    ("anspruch", "Anspruch"),
    ("uebertrag", "Übertrag aus dem Vorjahr"),
    ("genommen", "Davon genommen"),
    ("geplant", "Davon geplant"),
    ("rest", "Rest"),
)


def _zahl(tage: float) -> str:
    """Formatiert eine Tagesanzahl mit einer Nachkommastelle."""
    return f"{tage:.1f}".replace(".", ",")


class UrlaubAnsicht(QWidget):
    """Der Stand des Urlaubsjahres samt seinen Tagen."""

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._jahr = date.today().year

        layout = QVBoxLayout(self)
        layout.addLayout(self._baue_kopfzeile())
        layout.addWidget(self._gruppe_stand())
        layout.addWidget(self._gruppe_tage(), stretch=1)

        self.kontext.bus.abwesenheiten_geaendert.connect(self.aktualisieren)
        self.kontext.bus.einstellungen_geaendert.connect(self.aktualisieren)
        self.kontext.bus.daten_neu_geladen.connect(self.aktualisieren)

        self._ordne_tabulatorreihenfolge()
        self.aktualisieren()
        mache_tab_erreichbar(self)

    # -- Aufbau ---------------------------------------------------------------

    def _baue_kopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()

        self.knopf_zurueck = QPushButton("◀")
        self.knopf_zurueck.setToolTip("Vorheriges Jahr")
        self.knopf_zurueck.clicked.connect(lambda: self.verschiebe_jahr(-1))

        self.anzeige_jahr = QLabel()
        schrift = self.anzeige_jahr.font()
        schrift.setBold(True)
        schrift.setPointSize(schrift.pointSize() + 2)
        self.anzeige_jahr.setFont(schrift)

        self.knopf_vor = QPushButton("▶")
        self.knopf_vor.setToolTip("Nächstes Jahr")
        self.knopf_vor.clicked.connect(lambda: self.verschiebe_jahr(1))

        zeile.addWidget(self.knopf_zurueck)
        zeile.addWidget(self.anzeige_jahr)
        zeile.addWidget(self.knopf_vor)
        zeile.addStretch()

        self.knopf_anspruch = QPushButton("Anspruch ändern …")
        self.knopf_anspruch.setToolTip(
            "Urlaubsanspruch und Übertrag für dieses Jahr eintragen."
        )
        self.knopf_anspruch.clicked.connect(self.aendere_anspruch)
        zeile.addWidget(self.knopf_anspruch)

        return zeile

    def _gruppe_stand(self) -> QGroupBox:
        """Die Zahlen des Jahres — als Kacheln statt als Fließtext.

        Die Zahlen werden groß gesetzt: Sie sind das, wofür man diesen Reiter
        öffnet. Ein Fließtext („Rest 12,5 von 30 Tagen") müsste gelesen werden.
        """
        gruppe = QGroupBox("Stand")
        layout = QHBoxLayout(gruppe)

        self._kacheln: dict[str, QLabel] = {}
        for schluessel, beschriftung in UEBERSICHT:
            spalte = QVBoxLayout()
            spalte.setSpacing(2)

            wert = QLabel("–")
            schrift = wert.font()
            schrift.setBold(True)
            schrift.setPointSize(schrift.pointSize() + 8)
            wert.setFont(schrift)
            spalte.addWidget(wert)

            name = QLabel(beschriftung)
            name.setEnabled(False)
            spalte.addWidget(name)

            self._kacheln[schluessel] = wert
            layout.addLayout(spalte)
            layout.addSpacing(24)

        layout.addStretch()
        return gruppe

    def _gruppe_tage(self) -> QGroupBox:
        gruppe = QGroupBox("Tage in diesem Jahr")
        layout = QVBoxLayout(gruppe)

        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.itemSelectionChanged.connect(self._aktualisiere_knoepfe)
        self.tabelle.doubleClicked.connect(self.bearbeite_tag)

        kopf = self.tabelle.horizontalHeader()
        for spalte in range(len(SPALTEN) - 1):
            kopf.setSectionResizeMode(spalte, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.tabelle)

        zeile = QHBoxLayout()
        self.knopf_eintragen = QPushButton("Tag eintragen …")
        self.knopf_eintragen.setDefault(True)
        self.knopf_eintragen.clicked.connect(self.trage_tag_ein)

        self.knopf_zeitraum = QPushButton("Zeitraum eintragen …")
        self.knopf_zeitraum.setToolTip(
            "Für mehrere Tage auf einmal, etwa den Sommerurlaub. Eingetragen "
            "werden nur Arbeitstage — Wochenenden und Feiertage nicht."
        )
        self.knopf_zeitraum.clicked.connect(self.trage_zeitraum_ein)

        self.knopf_bearbeiten = QPushButton("Bearbeiten …")
        self.knopf_bearbeiten.clicked.connect(self.bearbeite_tag)

        self.knopf_loeschen = QPushButton("Löschen")
        self.knopf_loeschen.clicked.connect(self.loesche_tag)

        zeile.addWidget(self.knopf_eintragen)
        zeile.addWidget(self.knopf_zeitraum)
        zeile.addWidget(self.knopf_bearbeiten)
        zeile.addWidget(self.knopf_loeschen)
        zeile.addStretch()
        layout.addLayout(zeile)

        return gruppe

    def _ordne_tabulatorreihenfolge(self) -> None:
        """Die Reihenfolge für die Tabulatortaste.

        Muss **nach** dem Aufbau des Layouts geschehen: Vorher gehören die
        Bedienelemente noch zu keinem Fenster, und Qt lehnt die Anordnung ab.
        """
        QWidget.setTabOrder(self.knopf_zurueck, self.knopf_vor)
        QWidget.setTabOrder(self.knopf_vor, self.knopf_anspruch)
        QWidget.setTabOrder(self.knopf_anspruch, self.tabelle)
        QWidget.setTabOrder(self.tabelle, self.knopf_eintragen)
        QWidget.setTabOrder(self.knopf_eintragen, self.knopf_zeitraum)
        QWidget.setTabOrder(self.knopf_zeitraum, self.knopf_bearbeiten)
        QWidget.setTabOrder(self.knopf_bearbeiten, self.knopf_loeschen)

    # -- Anzeige --------------------------------------------------------------

    def verschiebe_jahr(self, schritte: int) -> None:
        self._jahr += schritte
        self.aktualisieren()

    def aktualisieren(self) -> None:
        """Liest Stand und Tage neu ein."""
        if not self.kontext.ist_offen:
            return

        self.anzeige_jahr.setText(str(self._jahr))

        konto = repo_urlaubskonto.fuer_jahr(self.kontext.conn, self._jahr)
        abwesenheiten = [
            eintrag
            for eintrag in repo_abwesenheiten.fuer_jahr(self.kontext.conn, self._jahr)
            if eintrag.datum.year == self._jahr
        ]

        uebersicht = berechne_uebersicht(
            konto, abwesenheiten, stichtag=date.today()
        )

        self._kacheln["anspruch"].setText(_zahl(uebersicht.anspruch_tage))
        self._kacheln["uebertrag"].setText(_zahl(uebersicht.uebertrag_tage))
        self._kacheln["genommen"].setText(_zahl(uebersicht.genommen_tage))
        self._kacheln["geplant"].setText(_zahl(uebersicht.geplant_tage))
        self._kacheln["rest"].setText(_zahl(uebersicht.rest_tage))

        # Ein überzogenes Konto ist keine Nebensache — es gehört hervorgehoben.
        self._kacheln["rest"].setStyleSheet(
            "color: #EF4444;" if uebersicht.ist_ueberzogen else ""
        )

        self._fuelle_tabelle(abwesenheiten)
        self._aktualisiere_knoepfe()

    def _fuelle_tabelle(self, abwesenheiten: list[Abwesenheit]) -> None:
        sortiert = sorted(abwesenheiten, key=lambda eintrag: eintrag.datum)
        self.tabelle.setRowCount(len(sortiert))

        for zeile, eintrag in enumerate(sortiert):
            datum = QTableWidgetItem(eintrag.datum.strftime("%d.%m.%Y"))
            datum.setData(Qt.ItemDataRole.UserRole, eintrag.datum.isoformat())
            self.tabelle.setItem(zeile, 0, datum)

            umfang = "Ganzer Tag" if eintrag.ist_ganzer_tag else "Halber Tag"
            self.tabelle.setItem(zeile, 1, QTableWidgetItem(umfang))
            self.tabelle.setItem(zeile, 2, QTableWidgetItem(eintrag.art.bezeichnung))
            self.tabelle.setItem(zeile, 3, QTableWidgetItem(eintrag.notiz))

    def _gewaehltes_datum(self) -> date | None:
        zeile = self.tabelle.currentRow()
        if zeile < 0:
            return None
        eintrag = self.tabelle.item(zeile, 0)
        if eintrag is None:
            return None
        return date.fromisoformat(eintrag.data(Qt.ItemDataRole.UserRole))

    def _aktualisiere_knoepfe(self) -> None:
        hat_auswahl = self._gewaehltes_datum() is not None
        self.knopf_bearbeiten.setEnabled(hat_auswahl)
        self.knopf_loeschen.setEnabled(hat_auswahl)

    # -- Aktionen -------------------------------------------------------------

    def trage_tag_ein(self) -> None:
        """Öffnet den Abwesenheitsdialog für einen Tag in diesem Jahr.

        Vorgeschlagen wird der Jahresanfang, wenn das Jahr nicht das laufende ist
        — sonst heute. Wer im Reiter 2027 steht, will keinen Tag in 2026
        eintragen.
        """
        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        heute = date.today()
        vorgabe = heute if heute.year == self._jahr else date(self._jahr, 1, 1)

        dialog = AbwesenheitDialog(self.kontext, datum=vorgabe, parent=self)
        dialog.exec()
        self.aktualisieren()

    def trage_zeitraum_ein(self) -> None:
        """Trägt einen ganzen Zeitraum ein — nur an Arbeitstagen."""
        from zeiterfassung.ui.dialog_urlaubszeitraum import UrlaubszeitraumDialog

        heute = date.today()
        start = heute if heute.year == self._jahr else date(self._jahr, 1, 1)

        dialog = UrlaubszeitraumDialog(self.kontext, von=start, parent=self)
        dialog.exec()
        self.aktualisieren()

    def bearbeite_tag(self) -> None:
        datum = self._gewaehltes_datum()
        if datum is None:
            return

        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        dialog = AbwesenheitDialog(self.kontext, datum=datum, parent=self)
        dialog.exec()
        self.aktualisieren()

    def loesche_tag(self) -> None:
        """Entfernt die Abwesenheit des gewählten Tages."""
        datum = self._gewaehltes_datum()
        if datum is None:
            return

        antwort = QMessageBox.question(
            self,
            "Abwesenheit löschen",
            f"Die Abwesenheit am {datum.strftime('%d.%m.%Y')} wirklich entfernen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if antwort != QMessageBox.StandardButton.Yes:
            return

        for eintrag in repo_abwesenheiten.fuer_tag(self.kontext.conn, datum):
            if eintrag.id is not None:
                repo_abwesenheiten.loeschen(self.kontext.conn, eintrag.id)

        self.kontext.bus.abwesenheiten_geaendert.emit()
        self.kontext.bus.daten_neu_geladen.emit()
        self.aktualisieren()

    def aendere_anspruch(self) -> None:
        """Trägt Anspruch und Übertrag für das angezeigte Jahr ein."""
        from zeiterfassung.ui.dialog_urlaubsanspruch import UrlaubsanspruchDialog

        konto = repo_urlaubskonto.fuer_jahr(self.kontext.conn, self._jahr)
        dialog = UrlaubsanspruchDialog(self.kontext, konto=konto, parent=self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return

        repo_urlaubskonto.setzen(
            self.kontext.conn,
            Urlaubskonto(
                jahr=self._jahr,
                anspruch_halbtage=dialog.anspruch_halbtage(),
                uebertrag_halbtage=dialog.uebertrag_halbtage(),
                notiz=konto.notiz,
            ),
        )
        self.kontext.bus.einstellungen_geaendert.emit()
        self.aktualisieren()
