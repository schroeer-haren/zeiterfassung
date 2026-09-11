"""Der Einrichtungsdialog beim allerersten Start.

Er erscheint genau einmal — wenn die Datenbank neu angelegt wurde. Danach lässt er
sich über das Hilfemenü erneut aufrufen, drängt sich aber nicht wieder auf.

**Der Leitgedanke:** Wer diesen Dialog einfach durchklickt, soll danach eine
funktionierende Installation haben. Alle Vorgaben sind bereits richtig gewählt, jede
Zeile erklärt ihre Folge statt nur eine Einstellung zu benennen, und „Später" ist
gleichwertig zu „Einrichten" — nichts ist Pflicht.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from zeiterfassung.konstanten import APP_NAME
from zeiterfassung.pfade import beschreibe_plattform, datenverzeichnis
from zeiterfassung.services.kontext import Kontext


def _abschnitt(titel: str, erklaerung: str, *, eltern: QWidget) -> tuple[QVBoxLayout, QLabel]:
    """Baut einen Überschriftenblock mit Erklärtext und gibt das Layout zurück."""
    behaelter = QFrame(eltern)
    behaelter.setFrameShape(QFrame.Shape.StyledPanel)
    layout = QVBoxLayout(behaelter)
    layout.setSpacing(6)

    ueberschrift = QLabel(titel)
    schrift = ueberschrift.font()
    schrift.setBold(True)
    schrift.setPointSize(schrift.pointSize() + 1)
    ueberschrift.setFont(schrift)
    layout.addWidget(ueberschrift)

    text = QLabel(erklaerung)
    text.setWordWrap(True)
    text.setEnabled(False)
    layout.addWidget(text)

    return layout, behaelter


class EinrichtungsDialog(QDialog):
    """Führt einmalig durch die drei Entscheidungen der Einrichtung."""

    def __init__(self, kontext: Kontext, *, eltern: QWidget | None = None):
        super().__init__(eltern)
        self.kontext = kontext
        self._datenordner = Path(datenverzeichnis())

        self.setWindowTitle(f"{APP_NAME} einrichten")
        self.setMinimumWidth(620)
        self._baue_oberflaeche()
        self._aktualisiere_hotkey_status("", "")

    # -- Aufbau ---------------------------------------------------------------

    def _baue_oberflaeche(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        begruessung = QLabel(
            f"<b>Willkommen bei der {APP_NAME}.</b><br><br>"
            "Diese Anwendung erfasst Arbeitszeiten — ausschließlich auf diesem "
            "Rechner. Es wird nichts gesendet und nichts angemeldet."
        )
        begruessung.setWordWrap(True)
        layout.addWidget(begruessung)

        hinweis = QLabel(
            "Zwei Dinge lassen sich jetzt einrichten. Beides ist auch später noch "
            "in den Einstellungen zu ändern — du kannst also nichts falsch machen."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        layout.addWidget(hinweis)

        layout.addWidget(self._karte_datenordner())
        layout.addWidget(self._karte_autostart())
        layout.addWidget(self._karte_hotkey())

        layout.addStretch()

        knoepfe = QDialogButtonBox()
        self.knopf_spaeter = knoepfe.addButton("Später", QDialogButtonBox.ButtonRole.RejectRole)
        self.knopf_spaeter.setToolTip("Nichts einrichten — die Anwendung läuft trotzdem.")
        self.knopf_einrichten = knoepfe.addButton(
            "Einrichten", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.knopf_einrichten.setDefault(True)

        knoepfe.rejected.connect(self.reject)
        knoepfe.accepted.connect(self._richte_ein)
        layout.addWidget(knoepfe)

    def _karte_datenordner(self) -> QFrame:
        layout, karte = _abschnitt(
            "Wo sollen die Daten liegen?",
            f"Auf {beschreibe_plattform()} ist das der übliche Ort für "
            "Anwendungsdaten. Ein anderer Ordner bietet sich an, wenn die Zeiten "
            "etwa über einen synchronisierten Ordner auf mehrere Rechner sollen.",
            eltern=self,
        )

        zeile = QHBoxLayout()
        self.anzeige_ordner = QLabel(str(self._datenordner))
        self.anzeige_ordner.setWordWrap(True)
        self.anzeige_ordner.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        zeile.addWidget(self.anzeige_ordner, 1)

        knopf = QPushButton("Anderer Ordner …")
        knopf.clicked.connect(self._waehle_ordner)
        zeile.addWidget(knopf)

        behaelter = QWidget()
        behaelter.setLayout(zeile)
        layout.addWidget(behaelter)
        return karte

    def _karte_autostart(self) -> QFrame:
        try:
            from zeiterfassung.system.autostart import backend

            beschreibung = backend().beschreibung
        except Exception:  # noqa: BLE001 — auf unbekannten Systemen still bleiben
            beschreibung = ""

        zusatz = (
            f"Der Eintrag wird als {beschreibung} angelegt und lässt sich jederzeit "
            "wieder entfernen."
            if beschreibung
            else "Auf diesem System ist das nicht möglich — die Anwendung lässt sich "
            "dann von Hand starten."
        )

        layout, karte = _abschnitt(
            "Soll sie beim Anmelden starten?",
            "Dann ist sie nach dem Anmelden sofort über das Symbol im Infobereich "
            f"erreichbar, ohne dass ein Fenster stört. {zusatz}",
            eltern=self,
        )

        self.schalter_autostart = QCheckBox("Ja, im Hintergrund starten")
        self.schalter_autostart.setChecked(bool(beschreibung))
        self.schalter_autostart.setEnabled(bool(beschreibung))
        layout.addWidget(self.schalter_autostart)

        return karte

    def _karte_hotkey(self) -> QFrame:
        layout, karte = _abschnitt(
            "Tastenkürzel, das die Zeiterfassung nach vorn holt",
            "Es gilt systemweit, also auch wenn gerade ein anderes Programm im "
            "Vordergrund ist. Leer lassen, wenn keines gewünscht ist — erreichbar "
            "bleibt die Anwendung über das Symbol im Infobereich.",
            eltern=self,
        )

        zeile = QHBoxLayout()
        from zeiterfassung.services.tastenkuerzel import STANDARD_KUERZEL

        vorgabe = next(
            (k.standard for k in STANDARD_KUERZEL if k.kennung == "tag.heute"), "Ctrl+Alt+T"
        )
        self.feld_hotkey = QKeySequenceEdit(QKeySequence(vorgabe))
        self.feld_hotkey.setClearButtonEnabled(True)
        self.feld_hotkey.editingFinished.connect(self._uebernehme_hotkey)
        zeile.addWidget(self.feld_hotkey, 1)
        layout.addLayout(zeile)

        self.anzeige_hotkey = QLabel()
        self.anzeige_hotkey.setWordWrap(True)
        layout.addWidget(self.anzeige_hotkey)

        return karte

    # -- Aktionen -------------------------------------------------------------

    def _waehle_ordner(self) -> None:
        gewaehlt = QFileDialog.getExistingDirectory(
            self,
            "Datenordner wählen",
            str(self._datenordner),
        )
        if gewaehlt:
            self._datenordner = Path(gewaehlt)
            self.anzeige_ordner.setText(str(self._datenordner))

    def _uebernehme_hotkey(self) -> None:
        """Setzt das Kürzel sofort, damit die Rückmeldung unmittelbar kommt."""
        sequenz = self.feld_hotkey.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )
        if not sequenz:
            self._aktualisiere_hotkey_status("ok", "Kein Tastenkürzel gewählt.")
            return
        self.kontext.bus.globaler_hotkey_geaendert.emit(sequenz)
        self._aktualisiere_hotkey_status("ok", "Wird eingerichtet …")

    def _aktualisiere_hotkey_status(self, grund: str, meldung: str) -> None:
        """Zeigt an, ob das Kürzel greift."""
        farben = {
            "ok": "#10B981",
            "keine_berechtigung": "#F59E0B",
            "wayland": "#F59E0B",
            "ungueltig": "#EF4444",
            "fehler": "#EF4444",
        }
        farbe = farben.get(grund, "#6B7280")
        self.anzeige_hotkey.setText(f'<span style="color:{farbe}">{meldung}</span>')
        self.anzeige_hotkey.setTextFormat(Qt.TextFormat.RichText)

    def hotkey_status(self, grund: str, meldung: str) -> None:
        """Wird vom Hauptfenster gerufen, wenn der Dienst geantwortet hat."""
        self._aktualisiere_hotkey_status(grund, meldung)

    def _richte_ein(self) -> None:
        """Übernimmt die getroffenen Entscheidungen."""
        self._setze_datenordner()
        self._setze_autostart()
        self._setze_hotkey()
        self.accept()

    def _setze_datenordner(self) -> None:
        gewaehlt = self._datenordner
        if gewaehlt == Path(datenverzeichnis()):
            return

        from zeiterfassung.config import BootstrapConfig, speichern

        speichern(BootstrapConfig(datenverzeichnis=gewaehlt))
        self.kontext.bus.status_meldung.emit(
            f"Datenordner auf {gewaehlt} umgestellt — er wird beim nächsten Start "
            "verwendet.",
            8000,
        )

    def _setze_autostart(self) -> None:
        if not self.schalter_autostart.isEnabled():
            return
        if not self.schalter_autostart.isChecked():
            return

        from zeiterfassung.services import einstellungen

        try:
            from zeiterfassung.system.autostart import backend, ermittle_programm

            programm, argumente = ermittle_programm()
            backend().aktiviere(programm, argumente)
            einstellungen.speichere_autostart_aktiv(self.kontext.conn, True)
            self.kontext.bus.status_meldung.emit(
                "Die Zeiterfassung startet künftig beim Anmelden.", 6000
            )
        except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
            self.kontext.bus.status_meldung.emit(
                f"Der automatische Start ließ sich nicht einrichten: {fehler}", 10000
            )

    def _setze_hotkey(self) -> None:
        sequenz = self.feld_hotkey.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )
        from zeiterfassung.services import einstellungen

        einstellungen.speichere_globalen_hotkey(self.kontext.conn, sequenz)
        if sequenz:
            self.kontext.bus.globaler_hotkey_geaendert.emit(sequenz)
