"""Reiter „Statistik": sechs Auswertungen über einen wählbaren Zeitraum.

Die Rechenarbeit steckt in ``domain/auswertung``, ``domain/soll`` und ``domain/urlaub``.
Diese Datei enthält deshalb kein SQL und keine eigene Rechnung — jede Zahl kommt aus
einer Domänenfunktion und wird hier nur beschriftet, angeordnet und eingefärbt.
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.db import (
    repo_abwesenheiten,
    repo_eintraege,
    repo_projekte,
    repo_urlaubskonto,
)
from zeiterfassung.domain.auswertung import (
    anteile,
    projekt_summen,
    tageswerte,
    wochenwerte,
    wochentag_verteilung,
    zahlenwerte,
)
from zeiterfassung.domain.soll import ueberstundenkonto_verlauf
from zeiterfassung.domain.urlaub import berechne_uebersicht
from zeiterfassung.domain.zeit import formatiere_dauer, formatiere_stunden_dezimal
from zeiterfassung.konstanten import APP_NAME, WOCHENTAGE_KURZ
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.lokalisierung import formatiere_datum
from zeiterfassung.ui.styling import FARBE_NEGATIV, farbe_fuer_saldo, formatiere_saldo
from zeiterfassung.ui.widgets.balken_diagramm import Balken, BalkenDiagramm
from zeiterfassung.ui.widgets.saeulen_diagramm import Saeule, SaeulenDiagramm

EIN_TAG = timedelta(days=1)

#: Die wählbaren Zeiträume in der Reihenfolge der Auswahl.
ZEITRAEUME = (
    "Diese Woche",
    "Dieser Monat",
    "Dieses Quartal",
    "Dieses Jahr",
    "Letzte 12 Monate",
)

#: So viele Wochen zeigt die Tabelle des Überstundenkontos höchstens.
WOCHEN_IM_KONTO = 12


# -- Reine Helfer, ohne Oberfläche ----------------------------------------------


def _monatsende(jahr: int, monat: int) -> date:
    """Der letzte Tag eines Monats."""
    return date(jahr, monat, calendar.monthrange(jahr, monat)[1])


def zeitraum_fuer(auswahl: str, heute: date) -> tuple[date, date]:
    """Rechnet die Auswahl der Kopfzeile in einen geschlossenen Zeitraum um."""
    if auswahl == "Diese Woche":
        montag = heute - timedelta(days=heute.weekday())
        return montag, montag + timedelta(days=6)
    if auswahl == "Dieser Monat":
        return heute.replace(day=1), _monatsende(heute.year, heute.month)
    if auswahl == "Dieses Quartal":
        erster_monat = 3 * ((heute.month - 1) // 3) + 1
        return date(heute.year, erster_monat, 1), _monatsende(heute.year, erster_monat + 2)
    if auswahl == "Dieses Jahr":
        return date(heute.year, 1, 1), date(heute.year, 12, 31)
    # „Letzte 12 Monate": heute vor einem Jahr bis heute einschließlich.
    return heute - timedelta(days=365), heute


def _urlaubs_stichtag(jahr: int, heute: date) -> date:
    """Der Tag, der „genommen" von „geplant" trennt.

    Für ein vergangenes Jahr gilt alles als genommen, für ein künftiges alles als
    geplant. Ohne diese Verschiebung würde „heute" jedes andere Jahr falsch darstellen.
    """
    if jahr < heute.year:
        return date(jahr, 12, 31)
    if jahr > heute.year:
        return date(jahr, 1, 1) - EIN_TAG
    return heute


def _komma(wert: float) -> str:
    """Formatiert eine Zahl mit deutschem Dezimalkomma, ohne Nullen anzuhängen."""
    return f"{wert:g}".replace(".", ",")


def _zelle(text: str, *, farbe: str | None = None, rechts: bool = False) -> QTableWidgetItem:
    """Ein Tabellenelement, wahlweise farbig und rechtsbündig."""
    element = QTableWidgetItem(str(text))
    if farbe is not None:
        element.setForeground(QColor(farbe))
    if rechts:
        element.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return element


def _saldo_zelle(minuten: int) -> QTableWidgetItem:
    """Ein Saldo, eingefärbt nach seinem Vorzeichen."""
    return _zelle(formatiere_saldo(minuten), farbe=farbe_fuer_saldo(minuten), rechts=True)


def _baue_tabelle(spalten: tuple[str, ...], *, dehnbar: int) -> QTableWidget:
    """Eine schreibgeschützte Tabelle; Spalte ``dehnbar`` nimmt den übrigen Platz."""
    tabelle = QTableWidget(0, len(spalten))
    tabelle.setHorizontalHeaderLabels(list(spalten))
    tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tabelle.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    tabelle.setAlternatingRowColors(True)
    tabelle.verticalHeader().setVisible(False)
    for spalte in range(len(spalten)):
        art = QHeaderView.ResizeMode
        tabelle.horizontalHeader().setSectionResizeMode(
            spalte, art.Stretch if spalte == dehnbar else art.ResizeToContents
        )
    return tabelle


def _fuelle(tabelle: QTableWidget, zeilen: Sequence[Sequence[QTableWidgetItem]]) -> None:
    """Schreibt die Zeilen in die Tabelle und macht sie so hoch wie ihr Inhalt."""
    tabelle.setRowCount(len(zeilen))
    for nummer, zeile in enumerate(zeilen):
        for spalte, element in enumerate(zeile):
            tabelle.setItem(nummer, spalte, element)
    tabelle.resizeRowsToContents()
    hoehe = tabelle.horizontalHeader().height() + 2 * tabelle.frameWidth() + 2
    hoehe += sum(tabelle.rowHeight(zeile) for zeile in range(tabelle.rowCount()))
    tabelle.setFixedHeight(max(60, hoehe))


class _Saeulen(SaeulenDiagramm):
    """Säulendiagramm für diese Ansicht.

    ``SaeulenDiagramm.minimumSizeHint`` ruft sich selbst auf; in einem Layout bricht
    der Aufbau dadurch mit einem ``RecursionError`` ab. Die Widgets sind hier nicht zu
    ändern, deshalb ersetzt diese Ansicht die Methode — mit derselben Breite, die die
    gemeinte Fassung liefert: je Säule die Mindestbreite, dazu die Ränder.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._anzahl = 0

    def minimumSizeHint(self) -> QSize:  # noqa: N802 — Qt-Vorgabe
        breite = max(240, self._anzahl * self.MINDESTBREITE + self.RAND_LINKS + self.RAND_RECHTS)
        return QSize(breite, 220)

    def setze_daten(self, saeulen: Sequence[Saeule], *, einheit: str = "h") -> None:
        self._anzahl = len(saeulen)
        super().setze_daten(saeulen, einheit=einheit)


class StatistikAnsicht(QWidget):
    """Sechs Auswertungen über einen Zeitraum samt Excel-Export."""

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._von, self._bis = zeitraum_fuer(ZEITRAEUME[0], date.today())
        #: Die Wochenzeilen des dritten Abschnitts — ihre Anzahl hängt vom Zeitraum ab.
        self._wochen_zeilen: list[QLabel] = []

        aeusseres = QVBoxLayout(self)
        aeusseres.setContentsMargins(0, 0, 0, 0)
        aeusseres.addLayout(self._baue_kopfzeile())

        inhalt = QWidget()
        layout = QVBoxLayout(inhalt)
        layout.setSpacing(16)
        for abschnitt in (
            self._abschnitt_kennzahlen(),
            self._abschnitt_projekte(),
            self._abschnitt_wochen(),
            self._abschnitt_ueberstunden(),
            self._abschnitt_urlaub(),
            self._abschnitt_wochentage(),
        ):
            layout.addWidget(abschnitt)
        layout.addStretch()

        blatt = QScrollArea()
        blatt.setWidgetResizable(True)
        blatt.setFrameShape(QScrollArea.Shape.NoFrame)
        blatt.setWidget(inhalt)
        aeusseres.addWidget(blatt)

        bus = kontext.bus
        bus.eintraege_geaendert.connect(self.aktualisieren)
        bus.abwesenheiten_geaendert.connect(self.aktualisieren)
        bus.einstellungen_geaendert.connect(self.aktualisieren)
        # Nach einem Austausch der Datenbank stimmt sonst nichts mehr, was hier steht.
        bus.daten_neu_geladen.connect(self.aktualisieren)
        self.aktualisieren()

    # -- Aufbau ---------------------------------------------------------------

    def _baue_kopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()
        self.auswahl_zeitraum = QComboBox()
        self.auswahl_zeitraum.addItems(ZEITRAEUME)
        self.auswahl_zeitraum.setAccessibleName("Zeitraum der Auswertung")
        self.auswahl_zeitraum.currentIndexChanged.connect(self._zeitraum_geaendert)

        self.anzeige_zeitraum = QLabel()
        self.anzeige_zeitraum.setEnabled(False)
        self.knopf_export = QPushButton("Excel-Export …")
        self.knopf_export.setToolTip("Den Zeitraum als Excel-Arbeitsmappe schreiben")
        self.knopf_export.clicked.connect(self._exportiere)

        zeile.addWidget(QLabel("Zeitraum:"))
        zeile.addWidget(self.auswahl_zeitraum)
        zeile.addSpacing(12)
        zeile.addWidget(self.anzeige_zeitraum)
        zeile.addStretch()
        zeile.addWidget(self.knopf_export)
        return zeile

    def _kachel(self, titel: str) -> tuple[QFrame, QLabel]:
        """Eine Kachel für eine Kennzahl; zurück kommt sie samt ihrem Wertfeld."""
        kachel = QFrame()
        kachel.setFrameShape(QFrame.Shape.StyledPanel)
        felder = QVBoxLayout(kachel)
        felder.setContentsMargins(12, 10, 12, 10)
        beschriftung = QLabel(titel)
        beschriftung.setEnabled(False)
        wert = QLabel("–")
        schrift = wert.font()
        schrift.setPointSize(schrift.pointSize() + 6)
        schrift.setBold(True)
        wert.setFont(schrift)
        felder.addWidget(beschriftung)
        felder.addWidget(wert)
        return kachel, wert

    def _abschnitt_kennzahlen(self) -> QGroupBox:
        gruppe = QGroupBox("Kennzahlen")
        zeile = QHBoxLayout(gruppe)
        self.kacheln: dict[str, QLabel] = {}
        for schluessel, titel in (
            ("summe", "Summe im Zeitraum"),
            ("durchschnitt", "Ø Arbeitstag"),
            ("laengster", "Längster Tag"),
            ("anzahl", "Anzahl Einträge"),
        ):
            kachel, wert = self._kachel(titel)
            zeile.addWidget(kachel, 1)
            self.kacheln[schluessel] = wert
        return gruppe

    def _abschnitt_projekte(self) -> QGroupBox:
        gruppe = QGroupBox("Stunden pro Projekt")
        layout = QVBoxLayout(gruppe)
        self.diagramm_projekte = BalkenDiagramm()
        self.tabelle_projekte = _baue_tabelle(("Projekt", "Stunden", "Anteil"), dehnbar=0)
        layout.addWidget(self.diagramm_projekte)
        layout.addWidget(self.tabelle_projekte)
        return gruppe

    def _abschnitt_wochen(self) -> QGroupBox:
        gruppe = QGroupBox("Ist und Soll pro Woche")
        layout = QVBoxLayout(gruppe)
        self.diagramm_wochen = _Saeulen()
        # Ein Jahr hat über fünfzig Wochen; das Diagramm darf breiter sein als das
        # Fenster, soll aber nur sich selbst rollen und nicht die ganze Seite.
        rolle = QScrollArea()
        rolle.setWidget(self.diagramm_wochen)
        rolle.setWidgetResizable(True)
        rolle.setFrameShape(QScrollArea.Shape.NoFrame)
        rolle.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rolle.setFixedHeight(250)
        self.wochen_zeilen = QVBoxLayout()
        self.wochen_zeilen.setSpacing(2)
        layout.addWidget(rolle)
        layout.addLayout(self.wochen_zeilen)
        return gruppe

    def _abschnitt_ueberstunden(self) -> QGroupBox:
        gruppe = QGroupBox("Überstundenkonto")
        layout = QVBoxLayout(gruppe)
        self.anzeige_konto = QLabel()
        self.anzeige_konto.setTextFormat(Qt.TextFormat.RichText)
        schrift = self.anzeige_konto.font()
        schrift.setPointSize(schrift.pointSize() + 2)
        schrift.setBold(True)
        self.anzeige_konto.setFont(schrift)
        self.hinweis_konto = QLabel()
        self.hinweis_konto.setEnabled(False)
        self.hinweis_konto.setWordWrap(True)
        self.tabelle_konto = _baue_tabelle(("Woche", "Ist", "Soll", "Saldo", "Konto"), dehnbar=4)
        layout.addWidget(self.anzeige_konto)
        layout.addWidget(self.hinweis_konto)
        layout.addWidget(self.tabelle_konto)
        return gruppe

    def _abschnitt_urlaub(self) -> QGroupBox:
        self.gruppe_urlaub = QGroupBox("Urlaubsübersicht")
        layout = QHBoxLayout(self.gruppe_urlaub)
        self.tabelle_urlaub = _baue_tabelle(("Position", "Tage"), dehnbar=0)

        rest_spalte = QVBoxLayout()
        rest_spalte.setAlignment(Qt.AlignmentFlag.AlignCenter)
        beschriftung = QLabel("Rest")
        beschriftung.setEnabled(False)
        beschriftung.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.urlaub_rest = QLabel("–")
        self.urlaub_rest.setAlignment(Qt.AlignmentFlag.AlignCenter)
        schrift = self.urlaub_rest.font()
        schrift.setPointSize(schrift.pointSize() + 14)
        schrift.setBold(True)
        self.urlaub_rest.setFont(schrift)
        self.urlaub_hinweis = QLabel("Tage")
        self.urlaub_hinweis.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.urlaub_hinweis.setEnabled(False)
        rest_spalte.addWidget(beschriftung)
        rest_spalte.addWidget(self.urlaub_rest)
        rest_spalte.addWidget(self.urlaub_hinweis)

        layout.addWidget(self.tabelle_urlaub, 3)
        layout.addLayout(rest_spalte, 2)
        return self.gruppe_urlaub

    def _abschnitt_wochentage(self) -> QGroupBox:
        gruppe = QGroupBox("Verteilung nach Wochentag")
        layout = QVBoxLayout(gruppe)
        self.diagramm_wochentage = _Saeulen()
        layout.addWidget(self.diagramm_wochentage)
        return gruppe

    # -- Öffentliche Schnittstelle --------------------------------------------

    def aktualisieren(self) -> None:
        """Rechnet alle sechs Abschnitte neu und schreibt sie in die Anzeige."""
        if self._von > self._bis:
            self._bis = self._von
        conn = self.kontext.conn
        arbeitszeit = self.kontext.arbeitszeit
        eintraege = repo_eintraege.fuer_zeitraum(conn, self._von, self._bis)
        abwesenheiten = repo_abwesenheiten.fuer_zeitraum(conn, self._von, self._bis)
        gemeinsam = {"feiertage": self.kontext.feiertage, "abwesenheiten": abwesenheiten}

        tage = tageswerte(eintraege, arbeitszeit, self._von, self._bis, **gemeinsam)
        wochen = wochenwerte(eintraege, arbeitszeit, self._von, self._bis, **gemeinsam)

        self.anzeige_zeitraum.setText(
            f"{formatiere_datum(self._von)} – {formatiere_datum(self._bis)}"
        )
        self._zeige_kennzahlen(eintraege, abwesenheiten)
        self._zeige_projekte(eintraege)
        self._zeige_wochen(wochen)
        self._zeige_ueberstunden(eintraege, abwesenheiten, tage, wochen)
        self._zeige_urlaub()
        self._zeige_wochentage(tage)

    def setze_zeitraum(self, von: date, bis: date) -> None:
        """Setzt den Zeitraum von außen — die Auswahl der Kopfzeile bleibt, wie sie ist."""
        self._von, self._bis = (bis, von) if von > bis else (von, bis)
        self.aktualisieren()

    # -- Die sechs Abschnitte -------------------------------------------------

    def _zeige_kennzahlen(self, eintraege, abwesenheiten) -> None:
        zahlen = zahlenwerte(
            eintraege,
            self.kontext.arbeitszeit,
            self._von,
            self._bis,
            feiertage=self.kontext.feiertage,
            abwesenheiten=abwesenheiten,
        )
        summe = sum(eintrag.dauer_min for eintrag in eintraege)
        self.kacheln["summe"].setText(f"{formatiere_dauer(summe)} h")
        self.kacheln["durchschnitt"].setText(f"{formatiere_dauer(zahlen.durchschnitt_pro_tag_min)} h")
        self.kacheln["laengster"].setText(f"{formatiere_dauer(zahlen.laengster_tag_min)} h")
        self.kacheln["anzahl"].setText(str(zahlen.anzahl_eintraege))

    def _zeige_projekte(self, eintraege) -> None:
        summen = projekt_summen(eintraege, repo_projekte.alle(self.kontext.conn))
        prozente = anteile(summen)
        self.diagramm_projekte.setze_daten(
            [
                Balken(
                    bezeichnung=summe.projekt.name,
                    wert=summe.stunden_dezimal,
                    farbe=summe.projekt.farbe,
                    zusatz=f"{prozent:.0f} %",
                )
                for summe, prozent in zip(summen, prozente)
            ]
        )
        _fuelle(
            self.tabelle_projekte,
            [
                (
                    _zelle(f"● {summe.projekt.name}", farbe=summe.projekt.farbe),
                    _zelle(f"{_komma(formatiere_stunden_dezimal(summe.minuten))} h", rechts=True),
                    _zelle(f"{prozent:.1f}".replace(".", ",") + " %", rechts=True),
                )
                for summe, prozent in zip(summen, prozente)
            ],
        )

    def _zeige_wochen(self, wochen) -> None:
        self.diagramm_wochen.setze_daten(
            [
                Saeule(bezeichnung=f"KW {woche.kw}", ist=woche.ist_min / 60, soll=woche.soll_min / 60)
                for woche in wochen
            ]
        )
        for alt in self._wochen_zeilen:
            alt.setParent(None)
            alt.deleteLater()
        self._wochen_zeilen.clear()
        for woche in wochen:
            zeile = QLabel(
                f"KW {woche.kw}   ·   Ist {formatiere_dauer(woche.ist_min)} h   ·   "
                f"Soll {formatiere_dauer(woche.soll_min)} h   ·   Saldo "
                f"<span style='color:{farbe_fuer_saldo(woche.saldo_min)}'>"
                f"{formatiere_saldo(woche.saldo_min)}</span>"
            )
            zeile.setTextFormat(Qt.TextFormat.RichText)
            self.wochen_zeilen.addWidget(zeile)
            self._wochen_zeilen.append(zeile)

    def _zeige_ueberstunden(self, eintraege, abwesenheiten, tage, wochen) -> None:
        arbeitszeit = self.kontext.arbeitszeit
        verlauf = ueberstundenkonto_verlauf(
            arbeitszeit,
            [(eintrag.datum, eintrag.dauer_min) for eintrag in eintraege],
            feiertage=self.kontext.feiertage,
            abwesenheiten=abwesenheiten,
            # Alle Tage des Zeitraums, damit Feier- und Urlaubstage keine Lücke lassen.
            tage=[wert.datum for wert in tage],
        )
        # Der Verlauf liefert Paare aus Datum und Kontostand — in dieser Reihenfolge.
        if verlauf:
            stand_am, stand = verlauf[-1]
        else:
            stand_am, stand = self._bis, arbeitszeit.ueberstunden_start_min
        self.anzeige_konto.setText(
            f"Stand am {formatiere_datum(stand_am)}: "
            f"<span style='color:{farbe_fuer_saldo(stand)}'>{formatiere_saldo(stand)}</span>"
        )
        self.hinweis_konto.setText(
            f"Beginnt bei {formatiere_saldo(arbeitszeit.ueberstunden_start_min)} (Überstunden "
            "zu Jahresbeginn) und rechnet die Entwicklung im Zeitraum hinzu."
        )
        konto_je_tag = dict(verlauf)
        _fuelle(
            self.tabelle_konto,
            [
                (
                    _zelle(f"KW {woche.kw}"),
                    _zelle(formatiere_dauer(woche.ist_min), rechts=True),
                    _zelle(formatiere_dauer(woche.soll_min), rechts=True),
                    _saldo_zelle(woche.saldo_min),
                    _saldo_zelle(konto_je_tag.get(woche.wochenende, stand)),
                )
                for woche in wochen[-WOCHEN_IM_KONTO:]
            ],
        )

    def _zeige_urlaub(self) -> None:
        jahr = self._bis.year
        uebersicht = berechne_uebersicht(
            repo_urlaubskonto.fuer_jahr(self.kontext.conn, jahr),
            repo_abwesenheiten.fuer_jahr(self.kontext.conn, jahr),
            stichtag=_urlaubs_stichtag(jahr, date.today()),
        )
        self.gruppe_urlaub.setTitle(f"Urlaubsübersicht {jahr}")
        _fuelle(
            self.tabelle_urlaub,
            [
                (_zelle(bezeichnung), _zelle(f"{_komma(tage)} Tage", rechts=True))
                for bezeichnung, tage in (
                    ("Anspruch", uebersicht.anspruch_tage),
                    ("Übertrag", uebersicht.uebertrag_tage),
                    ("Genommen", uebersicht.genommen_tage),
                    ("Geplant", uebersicht.geplant_tage),
                    ("Rest", uebersicht.rest_tage),
                )
            ],
        )
        self.urlaub_rest.setText(_komma(uebersicht.rest_tage))
        if uebersicht.ist_ueberzogen:
            self.urlaub_rest.setStyleSheet(f"color: {FARBE_NEGATIV};")
            self.urlaub_hinweis.setText("Tage — überzogen")
        else:
            self.urlaub_rest.setStyleSheet("")
            self.urlaub_hinweis.setText("Tage")

    def _zeige_wochentage(self, tage) -> None:
        self.diagramm_wochentage.setze_daten(
            [
                Saeule(bezeichnung=kuerzel, ist=minuten / 60)
                for kuerzel, minuten in zip(WOCHENTAGE_KURZ, wochentag_verteilung(tage))
            ]
        )

    # -- Aktionen -------------------------------------------------------------

    def _zeitraum_geaendert(self) -> None:
        self._von, self._bis = zeitraum_fuer(self.auswahl_zeitraum.currentText(), date.today())
        self.aktualisieren()

    def _exportiere(self) -> None:
        """Schreibt den Zeitraum als Excel-Datei — wenn der Export schon bereitsteht."""
        vorschlag = f"zeiterfassung_{self._von.isoformat()}_{self._bis.isoformat()}.xlsx"
        pfad, _ = QFileDialog.getSaveFileName(
            self, "Excel-Export", str(Path.home() / vorschlag), "Excel-Arbeitsmappe (*.xlsx)"
        )
        if not pfad:
            return
        try:
            # Innerhalb der Methode: Der Export entsteht womöglich gerade erst, und die
            # Ansicht soll auch ohne ihn vollständig starten.
            from zeiterfassung.services import excel_export

            exportiere = excel_export.exportiere_zeitraum
        except (ImportError, AttributeError):
            QMessageBox.information(
                self,
                APP_NAME,
                "Der Excel-Export steht noch nicht bereit. Sobald er vorhanden ist, "
                "schreibt diese Schaltfläche den Zeitraum als Arbeitsmappe.",
            )
            return
        try:
            ziel = exportiere(Path(pfad), self._von, self._bis, conn=self.kontext.conn)
        except Exception as fehler:  # noqa: BLE001 — jede Ursache gehört in die Meldung
            QMessageBox.warning(self, APP_NAME, f"Der Export ist fehlgeschlagen:\n\n{fehler}")
            return
        self.kontext.bus.status_meldung.emit(f"Excel-Export geschrieben: {ziel}", 6000)
