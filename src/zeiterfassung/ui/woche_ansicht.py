"""Reiter „Woche": alle sieben Tage einer Woche mit ihren Einträgen und Summen.

Die Woche läuft immer von Montag bis Sonntag. Jeder Tag bekommt einen eigenen
Block aus Kopfzeile, Tabelle und Tagesbilanz; darunter steht die Wochensumme. Die
Tagesblöcke sitzen in einem Rollbereich, damit die Ansicht auch in einem kleinen
Fenster vollständig bedienbar bleibt.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.db import repo_abwesenheiten, repo_eintraege, repo_projekte
from zeiterfassung.domain.auswertung import WochenWert, tageswerte
from zeiterfassung.domain.modelle import Abwesenheit, Projekt, Zeiteintrag
from zeiterfassung.domain.zeit import formatiere_dauer, formatiere_uhrzeit
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.dialog_eintrag import EintragDialog
from zeiterfassung.ui.lokalisierung import formatiere_datum
from zeiterfassung.ui.styling import (
    farbe_fuer_saldo,
    formatiere_saldo,
    gedaempfte_farbe_aktuell,
)

#: Die Spalten der Tagestabellen — dieselben wie in der Tagesansicht.
SPALTEN = ("Von", "Bis", "Dauer", "Projekt", "Notiz")

#: Eine Woche hat sieben Tage.
TAGE_PRO_WOCHE = 7

#: Ein Tag, um bequem über die Woche zu laufen.
EIN_TAG = timedelta(days=1)

#: Trennzeichen zwischen den Angaben einer Summenzeile.
TRENNER = " · "


def _montag_von(datum: date) -> date:
    """Der Montag der Woche, in der ``datum`` liegt."""
    return datum - timedelta(days=datum.weekday())


def _summen_html(ist_min: int, soll_min: int, saldo_min: int, *, stunden: bool) -> str:
    """Baut eine Summenzeile als Rich Text, den Saldo in seiner Farbe.

    ``stunden`` hängt bei Ist und Soll ein „h" an — in den Kopfzeilen der Woche,
    wo die Zahlen nicht direkt unter einer Spalte „Dauer" stehen.
    """
    einheit = " h" if stunden else ""
    return (
        f"Ist {formatiere_dauer(ist_min)}{einheit}{TRENNER}"
        f"Soll {formatiere_dauer(soll_min)}{einheit}{TRENNER}"
        f"Saldo <span style='color:{farbe_fuer_saldo(saldo_min)}'>"
        f"{formatiere_saldo(saldo_min)}</span>"
    )


def _gedaempft_html(text: str, gedaempft: bool) -> str:
    """Dämpft einen Text, ohne ihn unleserlich zu machen."""
    if not gedaempft:
        return text
    return f"<span style='color:{gedaempfte_farbe_aktuell()}'>{text}</span>"


@dataclass(frozen=True, slots=True)
class _Zeile:
    """Eine fertig aufbereitete Tabellenzeile eines Tages.

    Die Umwandlung aus :class:`Zeiteintrag` geschieht in der Wochenansicht; der
    Tagesblock kennt dadurch weder Datenbank noch Projektverzeichnis.
    """

    von: str
    bis: str
    dauer: str
    projekt: str
    farbe: str | None
    notiz: str
    eintrag_id: int | None = None


class _TagesBlock(QFrame):
    """Ein Tag der Woche: Kopfzeile, Hinweis und Tabelle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        #: Das Datum, das dieser Block gerade zeigt — der Doppelklick braucht es,
        #: um einen neuen Eintrag für genau diesen Tag anzulegen.
        self.datum: date | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        kopf = QHBoxLayout()
        self.beschriftung = QLabel()
        self.beschriftung.setTextFormat(Qt.TextFormat.RichText)
        self.summen = QLabel()
        self.summen.setTextFormat(Qt.TextFormat.RichText)
        kopf.addWidget(self.beschriftung)
        kopf.addStretch()
        kopf.addWidget(self.summen)
        layout.addLayout(kopf)

        #: Feiertags- und Abwesenheitshinweis — steht über der Tabelle, damit er
        #: erfasste Zeiten nicht verdeckt.
        self.hinweis = QLabel()
        self.hinweis.setWordWrap(True)
        layout.addWidget(self.hinweis)

        self.tabelle = self._baue_tabelle()
        layout.addWidget(self.tabelle)

    def _baue_tabelle(self) -> QTableWidget:
        tabelle = QTableWidget(0, len(SPALTEN))
        tabelle.setHorizontalHeaderLabels(SPALTEN)

        # Bedienung wie in der Tagesansicht: Auswählen ja, Bearbeiten nur im Dialog.
        tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        tabelle.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tabelle.setTabKeyNavigation(True)
        tabelle.setAlternatingRowColors(True)
        tabelle.verticalHeader().setVisible(False)

        kopf = tabelle.horizontalHeader()
        for spalte in range(len(SPALTEN) - 1):
            kopf.setSectionResizeMode(spalte, QHeaderView.ResizeMode.Interactive)
        kopf.setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)

        return tabelle

    def zeige(
        self,
        datum: date,
        *,
        ist_min: int,
        soll_min: int,
        zeilen: Sequence[_Zeile],
        hinweise: Sequence[str],
        heute: bool,
        gedaempft: bool,
    ) -> None:
        """Füllt den Block mit den Daten eines Tages."""
        self.datum = datum
        self._fuelle_tabelle(zeilen)

        self.beschriftung.setText(
            _gedaempft_html(formatiere_datum(datum, mit_wochentag=True), gedaempft)
        )
        self._setze_betonung(self.beschriftung, heute)
        self.summen.setText(
            _summen_html(ist_min, soll_min, ist_min - soll_min, stunden=False)
        )
        self._setze_betonung(self.summen, heute)

        self.hinweis.setText(TRENNER.join(hinweise))
        self.hinweis.setVisible(bool(hinweise))
        # Der Hinweis tritt nur an die Stelle der Tabelle, solange dort nichts
        # erfasst ist — ein Feiertag darf erfasste Zeiten nicht verstecken.
        self.tabelle.setVisible(bool(zeilen) or not hinweise)

    def _fuelle_tabelle(self, zeilen: Sequence[_Zeile]) -> None:
        self.tabelle.clearSpans()
        if not zeilen:
            self._zeige_keine_eintraege()
            return

        self.tabelle.setRowCount(len(zeilen))
        for position, zeile in enumerate(zeilen):
            von = QTableWidgetItem(zeile.von)
            von.setData(Qt.ItemDataRole.UserRole, zeile.eintrag_id)
            self.tabelle.setItem(position, 0, von)
            self.tabelle.setItem(position, 1, QTableWidgetItem(zeile.bis))

            dauer = QTableWidgetItem(zeile.dauer)
            dauer.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tabelle.setItem(position, 2, dauer)

            projekt = QTableWidgetItem(zeile.projekt)
            if zeile.farbe is not None:
                projekt.setForeground(QColor(zeile.farbe))
            self.tabelle.setItem(position, 3, projekt)

            self.tabelle.setItem(position, 4, QTableWidgetItem(zeile.notiz))

        self._passe_hoehe_an(len(zeilen))

    def _zeige_keine_eintraege(self) -> None:
        """Ein Tag ohne Einträge bekommt eine einzige gedämpfte Zeile."""
        leer = QTableWidgetItem("keine Einträge")
        leer.setForeground(QColor(gedaempfte_farbe_aktuell()))
        # Nicht auswählbar: Es gibt nichts zu bearbeiten — ein Doppelklick legt
        # einen neuen Eintrag an, und dafür muss keine Zeile markiert sein.
        leer.setFlags(Qt.ItemFlag.ItemIsEnabled)

        self.tabelle.setRowCount(1)
        self.tabelle.setItem(0, 0, leer)
        self.tabelle.setSpan(0, 0, 1, len(SPALTEN))
        self._passe_hoehe_an(1)

    def _passe_hoehe_an(self, zeilen: int) -> None:
        """Höhe so setzen, dass die Tabelle ohne eigene Bildlaufleiste auskommt.

        Ein Rollbalken **in** der Tabelle würde das Mausrad abfangen; dann ließe
        sich die Woche nur noch über die schmale Leiste am Rand durchrollen.
        """
        kopf = self.tabelle.horizontalHeader()
        kopfhoehe = kopf.height() or kopf.sizeHint().height()
        zeilenhoehe = self.tabelle.rowHeight(0) if zeilen else 0
        rahmen = 2 * self.tabelle.frameWidth() + 2
        self.tabelle.setFixedHeight(kopfhoehe + zeilen * zeilenhoehe + rahmen)

    @staticmethod
    def _setze_betonung(widget: QLabel, betont: bool) -> None:
        schrift = widget.font()
        schrift.setBold(betont)
        widget.setFont(schrift)

    def eintrag_id(self) -> int | None:
        """Die Kennung des Eintrags in der markierten Zeile, sonst ``None``.

        ``None`` bedeutet „hier ist nichts erfasst" — also auch für die Zeile
        „keine Einträge", die bewusst ohne Kennung bleibt.
        """
        zeile = self.tabelle.currentRow()
        if zeile < 0:
            return None
        element = self.tabelle.item(zeile, 0)
        return None if element is None else element.data(Qt.ItemDataRole.UserRole)


class WochenAnsicht(QWidget):
    """Zeigt die sieben Tage einer Woche mit Einträgen, Summen und Fußzeile."""

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._woche = _montag_von(date.today())

        layout = QVBoxLayout(self)
        layout.addLayout(self._baue_kopfzeile())
        layout.addWidget(self._baue_tagesliste(), 1)
        layout.addWidget(self._baue_fusszeile())

        bus = self.kontext.bus
        bus.eintraege_geaendert.connect(self.aktualisieren)
        bus.abwesenheiten_geaendert.connect(self.aktualisieren)
        bus.einstellungen_geaendert.connect(self.aktualisieren)
        bus.daten_neu_geladen.connect(self.aktualisieren)

        self.aktualisieren()

    # -- Aufbau ---------------------------------------------------------------

    def _baue_kopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()

        self.knopf_zurueck = QPushButton("◀")
        self.knopf_zurueck.setFixedWidth(40)
        self.knopf_zurueck.setToolTip("Vorwoche")
        self.knopf_zurueck.clicked.connect(lambda: self.verschiebe_woche(-1))

        self.knopf_heute = QPushButton("Heute")
        self.knopf_heute.setToolTip("Zur laufenden Woche")
        self.knopf_heute.clicked.connect(self.zeige_heute)

        self.knopf_vor = QPushButton("▶")
        self.knopf_vor.setFixedWidth(40)
        self.knopf_vor.setToolTip("Folgewoche")
        self.knopf_vor.clicked.connect(lambda: self.verschiebe_woche(1))

        self.anzeige_zeitraum = QLabel()
        schrift = self.anzeige_zeitraum.font()
        schrift.setPointSize(schrift.pointSize() + 3)
        schrift.setBold(True)
        self.anzeige_zeitraum.setFont(schrift)

        self.anzeige_kw = QLabel()
        kw_schrift = self.anzeige_kw.font()
        kw_schrift.setBold(True)
        self.anzeige_kw.setFont(kw_schrift)

        zeile.addWidget(self.knopf_zurueck)
        zeile.addWidget(self.knopf_heute)
        zeile.addWidget(self.knopf_vor)
        zeile.addSpacing(12)
        zeile.addWidget(self.anzeige_zeitraum)
        zeile.addSpacing(10)
        zeile.addWidget(self.anzeige_kw)
        zeile.addStretch()

        self.anzeige_summe = QLabel()
        self.anzeige_summe.setTextFormat(Qt.TextFormat.RichText)
        summen_schrift = self.anzeige_summe.font()
        summen_schrift.setBold(True)
        self.anzeige_summe.setFont(summen_schrift)
        zeile.addWidget(self.anzeige_summe)

        return zeile

    def _baue_tagesliste(self) -> QScrollArea:
        inhalt = QWidget()
        layout = QVBoxLayout(inhalt)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(8)

        self.bloecke: list[_TagesBlock] = []
        for _ in range(TAGE_PRO_WOCHE):
            block = _TagesBlock()
            # Doppelklick und Eingabetaste bewirken dasselbe wie in der Tagesansicht.
            block.tabelle.doubleClicked.connect(lambda *_, b=block: self._doppelklick(b))
            block.tabelle.itemActivated.connect(lambda *_, b=block: self._doppelklick(b))
            layout.addWidget(block)
            self.bloecke.append(block)
        layout.addStretch()

        bereich = QScrollArea()
        bereich.setWidgetResizable(True)
        bereich.setFrameShape(QFrame.Shape.NoFrame)
        bereich.setWidget(inhalt)
        return bereich

    def _baue_fusszeile(self) -> QFrame:
        rahmen = QFrame()
        rahmen.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QHBoxLayout(rahmen)
        layout.setContentsMargins(10, 8, 10, 8)

        self.fuss_beschriftung = QLabel("Woche gesamt")
        self.fuss_summen = QLabel()
        self.fuss_summen.setTextFormat(Qt.TextFormat.RichText)
        for beschriftung in (self.fuss_beschriftung, self.fuss_summen):
            schrift = beschriftung.font()
            schrift.setBold(True)
            schrift.setPointSize(schrift.pointSize() + 1)
            beschriftung.setFont(schrift)

        layout.addWidget(self.fuss_beschriftung)
        layout.addStretch()
        layout.addWidget(self.fuss_summen)
        return rahmen

    # -- Daten ----------------------------------------------------------------

    def _zeitraum_text(self) -> str:
        """Der Zeitraum der gezeigten Woche, z. B. ``07.09. – 13.09.2026``."""
        bis = self._woche + timedelta(days=TAGE_PRO_WOCHE - 1)
        return f"{self._woche.strftime('%d.%m.')} – {bis.strftime('%d.%m.%Y')}"

    def aktualisieren(self) -> None:
        """Baut alle sieben Tage und die Summen vollständig aus der Datenbank neu auf."""
        von = self._woche
        bis = von + timedelta(days=TAGE_PRO_WOCHE - 1)

        eintraege = repo_eintraege.fuer_zeitraum(self.kontext.conn, von, bis)
        abwesenheiten = repo_abwesenheiten.fuer_zeitraum(self.kontext.conn, von, bis)

        je_tag: dict[date, list[Zeiteintrag]] = {}
        for eintrag in eintraege:
            je_tag.setdefault(eintrag.datum, []).append(eintrag)
        abwesenheit_je_tag: dict[date, list[Abwesenheit]] = {}
        for abwesenheit in abwesenheiten:
            abwesenheit_je_tag.setdefault(abwesenheit.datum, []).append(abwesenheit)

        werte = tageswerte(
            eintraege,
            self.kontext.arbeitszeit,
            von,
            bis,
            feiertage=self.kontext.feiertage,
            abwesenheiten=abwesenheiten,
        )

        heute = date.today()
        projekte: dict[int, Projekt | None] = {}
        for block, wert in zip(self.bloecke, werte):
            tag = wert.datum
            feiertag = self.kontext.feiertage.name(tag)
            block.zeige(
                tag,
                ist_min=wert.ist_min,
                soll_min=wert.soll_min,
                zeilen=self._zeilen(je_tag.get(tag, ()), projekte),
                hinweise=self._hinweise(feiertag, abwesenheit_je_tag.get(tag, ())),
                heute=tag == heute,
                gedaempft=feiertag is not None or tag.weekday() >= 5,
            )

        self._gleiche_spaltenbreiten_an()
        self._aktualisiere_summen(werte, von, bis)

    def _zeilen(
        self, eintraege: Sequence[Zeiteintrag], projekte: dict[int, Projekt | None]
    ) -> list[_Zeile]:
        """Bereitet die Einträge eines Tages für die Tabelle auf."""
        zeilen: list[_Zeile] = []
        for eintrag in eintraege:
            bis = formatiere_uhrzeit(eintrag.ende_min)
            if eintrag.folgetag:
                bis += " (Folgetag)"

            if eintrag.projekt_id not in projekte:
                projekte[eintrag.projekt_id] = repo_projekte.nach_id(
                    self.kontext.conn, eintrag.projekt_id
                )
            projekt = projekte[eintrag.projekt_id]

            zeilen.append(
                _Zeile(
                    von=formatiere_uhrzeit(eintrag.start_min),
                    bis=bis,
                    dauer=formatiere_dauer(eintrag.dauer_min),
                    projekt=f"● {projekt.name}" if projekt else "— gelöscht —",
                    farbe=projekt.farbe if projekt else None,
                    notiz=eintrag.notiz,
                    eintrag_id=eintrag.id,
                )
            )
        return zeilen

    @staticmethod
    def _hinweise(feiertag: str | None, abwesenheiten: Sequence[Abwesenheit]) -> list[str]:
        """Feiertags- und Abwesenheitshinweise eines Tages."""
        hinweise = [f"Feiertag: {feiertag}"] if feiertag else []
        for abwesenheit in abwesenheiten:
            umfang = "ganzer Tag" if abwesenheit.ist_ganzer_tag else "halber Tag"
            hinweise.append(f"{abwesenheit.art.bezeichnung} ({umfang})")
        return hinweise

    def _gleiche_spaltenbreiten_an(self) -> None:
        """Gibt allen Tagen dieselben Spaltenbreiten.

        Jeder Tag hat seine eigene Tabelle; ohne diesen Schritt stünden die Zeiten
        der Tage untereinander versetzt, weil sich jede Tabelle an ihrem eigenen
        Inhalt ausrichtet.
        """
        breiten = [0] * (len(SPALTEN) - 1)
        for block in self.bloecke:
            block.tabelle.resizeColumnsToContents()
            for spalte in range(len(breiten)):
                breiten[spalte] = max(breiten[spalte], block.tabelle.columnWidth(spalte))

        if not any(breiten):
            return
        for block in self.bloecke:
            for spalte, breite in enumerate(breiten):
                block.tabelle.setColumnWidth(spalte, breite)

    def _aktualisiere_summen(self, werte, von: date, bis: date) -> None:
        woche = WochenWert(
            wochenstart=von,
            wochenende=bis,
            kw=von.isocalendar().week,
            jahr=von.isocalendar().year,
            ist_min=sum(wert.ist_min for wert in werte),
            soll_min=sum(wert.soll_min for wert in werte),
        )

        self.anzeige_zeitraum.setText(self._zeitraum_text())
        self.anzeige_kw.setText(f"KW {woche.kw}")
        summen = _summen_html(woche.ist_min, woche.soll_min, woche.saldo_min, stunden=True)
        self.anzeige_summe.setText(summen)
        self.fuss_summen.setText(summen)

    # -- Bedienung ------------------------------------------------------------

    def verschiebe_woche(self, wochen: int) -> None:
        """Springt um die angegebene Zahl von Wochen (negativ geht zurück)."""
        self._woche += timedelta(days=TAGE_PRO_WOCHE * wochen)
        self.kontext.bus.status_meldung.emit(
            f"Woche gewechselt: {self._zeitraum_text()}", 5000
        )
        self.aktualisieren()

    def zeige_heute(self) -> None:
        """Springt zur laufenden Woche."""
        self._woche = _montag_von(date.today())
        self.aktualisieren()

    def _doppelklick(self, block: _TagesBlock) -> None:
        """Öffnet den Eintrag der Zeile — oder einen neuen für diesen Tag."""
        if block.datum is None:
            return

        kennung = block.eintrag_id()
        eintrag = (
            repo_eintraege.nach_id(self.kontext.conn, kennung) if kennung is not None else None
        )

        if eintrag is None:
            dialog = EintragDialog(self.kontext, datum=block.datum, parent=self)
        else:
            dialog = EintragDialog(
                self.kontext, datum=eintrag.datum, eintrag=eintrag, parent=self
            )
        dialog.exec()
        self.kontext.bus.eintraege_geaendert.emit()
