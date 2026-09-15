"""Reiter „Einstellungen": Arbeitszeit, Urlaub, Feiertage, Darstellung, Sicherung."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.modelle import HALBTAGE_PRO_TAG, Arbeitszeit
from zeiterfassung.domain.vorschlag import pruefe_ueblichen_rahmen
from zeiterfassung.konstanten import (
    BUNDESLAENDER,
    DARSTELLUNGS_MODI,
    MODUS_BEZEICHNUNGEN,
    WOCHENTAGE_KURZ,
)
from zeiterfassung.services import einstellungen
from zeiterfassung.services.backup import liste_sicherungen
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.widgets.dauer_eingabe import DauerEingabe
from zeiterfassung.ui.widgets.fokus import mache_tab_erreichbar
from zeiterfassung.ui.widgets.kuerzel_eingabe import KuerzelEingabe
from zeiterfassung.ui.widgets.zeit_eingabe import ZeitEingabe


def _begrenze_auf_inhalt(feld, breitester_text: str) -> None:
    """Gibt einem Drehfeld die Breite, die sein längster Wert braucht.

    Ohne Grenze zieht sich das Feld in einem Formular über die ganze Breite und
    sieht dann aus wie ein Textfeld — die übrigen Zahlenfelder der Seite sind
    schmal.

    Gemessen statt geraten: Eine feste Zahl in Pixeln passt bei einer anderen
    Schriftgröße womöglich nicht mehr, und der längste Wert wäre abgeschnitten.
    """
    from PySide6.QtGui import QFontMetrics

    masse = QFontMetrics(feld.font())
    # Die beiden Pfeilknöpfe rechts und etwas Luft an den Seiten.
    feld.setFixedWidth(masse.horizontalAdvance(breitester_text) + 40)


class EinstellungenAnsicht(QWidget):
    """Alle Einstellungen an einer Stelle."""

    def __init__(self, kontext: Kontext, parent: QWidget | None = None):
        super().__init__(parent)
        self.kontext = kontext
        self._wochentag_felder: list[DauerEingabe] = []

        aeusseres = QVBoxLayout(self)
        aeusseres.setContentsMargins(0, 0, 0, 0)

        inhalt = QWidget()
        layout = QVBoxLayout(inhalt)

        layout.addWidget(self._gruppe_darstellung())
        layout.addWidget(self._gruppe_arbeitszeit())
        layout.addWidget(self._gruppe_urlaub())
        layout.addWidget(self._gruppe_feiertage())
        layout.addWidget(self._gruppe_betrieb())
        layout.addWidget(self._gruppe_sicherung())
        layout.addWidget(self._gruppe_zuruecksetzen())
        layout.addStretch()

        blatt = QScrollArea()
        blatt.setWidgetResizable(True)
        blatt.setFrameShape(QScrollArea.Shape.NoFrame)
        blatt.setWidget(inhalt)
        aeusseres.addWidget(blatt)

        aeusseres.addLayout(self._knopfzeile())

        self.laden()
        mache_tab_erreichbar(self)

    # -- Gruppen --------------------------------------------------------------

    def _gruppe_darstellung(self) -> QGroupBox:
        gruppe = QGroupBox("Darstellung")
        formular = QFormLayout(gruppe)

        self.auswahl_modus = QComboBox()
        for modus in DARSTELLUNGS_MODI:
            self.auswahl_modus.addItem(MODUS_BEZEICHNUNGEN[modus], modus)
        # Sofort anwenden, damit die Wirkung sichtbar wird, ohne erst zu speichern.
        self.auswahl_modus.currentIndexChanged.connect(self._darstellung_geaendert)
        formular.addRow("Erscheinungsbild", self.auswahl_modus)

        hinweis = QLabel(
            "„Wie das System“ folgt der Einstellung des Betriebssystems und reagiert "
            "auch darauf, wenn sie im Betrieb wechselt."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        formular.addRow("", hinweis)

        return gruppe

    def _gruppe_arbeitszeit(self) -> QGroupBox:
        gruppe = QGroupBox("Arbeitszeit")
        layout = QVBoxLayout(gruppe)

        obere = QFormLayout()
        self.feld_wochenarbeitszeit = DauerEingabe(2400)
        self.feld_wochenarbeitszeit.wert_geaendert.connect(self._wochenarbeitszeit_geaendert)
        self.feld_wochenarbeitszeit.editingFinished.connect(self._verteile_wochenarbeitszeit)
        obere.addRow("Wochenarbeitszeit", self.feld_wochenarbeitszeit)

        # Hier und nicht nur in der Einrichtung: Die Startzeit bestimmt, womit ein
        # neuer Tag vorgefüllt wird, und wer sie ändern will, sucht bei der
        # Arbeitszeit — nicht in einem Dialog, den man einmal durchlaufen hat.
        rahmen = QHBoxLayout()
        # Ohne Ränder, sonst rückt „von" im Behälter gegenüber den übrigen Feldern ein.
        rahmen.setContentsMargins(0, 0, 0, 0)
        self.feld_uebliche_start = ZeitEingabe(7 * 60)
        self.feld_uebliche_ende = ZeitEingabe(18 * 60, erlaubt_24_uhr=True)
        rahmen.addWidget(self.feld_uebliche_start)
        rahmen.addWidget(QLabel("bis"))
        rahmen.addWidget(self.feld_uebliche_ende)
        rahmen.addStretch()
        behaelter = QWidget()
        behaelter.setLayout(rahmen)
        obere.addRow("Übliche Arbeitszeit", behaelter)

        hinweis = QLabel("Ein neuer Tag beginnt mit dieser Startzeit.")
        hinweis.setEnabled(False)
        obere.addRow("", hinweis)
        layout.addLayout(obere)

        verteilung = QFormLayout()
        for index, name in enumerate(WOCHENTAGE_KURZ):
            feld = DauerEingabe(0)
            feld.wert_geaendert.connect(self._aktualisiere_summe)
            self._wochentag_felder.append(feld)
            verteilung.addRow(name, feld)
        layout.addLayout(verteilung)

        self.anzeige_summe = QLabel()
        self.anzeige_summe.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.anzeige_summe)

        erklaerung = QLabel(
            "Die Wochenarbeitszeit ist die Richtschnur. Ändert man sie, verteilt sie "
            "sich gleichmäßig auf die Tage, an denen bisher gearbeitet wird. Einzelne "
            "Tage lassen sich danach abweichend einstellen — etwa ein kurzer Freitag."
        )
        erklaerung.setWordWrap(True)
        erklaerung.setEnabled(False)
        layout.addWidget(erklaerung)

        return gruppe

    def _gruppe_urlaub(self) -> QGroupBox:
        gruppe = QGroupBox("Urlaub und Überstunden")
        formular = QFormLayout(gruppe)

        # Urlaub wird in **Tagen** angegeben, nicht in Stunden: Niemand sagt
        # „ich habe 240 Stunden Urlaub“. Halbe Tage sind über die Schrittweite
        # von 0,5 möglich.
        self.feld_urlaubsanspruch = _tage_feld()
        formular.addRow("Urlaubsanspruch im Jahr", self.feld_urlaubsanspruch)

        self.feld_uebertrag = _tage_feld()
        formular.addRow("Übertrag aus dem Vorjahr", self.feld_uebertrag)

        self.feld_ueberstunden_start = DauerEingabe(0)
        formular.addRow("Überstunden zu Jahresbeginn", self.feld_ueberstunden_start)

        hinweis = QLabel(
            "Der Urlaub wird in Tagen geführt, halbe Tage sind möglich. "
            "Die Überstunden zu Jahresbeginn sind dagegen eine Zeitangabe."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        formular.addRow("", hinweis)

        return gruppe

    def _gruppe_feiertage(self) -> QGroupBox:
        gruppe = QGroupBox("Feiertage")
        formular = QFormLayout(gruppe)

        self.auswahl_bundesland = QComboBox()
        for kuerzel, name in BUNDESLAENDER.items():
            self.auswahl_bundesland.addItem(name, kuerzel)
        formular.addRow("Bundesland", self.auswahl_bundesland)

        hinweis = QLabel(
            "An Feiertagen sinkt das Tagessoll auf null. Die regionalen Feiertage "
            "hängen vom Bundesland ab."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        formular.addRow("", hinweis)

        return gruppe

    def _gruppe_betrieb(self) -> QGroupBox:
        """Alles, was mit dem Betriebssystem zu tun hat."""
        gruppe = QGroupBox("Betrieb")
        formular = QFormLayout(gruppe)

        hotkey_zeile = QHBoxLayout()
        # Ohne Ränder, sonst rückt das Feld im Behälter gegenüber den übrigen ein.
        hotkey_zeile.setContentsMargins(0, 0, 0, 0)
        self.feld_hotkey = KuerzelEingabe()
        self.feld_hotkey.setClearButtonEnabled(True)
        self.feld_hotkey.setToolTip(
            "Systemweit gültig: holt die Zeiterfassung nach vorn und zeigt den "
            "heutigen Tag. Leer lassen, wenn kein globales Kürzel gewünscht ist."
        )
        # Solange hier aufgenommen wird, ist das Kürzel außer Betrieb. Sonst löst
        # die Kombination aus, die gerade gedrückt wird — und das Fenster springt
        # mitten in der Aufnahme auf „Heute".
        self.feld_hotkey.aufnahme.connect(self.kontext.bus.hotkey_ausgesetzt.emit)
        hotkey_zeile.addWidget(self.feld_hotkey)

        knopf_hotkey = QPushButton("Übernehmen")
        knopf_hotkey.clicked.connect(self._uebernehme_hotkey)
        hotkey_zeile.addWidget(knopf_hotkey)
        hotkey_zeile.addStretch()

        behaelter = QWidget()
        behaelter.setLayout(hotkey_zeile)
        formular.addRow("Globales Tastenkürzel", behaelter)

        self.anzeige_hotkey = QLabel()
        self.anzeige_hotkey.setWordWrap(True)
        self.anzeige_hotkey.setEnabled(False)
        # Linksbündig: In einem Formular sitzt die Beschriftung in der linken
        # Spalte, der Text in der rechten. Eine mittig gesetzte Zeile fällt aus
        # dem Raster und liest sich schlechter.
        self.anzeige_hotkey.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        formular.addRow(self.anzeige_hotkey)

        self.schalter_autostart = QCheckBox("Beim Anmelden automatisch starten")
        self.schalter_autostart.toggled.connect(self._autostart_geaendert)
        formular.addRow(self.schalter_autostart)

        self.anzeige_autostart = QLabel()
        self.anzeige_autostart.setWordWrap(True)
        self.anzeige_autostart.setEnabled(False)
        formular.addRow(self.anzeige_autostart)

        self.kontext.bus.hotkey_status_geaendert.connect(self._zeige_hotkey_status)

        return gruppe

    def _gruppe_sicherung(self) -> QGroupBox:
        """Die laufende Sicherung und der Weg in den Sicherungsdialog."""
        gruppe = QGroupBox("Datensicherung")
        layout = QVBoxLayout(gruppe)

        formular = QFormLayout()
        self.feld_sicherungsintervall = QComboBox()
        for stunden, beschriftung in (
            (1, "stündlich"),
            (6, "alle 6 Stunden"),
            (24, "täglich"),
            (168, "wöchentlich"),
        ):
            self.feld_sicherungsintervall.addItem(beschriftung, stunden)
        formular.addRow("Automatisch sichern", self.feld_sicherungsintervall)

        self.feld_sicherungsalter = QSpinBox()
        self.feld_sicherungsalter.setRange(0, 3650)
        self.feld_sicherungsalter.setSuffix(" Tage")
        _begrenze_auf_inhalt(self.feld_sicherungsalter, "3650 Tage")
        self.feld_sicherungsalter.setSpecialValueText("nur die neuesten behalten")
        self.feld_sicherungsalter.setToolTip(
            "Sicherungen, die älter sind, werden beim Anlegen einer neuen entfernt. "
            "So wächst der Ordner nicht unbegrenzt. Die neuesten bleiben in jedem "
            "Fall — ein alter Stand ist besser als keiner."
        )
        formular.addRow("Aufbewahren für", self.feld_sicherungsalter)
        layout.addLayout(formular)

        self.anzeige_sicherungen = QLabel()
        self.anzeige_sicherungen.setWordWrap(True)
        self.anzeige_sicherungen.setEnabled(False)
        layout.addWidget(self.anzeige_sicherungen)

        knoepfe = QHBoxLayout()
        self.knopf_sicherungen = QPushButton("Sicherungen …")
        self.knopf_sicherungen.setToolTip(
            "Zeigt alle Sicherungen. Dort lässt sich eine auswählen, ansehen und\n"
            "wiederherstellen."
        )
        self.knopf_sicherungen.clicked.connect(self._oeffne_sicherungsdialog)

        knopf_ordner = QPushButton("Ordner öffnen")
        knopf_ordner.clicked.connect(self._oeffne_sicherungsordner)

        knoepfe.addWidget(self.knopf_sicherungen)
        knopf_ordner.setToolTip("Zeigt die Sicherungsdateien im Dateimanager.")
        knoepfe.addWidget(knopf_ordner)
        knoepfe.addStretch()
        layout.addLayout(knoepfe)

        return gruppe

    def _gruppe_zuruecksetzen(self) -> QGroupBox:
        """Die gefährlichste Stelle der Anwendung.

        Sie ist deutlich abgesetzt — eigener Rahmen, rote Schrift — damit sie nicht
        beiläufig angeklickt wird. Die Absicherung übernimmt dann der Dialog: Er zeigt,
        was verloren geht, und verlangt ein Häkchen.

        Der Dialog bekommt deshalb **keinen** zweiten farbigen Rahmen: Zwei
        Umrandungen übereinander sehen nicht nach Warnung aus, sondern nach Versehen.
        """
        gruppe = QGroupBox("Alle Daten zurücksetzen")
        gruppe.setStyleSheet(
            "QGroupBox { border: 1px solid #EF4444; border-radius: 6px; }"
            "QGroupBox::title { color: #EF4444; }"
        )
        layout = QVBoxLayout(gruppe)

        warnung = QLabel(
            "Entfernt alle Projekte, Zeiteinträge und Einstellungen — die Anwendung "
            "ist danach wie am ersten Tag.\n\n"
            "Die Sicherungen bleiben dabei erhalten, sodass sich ein früherer Stand "
            "jederzeit wieder einspielen lässt."
        )
        warnung.setWordWrap(True)
        layout.addWidget(warnung)

        zeile = QHBoxLayout()
        self.knopf_zuruecksetzen = QPushButton("Alle Daten zurücksetzen …")
        self.knopf_zuruecksetzen.clicked.connect(self._oeffne_zuruecksetzen)
        zeile.addWidget(self.knopf_zuruecksetzen)
        zeile.addStretch()
        layout.addLayout(zeile)

        return gruppe

    def _knopfzeile(self) -> QHBoxLayout:
        zeile = QHBoxLayout()
        zeile.addStretch()

        self.knopf_verwerfen = QPushButton("Verwerfen")
        self.knopf_verwerfen.clicked.connect(self.laden)

        self.knopf_speichern = QPushButton("Speichern")
        self.knopf_speichern.setDefault(True)
        self.knopf_speichern.clicked.connect(self.speichern)

        zeile.addWidget(self.knopf_verwerfen)
        zeile.addWidget(self.knopf_speichern)
        return zeile

    # -- Laden und Speichern --------------------------------------------------

    def laden(self) -> None:
        """Übernimmt die gespeicherten Werte in die Felder."""
        arbeitszeit = self.kontext.arbeitszeit

        self.feld_wochenarbeitszeit.setze_minuten(arbeitszeit.wochenarbeitszeit_min)
        for index, feld in enumerate(self._wochentag_felder):
            feld.setze_minuten(arbeitszeit.wochentag_soll[index])

        # Urlaub wird intern in halben Tagen geführt und hier in Tagen angezeigt.
        self.feld_urlaubsanspruch.setValue(
            arbeitszeit.urlaubsanspruch_halbtage / HALBTAGE_PRO_TAG
        )
        self.feld_uebertrag.setValue(arbeitszeit.uebertrag_halbtage / HALBTAGE_PRO_TAG)
        self.feld_ueberstunden_start.setze_minuten(arbeitszeit.ueberstunden_start_min)

        start, ende = einstellungen.lade_uebliche_zeiten(self.kontext.conn)
        self.feld_uebliche_start.setze_minuten(start)
        self.feld_uebliche_ende.setze_minuten(ende)

        stelle = self.auswahl_bundesland.findData(arbeitszeit.bundesland)
        if stelle >= 0:
            self.auswahl_bundesland.setCurrentIndex(stelle)

        modus = einstellungen.lade_darstellung(self.kontext.conn)
        stelle = self.auswahl_modus.findData(modus)
        if stelle >= 0:
            self.auswahl_modus.blockSignals(True)
            self.auswahl_modus.setCurrentIndex(stelle)
            self.auswahl_modus.blockSignals(False)

        intervall = einstellungen.lade_backup_intervall(self.kontext.conn)
        stelle = self.feld_sicherungsintervall.findData(intervall)
        if stelle >= 0:
            self.feld_sicherungsintervall.setCurrentIndex(stelle)

        self.feld_sicherungsalter.setValue(einstellungen.lade_backup_alter(self.kontext.conn))

        self.feld_hotkey.setKeySequence(
            QKeySequence(einstellungen.lade_globalen_hotkey(self.kontext.conn))
        )
        self._aktualisiere_autostart()

        self._aktualisiere_summe()
        self._aktualisiere_sicherungsanzeige()

    def speichern(self) -> None:
        """Prüft die Eingaben und schreibt sie in die Datenbank."""
        fehler = self._pruefe()
        if fehler:
            QMessageBox.warning(self, "Einstellungen", fehler)
            return

        arbeitszeit = self._lese_arbeitszeit()
        self.kontext.arbeitszeit_geaendert(arbeitszeit)

        einstellungen.speichere_darstellung(self.kontext.conn, self.auswahl_modus.currentData())
        self.kontext.conn.execute(
            "INSERT INTO einstellung (schluessel, wert, geaendert_am)"
            " VALUES (?, ?, datetime('now'))"
            " ON CONFLICT(schluessel) DO UPDATE SET wert = excluded.wert,"
            " geaendert_am = excluded.geaendert_am",
            (
                einstellungen.SCHLUESSEL_BACKUP_INTERVALL,
                str(self.feld_sicherungsintervall.currentData()),
            ),
        )
        einstellungen.speichere_backup_alter(
            self.kontext.conn, self.feld_sicherungsalter.value()
        )
        einstellungen.speichere_uebliche_zeiten(
            self.kontext.conn,
            self.feld_uebliche_start.minuten(),
            self.feld_uebliche_ende.minuten(),
        )
        self.kontext.conn.commit()

        self.kontext.bus.einstellungen_geaendert.emit()
        self.kontext.bus.status_meldung.emit("Einstellungen gespeichert", 4000)

    def _pruefe(self) -> str | None:
        # Die Tagesfelder sind Drehfelder und können nichts Ungültiges enthalten;
        # geprüft werden nur die frei eingebbaren Zeitfelder.
        for feld in (
            self.feld_wochenarbeitszeit,
            *self._wochentag_felder,
            self.feld_ueberstunden_start,
        ):
            fehler = feld.pruefe()
            if fehler:
                return fehler

        if self.feld_wochenarbeitszeit.minuten() <= 0:
            return "Die Wochenarbeitszeit muss größer als null sein."

        # Eine Wochentagsverteilung ganz ohne Sollzeit würde dazu führen, dass
        # jeder Tag ein Saldo von null hätte und die Überstundenrechnung sinnlos würde.
        if sum(feld.minuten() for feld in self._wochentag_felder) == 0:
            return "Mindestens ein Wochentag braucht eine Sollzeit."

        fehler = self.feld_uebliche_start.pruefe() or self.feld_uebliche_ende.pruefe()
        if fehler:
            return fehler
        try:
            pruefe_ueblichen_rahmen(
                self.feld_uebliche_start.minuten(), self.feld_uebliche_ende.minuten()
            )
        except ValidierungsFehler as grund:
            return str(grund)

        return None

    def _lese_arbeitszeit(self) -> Arbeitszeit:
        return Arbeitszeit(
            wochenarbeitszeit_min=self.feld_wochenarbeitszeit.minuten(),
            wochentag_soll=tuple(feld.minuten() for feld in self._wochentag_felder),
            bundesland=self.auswahl_bundesland.currentData(),
            urlaubsanspruch_halbtage=round(
                self.feld_urlaubsanspruch.value() * HALBTAGE_PRO_TAG
            ),
            uebertrag_halbtage=round(self.feld_uebertrag.value() * HALBTAGE_PRO_TAG),
            ueberstunden_start_min=self.feld_ueberstunden_start.minuten(),
        )

    # -- Reaktionen -----------------------------------------------------------

    def _wochenarbeitszeit_geaendert(self) -> None:
        self._aktualisiere_summe()

    def _verteile_wochenarbeitszeit(self) -> None:
        """Verteilt eine geänderte Wochenarbeitszeit gleichmäßig auf die Arbeitstage."""
        neu = self.feld_wochenarbeitszeit.minuten()
        if neu <= 0:
            return
        if neu == sum(feld.minuten() for feld in self._wochentag_felder):
            return

        arbeitszeit = self._lese_arbeitszeit()
        verteilt = arbeitszeit.mit_wochenarbeitszeit(neu)
        for index, feld in enumerate(self._wochentag_felder):
            feld.setze_minuten(verteilt.wochentag_soll[index])
        self._aktualisiere_summe()

    def _aktualisiere_summe(self) -> None:
        summe = sum(feld.minuten() for feld in self._wochentag_felder)
        woche = self.feld_wochenarbeitszeit.minuten()
        differenz = summe - woche

        if differenz == 0:
            self.anzeige_summe.setText(
                f'<span style="color:#10B981">Summe der Wochentage: '
                f"{_als_stunden(summe)} — passt zur Wochenarbeitszeit.</span>"
            )
        else:
            richtung = "über" if differenz > 0 else "unter"
            self.anzeige_summe.setText(
                f'<span style="color:#F59E0B">Summe der Wochentage: {_als_stunden(summe)} — '
                f"{_als_stunden(abs(differenz))} {richtung} der Wochenarbeitszeit.</span>"
            )

    def _darstellung_geaendert(self) -> None:
        self.kontext.bus.darstellung_geaendert.emit(self.auswahl_modus.currentData())

    # -- Betrieb --------------------------------------------------------------

    def _uebernehme_hotkey(self) -> None:
        """Übernimmt ein geändertes systemweites Tastenkürzel sofort.

        Bewusst ohne Speichern-Schaltfläche: Nur so lässt sich ausprobieren, ob die
        Kombination auf diesem System überhaupt greift — und die Rückmeldung kommt
        unmittelbar.

        **Ein leeres Feld fragt nach.** Das Feld hat einen Knopf zum Leeren, und
        ein Klick darauf nimmt das Kürzel weg. Von außen sieht das aus wie „das
        Kürzel funktioniert nicht": In beiden Fällen löst nichts aus, und im
        Bestand steht danach kein Kürzel mehr. Die Rückfrage macht aus dem
        versehentlichen Löschen eine Entscheidung.
        """
        sequenz = self.feld_hotkey.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )

        if not sequenz and not self._bestaetige_entfernen():
            return

        einstellungen.speichere_globalen_hotkey(self.kontext.conn, sequenz)
        self.kontext.bus.globaler_hotkey_geaendert.emit(sequenz)

    def _bestaetige_entfernen(self) -> bool:
        """Fragt, ob das Kürzel wirklich entfernt werden soll."""
        antwort = QMessageBox.question(
            self,
            "Tastenkürzel",
            "Das Feld ist leer. Das globale Tastenkürzel wird damit entfernt — "
            "die Anwendung lässt sich dann nur noch über Fenster und Menü "
            "erreichen.\n\nMöchten Sie es entfernen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return antwort == QMessageBox.StandardButton.Yes

    def _zeige_hotkey_status(self, grund: str, meldung: str) -> None:
        """Zeigt an, ob das Kürzel wirkt — und wenn nicht, warum."""
        farben = {
            "ok": "#10B981",
            # Grau, nicht grün: „Kein Kürzel belegt" ist kein Erfolg. In Grün
            # sähe es aus, als wäre alles in Ordnung — während nichts auslöst.
            "kein_kuerzel": "#6B7280",
            "wayland": "#F59E0B",
            "ungueltig": "#EF4444",
            "fehler": "#EF4444",
        }
        farbe = farben.get(grund, "#6B7280")
        self.anzeige_hotkey.setText(f'<span style="color:{farbe}">{meldung}</span>')
        self.anzeige_hotkey.setTextFormat(Qt.TextFormat.RichText)

    def _autostart_geaendert(self) -> None:
        """Trägt die Anwendung ins Anmeldeobjekt ein oder entfernt sie wieder."""
        gewuenscht = self.schalter_autostart.isChecked()
        try:
            from zeiterfassung.system.autostart import backend, ermittle_programm

            dienst = backend()
            if gewuenscht:
                programm, argumente = ermittle_programm()
                dienst.aktiviere(programm, argumente)
            else:
                dienst.deaktiviere()
        except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
            QMessageBox.warning(self, "Automatischer Start", str(fehler))
            self.schalter_autostart.setChecked(not gewuenscht)
            return

        einstellungen.speichere_autostart_aktiv(self.kontext.conn, gewuenscht)
        self._aktualisiere_autostart()
        self.kontext.bus.status_meldung.emit(
            "Automatischer Start eingerichtet" if gewuenscht else "Automatischer Start entfernt",
            4000,
        )

    def _aktualisiere_autostart(self) -> None:
        """Zeigt, ob der Eintrag tatsächlich besteht.

        Gefragt wird das **System**, nicht die Einstellung: Wurde der Eintrag von
        Hand gelöscht, würde die Anzeige sonst dauerhaft etwas Falsches behaupten.
        """
        try:
            from zeiterfassung.system.autostart import backend

            dienst = backend()
            aktiv = dienst.ist_aktiv()
            self.schalter_autostart.blockSignals(True)
            self.schalter_autostart.setChecked(aktiv)
            self.schalter_autostart.blockSignals(False)
            self.anzeige_autostart.setText(f"Eingerichtet über: {dienst.beschreibung}")
        except Exception:  # noqa: BLE001 — auf unbekannten Systemen still bleiben
            self.schalter_autostart.setChecked(False)
            self.anzeige_autostart.setText(
                "Auf diesem System lässt sich der automatische Start nicht einrichten."
            )

    def _aktualisiere_sicherungsanzeige(self) -> None:
        vorhandene = liste_sicherungen()
        if not vorhandene:
            self.anzeige_sicherungen.setText("Es gibt noch keine Sicherungen.")
            return

        neueste = vorhandene[0]
        from datetime import datetime

        zeitpunkt = datetime.fromtimestamp(neueste.stat().st_mtime).strftime("%d.%m.%Y um %H:%M")
        self.anzeige_sicherungen.setText(
            f"{len(vorhandene)} Sicherungen vorhanden · zuletzt {zeitpunkt} · "
            f"Ort: {neueste.parent}"
        )

    # -- Sicherung ------------------------------------------------------------

    def _oeffne_sicherungsdialog(self) -> None:
        """Öffnet den Sicherungsdialog: anlegen, einspielen, Ordner öffnen.

        Anlegen und Einspielen liegen bewusst nicht mehr als Schaltflächen in der
        Einstellungsseite: Beides braucht einen Blick auf die vorhandenen Stände —
        welchen spiele ich ein, wann ist er entstanden —, und dafür ist ein Dialog
        der richtige Ort.
        """
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        dialog = SicherungDialog(self.kontext, eltern=self)
        dialog.exec()
        # Auch ohne Einspielen kann sich etwas geändert haben (neue Sicherung).
        self._aktualisiere_sicherungsanzeige()

    def _oeffne_sicherungsordner(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from zeiterfassung.pfade import backup_verzeichnis, stelle_sicher

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(stelle_sicher(backup_verzeichnis()))))

    # -- Zurücksetzen ---------------------------------------------------------

    def _oeffne_zuruecksetzen(self) -> None:
        """Öffnet die Danger-Aktion: alle Daten löschen, Sicherungen behalten."""
        from zeiterfassung.ui.dialog_zuruecksetzen import ZuruecksetzenDialog

        dialog = ZuruecksetzenDialog(self.kontext, eltern=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        geloescht = dialog.geloescht
        if geloescht is not None:
            self.kontext.bus.status_meldung.emit(
                f"Alle Daten zurückgesetzt — {geloescht.zeiteintraege} Zeiteinträge und "
                f"{geloescht.projekte} Projekte entfernt.",
                8000,
            )

        # Das Löschen hat die Einstellungen auf die Vorgaben zurückgesetzt; die
        # Felder dieser Seite zeigen noch die alten Werte.
        self.laden()


def _als_stunden(minuten: int) -> str:
    """Formatiert Minuten als Stundenangabe mit einer Nachkommastelle."""
    stunden = minuten / 60
    return f"{stunden:.1f} h".replace(".", ",")


def _tage_feld() -> QDoubleSpinBox:
    """Ein Eingabefeld für eine Anzahl von Urlaubstagen."""
    feld = QDoubleSpinBox()
    feld.setDecimals(1)
    feld.setSingleStep(0.5)
    feld.setRange(0.0, 365.0)
    feld.setSuffix(" Tage")
    _begrenze_auf_inhalt(feld, "365,0 Tage")
    feld.setToolTip("Halbe Tage sind möglich, etwa 2,5 für einen halben Urlaubstag.")
    return feld
