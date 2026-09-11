"""Der Dialog zum Zurücksetzen aller Daten.

Er ist bewusst umständlich: Wer hier klickt, verliert die Arbeit von Monaten. Eine
Rückfrage „Wirklich?" wäre zu wenig — sie wird weggeklickt. Deshalb zeigt der Dialog
zuerst, **was** verloren geht, und verlangt dann ein Wort, das man nicht aus Versehen
tippt.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.konstanten import APP_NAME
from zeiterfassung.services.backup import liste_sicherungen
from zeiterfassung.services.einstellungen import STANDARD_HOTKEY
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.services.zuruecksetzen import Datenbestand, datenbestand, loesche_alle_daten

#: Dieses Wort muss eingetippt werden. Bewusst ein Wort und kein „Ja" — es soll
#: nicht beiläufig entstehen.
BESTAETIGUNGSWORT = "LÖSCHEN"


def _zeile(beschriftung: str, wert: str, *, warnen: bool = False) -> QWidget:
    """Eine Zeile „Bezeichnung … Wert" für die Übersicht."""
    behaelter = QWidget()
    layout = QHBoxLayout(behaelter)
    layout.setContentsMargins(0, 0, 0, 0)

    name = QLabel(beschriftung)
    layout.addWidget(name)
    layout.addStretch()

    zahl = QLabel(wert)
    schrift = zahl.font()
    schrift.setBold(True)
    zahl.setFont(schrift)
    if warnen:
        zahl.setStyleSheet("color: #EF4444;")
    layout.addWidget(zahl)

    return behaelter


class ZuruecksetzenDialog(QDialog):
    """Fragt nach und löscht dann alle erfassten Daten."""

    def __init__(self, kontext: Kontext, *, eltern: QWidget | None = None):
        super().__init__(eltern)
        self.kontext = kontext
        self._bestand = datenbestand(kontext.conn)
        self._geloescht: Datenbestand | None = None

        self.setWindowTitle("Alle Daten zurücksetzen")
        self.setMinimumWidth(560)
        self._baue_oberflaeche()

    # -- Aufbau ---------------------------------------------------------------

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        warnung = QLabel(
            "<b>Dieser Schritt lässt sich nicht rückgängig machen.</b><br><br>"
            "Entfernt werden alle Projekte, Zeiteinträge, Abwesenheiten und "
            "Einstellungen. Die Anwendung ist danach wie am ersten Tag."
        )
        warnung.setWordWrap(True)
        layout.addWidget(warnung)

        layout.addWidget(self._uebersicht())
        layout.addWidget(self._sicherungshinweis())
        layout.addWidget(self._bestaetigung())

        knoepfe = QDialogButtonBox()
        self.knopf_abbrechen = knoepfe.addButton(
            "Abbrechen", QDialogButtonBox.ButtonRole.RejectRole
        )
        self.knopf_loeschen = knoepfe.addButton(
            "Endgültig löschen", QDialogButtonBox.ButtonRole.DestructiveRole
        )
        # Der Löschknopf ist erst bedienbar, wenn das Wort eingetippt ist.
        self.knopf_loeschen.setEnabled(False)

        knoepfe.rejected.connect(self.reject)
        # Bewusst am Knopf selbst und nicht am ``accepted`` der Box: Die Box meldet
        # nur AcceptRole- und YesRole-Knöpfe als „accepted" — ein DestructiveRole-Knopf
        # löste dort nichts aus, und das Löschen bliebe wirkungslos.
        self.knopf_loeschen.clicked.connect(self._loesche)
        layout.addWidget(knoepfe)

    def _uebersicht(self) -> QFrame:
        rahmen = QFrame(self)
        rahmen.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(rahmen)

        ueberschrift = QLabel("Das geht verloren:")
        schrift = ueberschrift.font()
        schrift.setBold(True)
        ueberschrift.setFont(schrift)
        layout.addWidget(ueberschrift)

        layout.addWidget(_zeile("Projekte", str(self._bestand.projekte), warnen=True))
        layout.addWidget(
            _zeile("Zeiteinträge", str(self._bestand.zeiteintraege), warnen=True)
        )
        layout.addWidget(
            _zeile("Abwesenheiten", str(self._bestand.abwesenheiten), warnen=True)
        )
        layout.addWidget(
            _zeile("Urlaubskonten", str(self._bestand.urlaubskonten), warnen=True)
        )
        layout.addWidget(
            _zeile("Einstellungen", str(self._bestand.einstellungen), warnen=True)
        )

        if self._bestand.ist_leer:
            leer = QLabel(
                "Es ist nichts erfasst — dieser Schritt würde nichts entfernen."
            )
            leer.setWordWrap(True)
            leer.setEnabled(False)
            layout.addWidget(leer)

        return rahmen

    def _sicherungshinweis(self) -> QFrame:
        """Weist darauf hin, dass die Sicherungen erhalten bleiben.

        Das ist der wichtigste Satz des Dialogs: Er nimmt die Angst vor dem Klick —
        und er stimmt, weil die Sicherungen als Dateien daneben liegen.
        """
        vorhandene = liste_sicherungen()
        rahmen = QFrame(self)
        rahmen.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(rahmen)

        if vorhandene:
            text = (
                f"<b>Ihre {len(vorhandene)} Sicherungen bleiben erhalten.</b><br>"
                "Falls Sie diesen Schritt bereuen, lässt sich der letzte Stand unter "
                "„Datensicherung“ wieder einspielen."
            )
            rahmen.setStyleSheet("QFrame { border: 1px solid #10B981; border-radius: 6px; }")
        else:
            text = (
                "<b>Es gibt noch keine Sicherung.</b><br>"
                "Brechen Sie hier ab und legen Sie zuerst unter „Datensicherung“ eine "
                "an — dann lässt sich dieser Schritt rückgängig machen."
            )
            rahmen.setStyleSheet("QFrame { border: 1px solid #F59E0B; border-radius: 6px; }")

        label = QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label)
        return rahmen

    def _bestaetigung(self) -> QWidget:
        behaelter = QWidget(self)
        layout = QVBoxLayout(behaelter)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        aufforderung = QLabel(f"Zum Bestätigen <b>{BESTAETIGUNGSWORT}</b> eingeben:")
        layout.addWidget(aufforderung)

        self.feld_bestaetigung = QLineEdit()
        self.feld_bestaetigung.setPlaceholderText(BESTAETIGUNGSWORT)
        self.feld_bestaetigung.textChanged.connect(self._pruefe_eingabe)
        layout.addWidget(self.feld_bestaetigung)

        self.schalter_sicherung = QCheckBox(
            "Ich habe verstanden, dass die erfassten Daten danach weg sind"
        )
        self.schalter_sicherung.toggled.connect(self._pruefe_eingabe)
        layout.addWidget(self.schalter_sicherung)

        return behaelter

    # -- Ablauf ---------------------------------------------------------------

    def _pruefe_eingabe(self) -> None:
        """Gibt den Löschknopf erst frei, wenn Wort und Häkchen stimmen."""
        wort_stimmt = self.feld_bestaetigung.text().strip() == BESTAETIGUNGSWORT
        haekchen = self.schalter_sicherung.isChecked()
        self.knopf_loeschen.setEnabled(wort_stimmt and haekchen)

    def _loesche(self) -> None:
        self._geloescht = loesche_alle_daten(self.kontext.conn)

        # Alle Ansichten müssen neu aufbauen: Die Daten, die sie zeigen, gibt es
        # nicht mehr.
        self.kontext.bus.projekte_geaendert.emit()
        self.kontext.bus.abwesenheiten_geaendert.emit()
        self.kontext.bus.einstellungen_geaendert.emit()

        # Der globale Hotkey steht jetzt wieder auf seiner Vorgabe. Der laufende
        # Dienst merkt das nicht von selbst — ohne dieses Signal bliebe eine
        # Tastenkombination aktiv, die es laut Einstellungen nicht mehr gibt.
        self.kontext.bus.globaler_hotkey_geaendert.emit(STANDARD_HOTKEY)

        self.kontext.bus.daten_neu_geladen.emit()

        self.accept()

    @property
    def geloescht(self) -> Datenbestand | None:
        """Was entfernt wurde — nach ``accept()`` auslesbar."""
        return self._geloescht
