"""Reiter „Heute": die Zeiteinträge eines Tages."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.db import repo_abwesenheiten, repo_eintraege, repo_projekte
from zeiterfassung.domain.modelle import Abwesenheit, Zeiteintrag
from zeiterfassung.domain.zeit import formatiere_dauer, formatiere_uhrzeit
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.dialog_eintrag import FELD_JE_SPALTE, EintragDialog
from zeiterfassung.ui.lokalisierung import formatiere_datum
from zeiterfassung.ui.styling import (
    FARBE_FEIERTAG,
    als_rgba,
    farbe_fuer_abwesenheit,
    farbe_fuer_saldo,
    formatiere_saldo,
)

EIN_TAG = timedelta(days=1)

#: Wie stark der Grund des Streifens durchscheint (0–255).
#: Kräftig genug, um aufzufallen, schwach genug, dass die Schriftfarbe der
#: Palette darauf in beiden Erscheinungsbildern lesbar bleibt.
STAERKE_GRUND = 46


def beschreibe_tag(
    abwesenheiten: list[Abwesenheit], feiertag: str, soll_min: int
) -> tuple[str, str, str] | None:
    """Titel, Erklärung und Farbe für den Streifen — oder ``None``.

    Ein **Feiertag** steht hier genauso wie eine Abwesenheit. Er setzt das
    Tagessoll ebenso auf null, und wer nur die leere Tabelle sieht, sucht den
    Fehler bei der Sollarbeitszeit. Vorher stand er als kleiner Zusatz am Ende
    der Summenzeile — an einer Stelle, an der man ihn übersieht.

    Die Erklärung nennt die **Sollarbeitszeit des Tages**, nicht die Regel dahinter:
    An einem Urlaubstag ist sie null, an einem halben Urlaubstag halbiert — und an
    einem Samstag war sie schon vorher null. „Das Soll sinkt" wäre dort schlicht
    falsch.

    Die Rechnung ist rein: kein Qt, kein Dialog. Deshalb lässt sie sich ohne
    Fenster prüfen.
    """
    if not abwesenheiten and not feiertag:
        return None

    teile = []
    if feiertag:
        teile.append(f"Feiertag — {feiertag}")
    for eintrag in abwesenheiten:
        umfang = "ganzer Tag" if eintrag.ist_ganzer_tag else "halber Tag"
        teile.append(f"{eintrag.art.bezeichnung} — {umfang}")
    titel = "   ·   ".join(teile)

    if soll_min <= 0:
        erklaerung = (
            "An diesem Tag fällt keine Sollarbeitszeit an — er zählt nicht als "
            "Arbeitstag."
        )
    else:
        erklaerung = (
            f"Die Sollarbeitszeit beträgt an diesem Tag "
            f"{formatiere_dauer(soll_min)} h."
        )

    notizen = [eintrag.notiz.strip() for eintrag in abwesenheiten if eintrag.notiz.strip()]
    if notizen:
        erklaerung += f"   Notiz: {' · '.join(notizen)}"

    # Der Feiertag wiegt schwerer: Er gilt für alle, unabhängig davon, wer sich
    # welchen Tag freigenommen hat.
    farbe = (
        FARBE_FEIERTAG
        if feiertag
        else farbe_fuer_abwesenheit(abwesenheiten[0].art)
    )
    return (titel, erklaerung, farbe)


class TagAnsicht(QWidget):
    """Zeigt und bearbeitet die Einträge eines einzelnen Tages."""

    SPALTEN = ("Von", "Bis", "Dauer", "Projekt", "Notiz")

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._datum = date.today()
        #: Der markierte Eintrag, gemerkt über seinen Schlüssel statt über seine
        #: Zeilennummer. Die Tabelle ist nach Startzeit sortiert; wer beim
        #: Bearbeiten die Startzeit ändert, steht danach in einer anderen Zeile.
        #: Die Zeilennummer zeigte dann auf einen fremden Eintrag.
        self._gewaehlt_id: int | None = None
        #: Wohin die Auswahl fällt, wenn es den gemerkten Eintrag nicht mehr gibt
        #: — gelöscht oder auf einen anderen Tag verschoben. Ohne diesen Ersatz
        #: spränge die Auswahl beim Löschen mehrerer Einträge jedes Mal nach oben.
        self._gewaehlt_zeile = 0
        #: Beim Neuaufbau meldet Qt Auswahländerungen, die niemand ausgelöst hat.
        #: Sie dürfen nicht als Nutzerauswahl missverstanden werden.
        self._im_aufbau = False

        layout = QVBoxLayout(self)
        layout.addLayout(self._baue_kopfzeile())
        # Zwischen Datumskopf und Tabelle: Ein Urlaubstag sieht in der Tabelle aus
        # wie ein Tag, an dem nur noch nichts eingetragen wurde. Der Streifen steht
        # dort, wo man beim Lesen des Tages ohnehin vorbeikommt.
        layout.addWidget(self._baue_abwesenheitsstreifen())
        layout.addWidget(self._baue_tabelle())
        layout.addLayout(self._baue_knopfzeile())

        self.kontext.bus.eintraege_geaendert.connect(self.aktualisieren)
        self.kontext.bus.abwesenheiten_geaendert.connect(self.aktualisieren)
        self.kontext.bus.einstellungen_geaendert.connect(self.aktualisieren)
        self.kontext.bus.daten_neu_geladen.connect(self.aktualisieren)

        self._ordne_tabulatorreihenfolge()
        self.aktualisieren()

    # -- Aufbau ---------------------------------------------------------------

    def _baue_kopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()

        self.knopf_zurueck = QPushButton("◀")
        self.knopf_zurueck.setFixedWidth(40)
        self.knopf_zurueck.setToolTip("Vorheriger Tag")
        self.knopf_zurueck.clicked.connect(lambda: self.verschiebe_tag(-1))

        self.knopf_heute = QPushButton("Heute")
        self.knopf_heute.clicked.connect(self.zeige_heute)

        self.knopf_vor = QPushButton("▶")
        self.knopf_vor.setFixedWidth(40)
        self.knopf_vor.setToolTip("Nächster Tag")
        self.knopf_vor.clicked.connect(lambda: self.verschiebe_tag(1))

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

    def _baue_abwesenheitsstreifen(self) -> QFrame:
        """Der Streifen, der einen Urlaubs- oder Krankheitstag ankündigt.

        Er wird einmal gebaut und dann nur noch gefüllt und ein- oder
        ausgeblendet. Ein Neuaufbau bei jeder Änderung wäre nicht falsch, aber
        die Tabelle daneben macht es vor: Widgets bleiben stehen, Inhalte wechseln.
        """
        self.streifen_abwesenheit = QFrame()
        self.streifen_abwesenheit.setObjectName("abwesenheitsstreifen")
        self.streifen_abwesenheit.setFrameShape(QFrame.Shape.NoFrame)
        self.streifen_abwesenheit.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum
        )
        self.streifen_abwesenheit.setVisible(False)

        inhalt = QVBoxLayout(self.streifen_abwesenheit)
        inhalt.setContentsMargins(12, 8, 12, 8)
        inhalt.setSpacing(2)

        self.streifen_titel = QLabel()
        schrift = self.streifen_titel.font()
        schrift.setBold(True)
        schrift.setPointSize(schrift.pointSize() + 2)
        self.streifen_titel.setFont(schrift)
        self.streifen_titel.setWordWrap(True)
        inhalt.addWidget(self.streifen_titel)

        self.streifen_erklaerung = QLabel()
        self.streifen_erklaerung.setWordWrap(True)
        inhalt.addWidget(self.streifen_erklaerung)

        return self.streifen_abwesenheit

    def _baue_tabelle(self) -> QTableWidget:
        self.tabelle = QTableWidget(0, len(self.SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(self.SPALTEN)

        # Bedienung wie in einer Tabellenkalkulation: Pfeiltasten wandern von Zelle
        # zu Zelle, die Tabulatortaste springt weiter und am Ende der Tabelle zum
        # nächsten Bedienelement, mit Umschalt+Pfeil lässt sich ein Bereich
        # markieren. Bearbeitet wird trotzdem im Dialog — die Tabelle selbst bleibt
        # schreibgeschützt, damit eine halb getippte Zeile die Daten nicht verändert.
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tabelle.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabelle.setTabKeyNavigation(True)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.verticalHeader().setVisible(False)

        # Doppelklick und — unter Windows und Linux — die Eingabetaste melden
        # beide ``activated``: Dort fasst Qt Maus- und Tastaturaktivierung in
        # diesem einen Signal zusammen. Daneben noch ``doubleClicked``
        # einzuhängen wäre ein Fehler, kein Zugewinn: macOS meldet für denselben
        # Doppelklick **beide** Signale nacheinander. Der erste Aufruf öffnet den
        # Dialog, der beim Speichern die Tabelle neu aufbaut — der zweite liefe
        # danach auf der neuen Auswahl und öffnete einen zweiten Eintrag.
        self.tabelle.itemActivated.connect(self.bearbeite_eintrag)
        self.tabelle.itemSelectionChanged.connect(self._merke_auswahl)
        self.tabelle.itemSelectionChanged.connect(self._aktualisiere_knoepfe)
        self.tabelle.setAccessibleName("Zeiteinträge des Tages")

        kopf = self.tabelle.horizontalHeader()
        for spalte in range(len(self.SPALTEN) - 1):
            kopf.setSectionResizeMode(spalte, QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(len(self.SPALTEN) - 1, QHeaderView.ResizeMode.Stretch)

        return self.tabelle

    def _baue_knopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()

        self.knopf_neu = QPushButton("Eintrag hinzufügen")
        self.knopf_neu.setDefault(True)
        self.knopf_neu.clicked.connect(self.neuer_eintrag)

        self.knopf_bearbeiten = QPushButton("Bearbeiten")
        self.knopf_bearbeiten.clicked.connect(self.bearbeite_eintrag)

        self.knopf_loeschen = QPushButton("Löschen")
        self.knopf_loeschen.clicked.connect(self.loesche_eintrag)

        self.knopf_abwesenheit = QPushButton("Urlaub / Abwesenheit …")
        self.knopf_abwesenheit.setToolTip(
            "Trägt für diesen Tag Urlaub, Krankheit oder Freizeitausgleich ein. "
            "Das Tagessoll sinkt dadurch — bei einem halben Tag auf die Hälfte."
        )
        self.knopf_abwesenheit.clicked.connect(self.erfasse_abwesenheit)

        zeile.addWidget(self.knopf_neu)
        zeile.addWidget(self.knopf_bearbeiten)
        zeile.addWidget(self.knopf_loeschen)
        zeile.addSpacing(16)
        zeile.addWidget(self.knopf_abwesenheit)
        zeile.addStretch()

        return zeile

    def _ordne_tabulatorreihenfolge(self) -> None:
        """Legt die Reihenfolge für die Tabulatortaste fest.

        Das muss **nach** dem Aufbau des Layouts geschehen: Vorher gehören die
        Bedienelemente noch zu keinem Fenster, und Qt lehnt die Anordnung ab.
        """
        QWidget.setTabOrder(self.knopf_zurueck, self.knopf_heute)
        QWidget.setTabOrder(self.knopf_heute, self.knopf_vor)
        QWidget.setTabOrder(self.knopf_vor, self.tabelle)
        QWidget.setTabOrder(self.tabelle, self.knopf_neu)
        QWidget.setTabOrder(self.knopf_neu, self.knopf_bearbeiten)
        QWidget.setTabOrder(self.knopf_bearbeiten, self.knopf_loeschen)

    # -- Daten ----------------------------------------------------------------

    def aktueller_tag(self) -> date:
        return self._datum

    def zeige_datum(self, datum: date) -> None:
        """Wechselt auf einen bestimmten Tag."""
        self._datum = datum
        self.kontext.bus.status_meldung.emit(f"Tag gewechselt: {formatiere_datum(datum, True)}", 5000)
        self.aktualisieren()

    def verschiebe_tag(self, tage: int) -> None:
        self._datum += timedelta(days=tage)
        self.aktualisieren()

    def zeige_heute(self) -> None:
        self._datum = date.today()
        self.aktualisieren()

    def aktualisieren(self) -> None:
        """Baut Tabelle und Summen vollständig neu auf."""
        # Beim Beenden wird die Datenbank geschlossen; danach darf nichts mehr
        # nachgeladen werden.
        if not self.kontext.ist_offen:
            return
        self.anzeige_datum.setText(formatiere_datum(self._datum, mit_wochentag=True))

        eintraege = repo_eintraege.fuer_tag(self.kontext.conn, self._datum)
        abwesenheiten = repo_abwesenheiten.fuer_tag(self.kontext.conn, self._datum)
        soll = self._soll(abwesenheiten)

        self._fuelle_tabelle(eintraege)
        self._aktualisiere_summen(eintraege, soll)
        self._zeige_tageshinweis(abwesenheiten, soll)
        self._aktualisiere_knoepfe()

    def _fuelle_tabelle(self, eintraege: list[Zeiteintrag]) -> None:
        gemerkt = self._gewaehlt_id
        vorherige_zeile = self._gewaehlt_zeile

        # Während die Zeilen entstehen, meldet Qt Auswahländerungen, die aus dem
        # Neuaufbau stammen. Sie dürfen den Merker nicht überschreiben, sonst
        # stünde am Ende die Zeile im Merker, die Qt unterwegs gesetzt hat.
        self._im_aufbau = True
        try:
            self._fuelle_zeilen(eintraege)
        finally:
            self._im_aufbau = False

        if not eintraege:
            # Nichts markiert, nichts zu merken — sonst führte der Merker beim
            # nächsten Eintrag wieder nach oben.
            self._gewaehlt_id = None
            self._gewaehlt_zeile = 0
            return

        zeile = self._zeile_von(eintraege, gemerkt)
        if zeile < 0:
            zeile = min(vorherige_zeile, len(eintraege) - 1)
        self.tabelle.setCurrentCell(zeile, max(0, self.tabelle.currentColumn()))
        self._merke_auswahl()

    def _fuelle_zeilen(self, eintraege: list[Zeiteintrag]) -> None:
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

    def _merke_auswahl(self) -> None:
        """Hält fest, was der Nutzer markiert hat — den Eintrag, nicht die Zeile."""
        if self._im_aufbau:
            return
        zeile = self.tabelle.currentRow()
        eintrag_id = self._id_der_zeile(zeile)
        if eintrag_id is None:
            return
        self._gewaehlt_id = eintrag_id
        self._gewaehlt_zeile = zeile

    def _id_der_zeile(self, zeile: int) -> int | None:
        """Der Schlüssel des Eintrags in dieser Zeile — oder ``None``."""
        if zeile < 0:
            return None
        element = self.tabelle.item(zeile, 0)
        if element is None:
            return None
        return element.data(Qt.ItemDataRole.UserRole)

    def _zeile_von(self, eintraege: list[Zeiteintrag], eintrag_id: int | None) -> int:
        """Die Zeile, in der dieser Eintrag steht — ``-1``, wenn er fehlt."""
        if eintrag_id is None:
            return -1
        for zeile, eintrag in enumerate(eintraege):
            if eintrag.id == eintrag_id:
                return zeile
        return -1

    def _soll(self, abwesenheiten: list[Abwesenheit]) -> int:
        """Die Sollarbeitszeit dieses Tages in Minuten."""
        from zeiterfassung.domain.soll import tagessoll

        return tagessoll(
            self.kontext.arbeitszeit,
            self._datum,
            feiertage=self.kontext.feiertage,
            abwesenheiten=abwesenheiten,
        )

    def _aktualisiere_summen(self, eintraege: list[Zeiteintrag], soll: int) -> None:
        from zeiterfassung.domain.modelle import TagesWert

        ist = sum(eintrag.dauer_min for eintrag in eintraege)
        wert = TagesWert(datum=self._datum, ist_min=ist, soll_min=soll)
        saldo_farbe = farbe_fuer_saldo(wert.saldo_min)

        # Der Feiertag steht nicht mehr hier: Er hat seinen Platz im Streifen über
        # der Tabelle, wo er zu sehen ist. Als Zusatz am Ende dieser Zeile war er
        # zu übersehen — gemeldet.
        self.anzeige_summe.setText(
            f"Ist {formatiere_dauer(ist)} h   ·   Soll {formatiere_dauer(soll)} h   ·   "
            f"Saldo <span style='color:{saldo_farbe}'>{formatiere_saldo(wert.saldo_min)}</span>"
        )
        self.anzeige_summe.setTextFormat(Qt.TextFormat.RichText)

    def _zeige_tageshinweis(self, abwesenheiten: list[Abwesenheit], soll: int) -> None:
        """Füllt den Streifen und blendet ihn ein — oder aus."""
        beschreibung = beschreibe_tag(
            abwesenheiten, self.kontext.feiertage.name(self._datum) or "", soll
        )
        if beschreibung is None:
            self.streifen_abwesenheit.setVisible(False)
            return

        titel, erklaerung, farbe = beschreibung
        self.streifen_titel.setText(titel)
        self.streifen_erklaerung.setText(erklaerung)
        self.streifen_abwesenheit.setStyleSheet(self._streifen_stil(farbe))
        self.streifen_abwesenheit.setVisible(True)

    def _streifen_stil(self, farbe: str) -> str:
        """Der Stil des Streifens in der Farbe des Anlasses.

        Der Grund scheint durch, statt eine eigene Farbe zu setzen: Die
        Fensterfläche darunter ist im hellen Erscheinungsbild hell und im dunklen
        dunkel, und dieselbe durchscheinende Farbe wirkt auf beiden richtig. Die
        Schrift bleibt in der Farbe der Palette — eine farbige Schrift auf
        farbigem Grund wäre im dunklen Modus schnell unlesbar.
        """
        return (
            "QFrame#abwesenheitsstreifen {"
            f" background: {als_rgba(farbe, STAERKE_GRUND)};"
            f" border-left: 5px solid {farbe};"
            " border-radius: 4px;"
            "}"
        )

    def _gewaehlter_eintrag(self) -> Zeiteintrag | None:
        zeile = self.tabelle.currentRow()
        eintrag_id = self._id_der_zeile(zeile)
        if eintrag_id is None:
            return None
        return repo_eintraege.nach_id(self.kontext.conn, eintrag_id)

    def _aktualisiere_knoepfe(self) -> None:
        vorhanden = self._gewaehlter_eintrag() is not None
        self.knopf_bearbeiten.setEnabled(vorhanden)
        self.knopf_loeschen.setEnabled(vorhanden)

    # -- Aktionen -------------------------------------------------------------

    def _vorschlag(self) -> tuple[int, int]:
        """Was für einen neuen Eintrag vorgefüllt wird.

        Der nächste Block beginnt dort, wo der letzte endete — oder, wenn noch
        keiner erfasst ist, zur eingestellten üblichen Startzeit.
        """
        from zeiterfassung.domain.vorschlag import vorschlag_fuer_neuen_eintrag
        from zeiterfassung.services import einstellungen

        vorhandene = repo_eintraege.fuer_tag(self.kontext.conn, self._datum)
        ueblich_start, ueblich_ende = einstellungen.lade_uebliche_zeiten(self.kontext.conn)
        return vorschlag_fuer_neuen_eintrag(
            vorhandene, ueblicher_start=ueblich_start, uebliches_ende=ueblich_ende
        )

    def neuer_eintrag(self) -> None:
        dialog = EintragDialog(
            self.kontext, datum=self._datum, vorschlag=self._vorschlag(), parent=self
        )
        dialog.exec()
        self.aktualisieren()

    def erfasse_abwesenheit(self) -> None:
        """Öffnet den Dialog für Urlaub, Krankheit oder Freizeitausgleich.

        Er trägt für den angezeigten Tag ein — nicht für heute. Wer in der
        Wochenansicht zwei Tage zurückblättert, will den Urlaub dort eintragen.
        """
        from zeiterfassung.ui.dialog_abwesenheit import AbwesenheitDialog

        dialog = AbwesenheitDialog(self.kontext, datum=self._datum, parent=self)
        dialog.exec()
        self.aktualisieren()

    def bearbeite_eintrag(self, element=None) -> None:
        """Öffnet den markierten Eintrag — im Feld der angeklickten Spalte.

        ``element`` kommt vom Signal ``itemActivated`` und trägt die Spalte, in
        der doppelgeklickt wurde. Wer in die Notizspalte doppelklickt, landet
        damit im Notizfeld, statt sich erst durchzutabben.

        Der Knopf „Bearbeiten" und die Aktion im Menü übergeben nichts; die
        Menüaktion schickt beim Auslösen ein ``False`` mit. Das ist kein
        Tabelleneintrag und wird deshalb übergangen.
        """
        eintrag = self._gewaehlter_eintrag()
        if eintrag is None:
            return

        fokus = None
        if isinstance(element, QTableWidgetItem):
            fokus = FELD_JE_SPALTE.get(element.column())

        dialog = EintragDialog(
            self.kontext,
            datum=eintrag.datum,
            eintrag=eintrag,
            fokus=fokus,
            parent=self,
        )
        dialog.exec()
        self.aktualisieren()

    def loesche_eintrag(self) -> None:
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
