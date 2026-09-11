"""Reiter „Woche": alle sieben Tage einer Woche mit ihren Einträgen und Summen.

Die Woche läuft von Montag bis Sonntag; jeder Tag bekommt einen Block aus
Kopfzeile, Tabelle und Tagesbilanz, darunter steht die Wochensumme.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from zeiterfassung.db import repo_abwesenheiten, repo_eintraege, repo_projekte
from zeiterfassung.domain.auswertung import WochenWert, tageswerte
from zeiterfassung.domain.modelle import Abwesenheit, Projekt, TagesWert, Zeiteintrag
from zeiterfassung.domain.zeit import formatiere_dauer, formatiere_uhrzeit
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.dialog_eintrag import FELD_JE_SPALTE, EintragDialog
from zeiterfassung.ui.lokalisierung import formatiere_datum
from zeiterfassung.ui.styling import farbe_fuer_saldo, formatiere_saldo, gedaempfte_farbe_aktuell
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar

#: Die Spalten der Tagestabellen — dieselben wie in der Tagesansicht.
SPALTEN = ("Von", "Bis", "Dauer", "Projekt", "Notiz")

#: Sieben Tage von Montag bis Sonntag; TRENNER steht zwischen den Summenangaben.
TAGE_PRO_WOCHE = 7
TRENNER = " · "


def _montag_von(datum: date) -> date:
    """Der Montag der Woche, in der ``datum`` liegt."""
    return datum - timedelta(days=datum.weekday())


def _summen_html(wert: TagesWert | WochenWert, *, stunden: bool) -> str:
    """Eine Summenzeile als Rich Text, den Saldo in seiner Farbe.

    ``stunden`` hängt bei Ist und Soll ein „h" an — in den Zeilen der Woche, wo die
    Zahlen nicht unter der Spalte „Dauer" stehen.
    """
    einheit = " h" if stunden else ""
    return (
        f"Ist {formatiere_dauer(wert.ist_min)}{einheit}{TRENNER}"
        f"Soll {formatiere_dauer(wert.soll_min)}{einheit}{TRENNER}"
        f"Saldo <span style='color:{farbe_fuer_saldo(wert.saldo_min)}'>"
        f"{formatiere_saldo(wert.saldo_min)}</span>"
    )


def _gedaempft_html(text: str, gedaempft: bool) -> str:
    """Dämpft einen Text, ohne ihn unleserlich zu machen."""
    if not gedaempft:
        return text
    return f"<span style='color:{gedaempfte_farbe_aktuell()}'>{text}</span>"


def _beschriftung(text: str = "", *, groesser: int = 0) -> QLabel:
    """Eine fette Beschriftung, auf Wunsch um ``groesser`` Punkte größer."""
    label = QLabel(text)
    schrift = label.font()
    schrift.setBold(True)
    if groesser:
        schrift.setPointSize(schrift.pointSize() + groesser)
    label.setFont(schrift)
    return label


def _setze_fett(widget: QLabel, fett: bool) -> None:
    schrift = widget.font()
    schrift.setBold(fett)
    widget.setFont(schrift)


class _TagesBlock(QFrame):
    """Ein Tag der Woche: Kopfzeile, Hinweis und Tabelle."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        #: Das Datum dieses Blocks — der Doppelklick legt dafür einen Eintrag an.
        self.datum: date | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        kopf = QHBoxLayout()
        self.beschriftung = QLabel()
        self.summen = QLabel()
        for label in (self.beschriftung, self.summen):
            label.setTextFormat(Qt.TextFormat.RichText)
        kopf.addWidget(self.beschriftung)
        kopf.addStretch()
        kopf.addWidget(self.summen)
        layout.addLayout(kopf)

        #: Der Hinweis steht über der Tabelle, damit er erfasste Zeiten nicht
        #: verdeckt; von Anfang an verborgen, sonst bläht die leere Zeile den Block auf.
        self.hinweis = QLabel()
        self.hinweis.setWordWrap(True)
        self.hinweis.setVisible(False)
        layout.addWidget(self.hinweis)

        self.tabelle = self._baue_tabelle()
        layout.addWidget(self.tabelle)

    def _baue_tabelle(self) -> QTableWidget:
        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)

        # Bedienung wie in der Tagesansicht: Auswählen ja, Bearbeiten nur im Dialog.
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setTabKeyNavigation(True)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.verticalHeader().setVisible(False)

        kopf = self.tabelle.horizontalHeader()
        for spalte in range(len(SPALTEN) - 1):
            kopf.setSectionResizeMode(spalte, QHeaderView.ResizeMode.Interactive)
        kopf.setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)
        return self.tabelle

    def zeige(
        self,
        wert: TagesWert,
        *,
        eintraege: Sequence[Zeiteintrag],
        projekte: dict[int, Projekt | None],
        abwesenheiten: Sequence[Abwesenheit],
        feiertag: str | None,
    ) -> None:
        """Füllt den Block mit den Daten eines Tages."""
        self.datum = wert.datum
        self._fuelle_tabelle(eintraege, projekte)

        gedaempft = feiertag is not None or wert.datum.weekday() >= 5
        self.beschriftung.setText(
            _gedaempft_html(formatiere_datum(wert.datum, mit_wochentag=True), gedaempft)
        )
        self.summen.setText(_summen_html(wert, stunden=False))
        for label in (self.beschriftung, self.summen):
            _setze_fett(label, wert.datum == date.today())

        hinweise = [f"Feiertag: {feiertag}"] if feiertag else []
        for abwesenheit in abwesenheiten:
            umfang = "ganzer Tag" if abwesenheit.ist_ganzer_tag else "halber Tag"
            hinweise.append(f"{abwesenheit.art.bezeichnung} ({umfang})")
        self.hinweis.setText(TRENNER.join(hinweise))
        self.hinweis.setVisible(bool(hinweise))
        # Der Hinweis tritt nur dann an die Stelle der Tabelle, wenn dort nichts
        # erfasst ist — ein Feiertag darf erfasste Zeiten nicht verstecken.
        self.tabelle.setVisible(bool(eintraege) or not hinweise)

    def _fuelle_tabelle(
        self, eintraege: Sequence[Zeiteintrag], projekte: dict[int, Projekt | None]
    ) -> None:
        self.tabelle.clearSpans()
        if not eintraege:
            self._zeige_keine_eintraege()
            return

        self.tabelle.setRowCount(len(eintraege))
        for position, eintrag in enumerate(eintraege):
            bis = formatiere_uhrzeit(eintrag.ende_min)
            if eintrag.folgetag:
                bis += " (Folgetag)"
            projekt = projekte.get(eintrag.projekt_id)
            werte = (
                formatiere_uhrzeit(eintrag.start_min),
                bis,
                formatiere_dauer(eintrag.dauer_min),
                f"● {projekt.name}" if projekt else "— gelöscht —",
                eintrag.notiz,
            )
            for spalte, wert in enumerate(werte):
                self.tabelle.setItem(position, spalte, QTableWidgetItem(wert))

            self.tabelle.item(position, 0).setData(Qt.ItemDataRole.UserRole, eintrag.id)
            self.tabelle.item(position, 2).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            if projekt is not None:
                self.tabelle.item(position, 3).setForeground(QColor(projekt.farbe))

        self._passe_hoehe_an(len(eintraege))

    def _zeige_keine_eintraege(self) -> None:
        """Ein Tag ohne Einträge bekommt eine einzige gedämpfte Zeile."""
        leer = QTableWidgetItem("keine Einträge")
        leer.setForeground(QColor(gedaempfte_farbe_aktuell()))
        # Nicht auswählbar — es gibt nichts zu bearbeiten; der Doppelklick legt
        # einen neuen Eintrag an und braucht dafür keine Markierung.
        leer.setFlags(Qt.ItemFlag.ItemIsEnabled)

        self.tabelle.setRowCount(1)
        self.tabelle.setItem(0, 0, leer)
        self.tabelle.setSpan(0, 0, 1, len(SPALTEN))
        self._passe_hoehe_an(1)

    def _passe_hoehe_an(self, zeilen: int) -> None:
        """Höhe so setzen, dass die Tabelle ohne eigene Bildlaufleiste auskommt."""
        kopf = self.tabelle.horizontalHeader()
        kopfhoehe = kopf.height() or kopf.sizeHint().height()
        zeilenhoehe = self.tabelle.rowHeight(0) if zeilen else 0
        rahmen = 2 * self.tabelle.frameWidth() + 2
        self.tabelle.setFixedHeight(kopfhoehe + zeilen * zeilenhoehe + rahmen)

    def eintrag_id(self) -> int | None:
        """Die Kennung des Eintrags in der markierten Zeile, sonst ``None``."""
        element = self.tabelle.item(self.tabelle.currentRow(), 0)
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
        mache_tab_erreichbar(self)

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

        self.anzeige_zeitraum = _beschriftung(groesser=3)
        self.anzeige_kw = _beschriftung()
        self.anzeige_summe = _beschriftung()
        self.anzeige_summe.setTextFormat(Qt.TextFormat.RichText)

        zeile.addWidget(self.knopf_zurueck)
        zeile.addWidget(self.knopf_heute)
        zeile.addWidget(self.knopf_vor)
        zeile.addSpacing(12)
        zeile.addWidget(self.anzeige_zeitraum)
        zeile.addSpacing(10)
        zeile.addWidget(self.anzeige_kw)
        zeile.addStretch()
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
            # Nur ``itemActivated``, wie in der Tagesansicht: Der Doppelklick meldet
            # auf macOS beide Signale nacheinander. Der erste Aufruf öffnet den
            # Dialog, der beim Speichern die Tabellen neu aufbaut — der zweite liefe
            # danach und öffnete einen zweiten Eintrag.
            block.tabelle.itemActivated.connect(
                lambda element, b=block: self._doppelklick(b, element)
            )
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
        self.fuss_beschriftung = _beschriftung("Woche gesamt", groesser=1)
        self.fuss_summen = _beschriftung(groesser=1)
        self.fuss_summen.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.fuss_beschriftung)
        layout.addStretch()
        layout.addWidget(self.fuss_summen)
        return rahmen

    # -- Daten ----------------------------------------------------------------

    def aktualisieren(self) -> None:
        """Baut alle sieben Tage und die Summen vollständig aus der Datenbank neu auf."""
        # Beim Beenden wird die Datenbank geschlossen; danach darf nichts mehr
        # nachgeladen werden.
        if not self.kontext.ist_offen:
            return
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
            eintraege, self.kontext.arbeitszeit, von, bis,
            feiertage=self.kontext.feiertage, abwesenheiten=abwesenheiten,
        )

        projekte = self._projekte(eintraege)
        for block, wert in zip(self.bloecke, werte):
            block.zeige(
                wert,
                eintraege=je_tag.get(wert.datum, ()),
                projekte=projekte,
                abwesenheiten=abwesenheit_je_tag.get(wert.datum, ()),
                feiertag=self.kontext.feiertage.name(wert.datum),
            )

        self._gleiche_spaltenbreiten_an()
        self._aktualisiere_summen(werte, von, bis)

    def _projekte(self, eintraege: Sequence[Zeiteintrag]) -> dict[int, Projekt | None]:
        """Schlägt die Projekte der Woche einmal nach, statt Zeile für Zeile."""
        projekte: dict[int, Projekt | None] = {}
        for eintrag in eintraege:
            if eintrag.projekt_id not in projekte:
                projekte[eintrag.projekt_id] = repo_projekte.nach_id(
                    self.kontext.conn, eintrag.projekt_id
                )
        return projekte

    def _gleiche_spaltenbreiten_an(self) -> None:
        """Gibt allen Tagen dieselben Spaltenbreiten — sonst stünden sie versetzt.

        ``resizeColumnsToContents`` setzt **jede** Spalte auf ihre Inhaltsbreite,
        auch die letzte — die soll aber den Rest der Breite einnehmen. Der
        Stretch-Modus zieht sie erst beim nächsten echten Größenwechsel des Kopfes
        wieder nach; bleibt der aus, weil die Tabelle ihre Größe behält, klaffte
        rechts eine Lücke. Deshalb wird er danach erneut gesetzt: Das zieht die
        Spalte sofort nach.
        """
        for block in self.bloecke:
            block.tabelle.resizeColumnsToContents()
        for spalte in range(len(SPALTEN) - 1):
            breite = max(block.tabelle.columnWidth(spalte) for block in self.bloecke)
            for block in self.bloecke:
                block.tabelle.setColumnWidth(spalte, breite)
        for block in self.bloecke:
            block.tabelle.horizontalHeader().setSectionResizeMode(
                len(SPALTEN) - 1, QHeaderView.ResizeMode.Stretch
            )

    def _aktualisiere_summen(
        self, werte: Sequence[TagesWert], von: date, bis: date
    ) -> None:
        woche = WochenWert(
            wochenstart=von, wochenende=bis,
            kw=von.isocalendar().week, jahr=von.isocalendar().year,
            ist_min=sum(wert.ist_min for wert in werte),
            soll_min=sum(wert.soll_min for wert in werte),
        )
        self.anzeige_zeitraum.setText(self._zeitraum_text())
        self.anzeige_kw.setText(f"KW {woche.kw}")
        self.anzeige_summe.setText(_summen_html(woche, stunden=True))
        self.fuss_summen.setText(_summen_html(woche, stunden=True))

    def _zeitraum_text(self) -> str:
        """Der Zeitraum der gezeigten Woche, z. B. ``07.09. – 13.09.2026``."""
        bis = self._woche + timedelta(days=TAGE_PRO_WOCHE - 1)
        return f"{self._woche.strftime('%d.%m.')} – {bis.strftime('%d.%m.%Y')}"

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

    def _doppelklick(self, block: _TagesBlock, element=None) -> None:
        """Öffnet den Eintrag der Zeile — oder einen neuen für diesen Tag.

        ``element`` kommt vom Signal ``itemActivated`` und trägt die Spalte, in
        der doppelgeklickt wurde — wie in der Tagesansicht landet der Fokus
        dadurch im passenden Feld.
        """
        if block.datum is None:
            return

        fokus = None
        if isinstance(element, QTableWidgetItem):
            fokus = FELD_JE_SPALTE.get(element.column())

        kennung = block.eintrag_id()
        eintrag = repo_eintraege.nach_id(self.kontext.conn, kennung) if kennung else None

        if eintrag is None:
            dialog = EintragDialog(
                self.kontext, datum=block.datum, fokus=fokus, parent=self
            )
        else:
            dialog = EintragDialog(
                self.kontext,
                datum=eintrag.datum,
                eintrag=eintrag,
                fokus=fokus,
                parent=self,
            )
        dialog.exec()
        self.kontext.bus.eintraege_geaendert.emit()
