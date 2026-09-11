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
    QComboBox,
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

from zeiterfassung.domain.modelle import Arbeitszeit
from zeiterfassung.konstanten import APP_NAME, BUNDESLAENDER, WOCHENTAGE_KURZ
from zeiterfassung.pfade import beschreibe_plattform, datenverzeichnis
from zeiterfassung.services.kontext import Kontext
from zeiterfassung.ui.widgets.dauer_eingabe import DauerEingabe
from zeiterfassung.ui.widgets.zeit_eingabe import ZeitEingabe


def _karte(titel: str, erklaerung: str, eltern: QWidget) -> tuple[QVBoxLayout, QFrame]:
    """Ein abgesetzter Block mit Überschrift und Erklärtext."""
    rahmen = QFrame(eltern)
    rahmen.setFrameShape(QFrame.Shape.StyledPanel)
    layout = QVBoxLayout(rahmen)
    layout.setSpacing(8)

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

    return layout, rahmen


class EinrichtungsDialog(QDialog):
    """Führt einmalig durch die Einrichtung."""

    def __init__(self, kontext: Kontext, *, eltern: QWidget | None = None):
        super().__init__(eltern)
        self.kontext = kontext
        self._datenordner = Path(datenverzeichnis())
        self._taegliche_felder: dict[int, DauerEingabe] = {}

        self.setWindowTitle(f"{APP_NAME} einrichten")
        self.setMinimumWidth(660)
        self._baue_oberflaeche()
        self._lade_vorhandene_werte()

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
            "Ein paar Dinge lassen sich jetzt einrichten, damit die Auswertungen "
            "stimmen. Alles ist auch später in den Einstellungen zu ändern — du "
            "kannst also nichts falsch machen."
        )
        hinweis.setWordWrap(True)
        hinweis.setEnabled(False)
        layout.addWidget(hinweis)

        # Nur wenn die Anwendung aus dem Quellordner läuft und noch nicht
        # eingerichtet ist: Das ist der Fall bei „uv run zeiterfassung“.
        karte_installation = self._karte_installation()
        if karte_installation is not None:
            layout.addWidget(karte_installation)

        layout.addWidget(self._karte_arbeitszeit())
        layout.addWidget(self._karte_uebliche_zeiten())
        layout.addWidget(self._karte_betrieb())
        layout.addStretch()

        knoepfe = QDialogButtonBox()
        self.knopf_spaeter = knoepfe.addButton(
            "Später", QDialogButtonBox.ButtonRole.RejectRole
        )
        self.knopf_spaeter.setToolTip("Nichts einrichten — die Anwendung läuft trotzdem.")
        self.knopf_einrichten = knoepfe.addButton(
            "Einrichten", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.knopf_einrichten.setDefault(True)

        knoepfe.rejected.connect(self.reject)
        knoepfe.accepted.connect(self._richte_ein)
        layout.addWidget(knoepfe)

    def _karte_installation(self) -> QFrame | None:
        """Der Hinweis, die Anwendung als Kommando einzurichten.

        Erscheint nur, wenn die Anwendung direkt aus dem Quellordner läuft und noch
        nicht eingerichtet ist — also bei ``uv run zeiterfassung``. Ohne diesen
        Schritt bliebe sie auf diese eine Sitzung beschränkt, und der automatische
        Start ließe sich gar nicht einrichten: Der Anmeldung fehlt der Pfad.
        """
        from zeiterfassung.services import installation

        if installation.ist_eingerichtet() or not installation.laeuft_aus_quellordner():
            return None

        layout, karte = _karte(
            "Zuerst: die Zeiterfassung einrichten",
            "Sie läuft gerade direkt aus dem Quellordner — nur diese eine Sitzung "
            "lang. Eingerichtet lässt sie sich von überall starten, und erst dann "
            "ist der automatische Start möglich. Dabei wird sie auch in die Suche "
            "des Systems eingetragen, sodass sie sich über Spotlight, das Startmenü "
            "oder die Anwendungsübersicht finden lässt. Das dauert ein paar "
            "Sekunden; danach startet die Anwendung einmal neu.",
            self,
        )

        zeile = QHBoxLayout()
        self.knopf_installieren = QPushButton("Jetzt einrichten")
        self.knopf_installieren.setDefault(True)
        self.knopf_installieren.clicked.connect(self._installiere)
        zeile.addWidget(self.knopf_installieren)

        self.knopf_ueberspringen = QPushButton("Überspringen")
        self.knopf_ueberspringen.setToolTip(
            "Die Anwendung läuft dann nur, solange sie aus dem Quellordner "
            "gestartet wird."
        )
        self.knopf_ueberspringen.clicked.connect(self._installation_ueberspringen)
        zeile.addWidget(self.knopf_ueberspringen)
        zeile.addStretch()
        layout.addLayout(zeile)

        self.anzeige_installation = QLabel()
        self.anzeige_installation.setWordWrap(True)
        layout.addWidget(self.anzeige_installation)

        return karte

    def _installation_ueberspringen(self) -> None:
        """Blendet den Installationshinweis aus."""
        if self.knopf_installieren.parent() is not None:
            self.knopf_installieren.parent().setVisible(False)
        self.knopf_installieren.setEnabled(False)

    def _installiere(self) -> None:
        """Richtet die Anwendung ein und startet die eingerichtete Fassung.

        Danach beendet sich dieser Prozess: Zwei Instanzen würden sich um dieselbe
        Datenbank streiten, und die Sperre ließe ohnehin nur eine zu.
        """
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.services import installation

        self.knopf_installieren.setEnabled(False)
        self.knopf_ueberspringen.setEnabled(False)
        self.anzeige_installation.setText("Wird eingerichtet …")
        QApplication.processEvents()

        meldung = installation.installiere()
        if meldung is not None:
            self.anzeige_installation.setText(f'<span style="color:#EF4444">{meldung}</span>')
            self.anzeige_installation.setTextFormat(Qt.TextFormat.RichText)
            self.knopf_installieren.setEnabled(True)
            self.knopf_ueberspringen.setEnabled(True)
            return

        self.anzeige_installation.setText("Wird in die Suche des Systems eingetragen …")
        QApplication.processEvents()

        # Erst jetzt, nicht vorher: Der Eintrag zeigt auf das Kommando, und das gibt
        # es erst seit dem Schritt darüber. Scheitert er, ist die Anwendung trotzdem
        # eingerichtet — das wird gesagt, aber die Einrichtung läuft weiter.
        verknuepfung = installation.richte_verknuepfung_ein()

        fehler = installation.starte_eingerichtete()
        if fehler is not None:
            self.anzeige_installation.setText(f'<span style="color:#EF4444">{fehler}</span>')
            self.anzeige_installation.setTextFormat(Qt.TextFormat.RichText)
            self.knopf_installieren.setEnabled(True)
            self.knopf_ueberspringen.setEnabled(True)
            return

        # Die eingerichtete Fassung übernimmt; sie zeigt die Einrichtung erneut,
        # weil noch nichts gespeichert wurde.
        self.anzeige_installation.setText("Eingerichtet — die Anwendung startet neu …")
        QApplication.processEvents()
        QApplication.instance().quit()

    def _karte_arbeitszeit(self) -> QFrame:
        layout, karte = _karte(
            "Wie viel arbeitest du, und an welchen Tagen?",
            "Daraus errechnet sich das Tagessoll. Es ist die Grundlage für den "
            "Vergleich von geleisteter und geplanter Zeit.",
            self,
        )

        zeile = QHBoxLayout()
        self.feld_wochenarbeitszeit = DauerEingabe(2400)
        self.feld_wochenarbeitszeit.setToolTip(
            "Etwa 40:00 für eine Vollzeitstelle, 30:00 für 30 Stunden."
        )
        self.feld_wochenarbeitszeit.wert_geaendert.connect(self._verteile)
        self.feld_wochenarbeitszeit.editingFinished.connect(self._verteile)
        zeile.addWidget(QLabel("Wochenarbeitszeit"))
        zeile.addWidget(self.feld_wochenarbeitszeit)

        zeile.addSpacing(20)
        zeile.addWidget(QLabel("Bundesland"))
        self.auswahl_bundesland = QComboBox()
        for kuerzel, name in BUNDESLAENDER.items():
            self.auswahl_bundesland.addItem(name, kuerzel)
        self.auswahl_bundesland.setToolTip(
            "Bestimmt, welche Feiertage gelten. An Feiertagen sinkt das Soll auf null."
        )
        zeile.addWidget(self.auswahl_bundesland)
        zeile.addStretch()
        layout.addLayout(zeile)

        # Arbeitstage: ein Kästchen je Wochentag mit der zugehörigen Sollzeit.
        tage = QHBoxLayout()
        for index, name in enumerate(WOCHENTAGE_KURZ):
            spalte = QVBoxLayout()
            schalter = QCheckBox(name)
            schalter.setChecked(index < 5)
            schalter.toggled.connect(self._verteile)
            spalte.addWidget(schalter)

            feld = DauerEingabe(480 if index < 5 else 0)
            feld.wert_geaendert.connect(self._aktualisiere_summe)
            feld.setFixedWidth(72)
            spalte.addWidget(feld)

            self._taegliche_felder[index] = feld
            tage.addLayout(spalte)
            setattr(self, f"_schalter_{index}", schalter)
        tage.addStretch()
        layout.addLayout(tage)

        self.anzeige_summe = QLabel()
        self.anzeige_summe.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.anzeige_summe)

        return karte

    def _karte_uebliche_zeiten(self) -> QFrame:
        layout, karte = _karte(
            "In welchem Rahmen arbeitest du üblicherweise?",
            "Ein neuer Zeiteintrag beginnt mit dieser Startzeit — im häufigsten Fall "
            "ist dann nur noch das Ende anzupassen.",
            self,
        )

        zeile = QHBoxLayout()
        self.feld_uebliche_start = ZeitEingabe(7 * 60)
        self.feld_uebliche_ende = ZeitEingabe(18 * 60, erlaubt_24_uhr=True)
        zeile.addWidget(QLabel("von"))
        zeile.addWidget(self.feld_uebliche_start)
        zeile.addWidget(QLabel("bis"))
        zeile.addWidget(self.feld_uebliche_ende)
        zeile.addStretch()
        layout.addLayout(zeile)

        return karte

    def _karte_betrieb(self) -> QFrame:
        layout, karte = _karte(
            "Wie soll die Anwendung im Betrieb erreichbar sein?",
            "Sie läuft im Hintergrund weiter, wenn du das Fenster schließt — "
            "erreichbar bleibt sie über das Symbol im Infobereich oder über ein "
            "Tastenkürzel.",
            self,
        )

        # -- Autostart
        try:
            from zeiterfassung.system.autostart import backend

            beschreibung = backend().beschreibung
        except Exception:  # noqa: BLE001 — auf unbekannten Systemen still bleiben
            beschreibung = ""

        self.schalter_autostart = QCheckBox("Beim Anmelden automatisch starten")
        self.schalter_autostart.setChecked(bool(beschreibung))
        self.schalter_autostart.setEnabled(bool(beschreibung))
        self.schalter_autostart.setToolTip(
            f"Wird als {beschreibung} eingerichtet." if beschreibung else
            "Auf diesem System nicht möglich."
        )
        layout.addWidget(self.schalter_autostart)

        # -- Hotkey
        zeile = QHBoxLayout()
        self.feld_hotkey = QKeySequenceEdit(QKeySequence("Ctrl+Alt+T"))
        self.feld_hotkey.setClearButtonEnabled(True)
        self.feld_hotkey.setToolTip(
            "Gilt systemweit und holt die Zeiterfassung nach vorn. Leer lassen, "
            "wenn keines gewünscht ist."
        )
        zeile.addWidget(self.feld_hotkey, 1)
        layout.addLayout(zeile)

        self.anzeige_hotkey = QLabel()
        self.anzeige_hotkey.setWordWrap(True)
        layout.addWidget(self.anzeige_hotkey)

        # -- Datenordner
        ordner_zeile = QHBoxLayout()
        self.anzeige_ordner = QLabel(str(self._datenordner))
        self.anzeige_ordner.setWordWrap(True)
        self.anzeige_ordner.setToolTip(
            f"Der übliche Ort für Anwendungsdaten auf {beschreibe_plattform()}."
        )
        ordner_zeile.addWidget(self.anzeige_ordner, 1)

        knopf = QPushButton("Ordner ändern …")
        knopf.clicked.connect(self._waehle_ordner)
        ordner_zeile.addWidget(knopf)
        layout.addLayout(ordner_zeile)

        return karte

    # -- Werte ----------------------------------------------------------------

    def _lade_vorhandene_werte(self) -> None:
        """Übernimmt, was schon eingestellt ist — beim ersten Start die Vorgaben."""
        from zeiterfassung.services import einstellungen

        arbeitszeit = self.kontext.arbeitszeit
        self.feld_wochenarbeitszeit.setze_minuten(arbeitszeit.wochenarbeitszeit_min)

        for index, feld in enumerate(arbeitszeit.wochentag_soll):
            feld_widget = self._taegliche_felder[index]
            feld_widget.setze_minuten(feld)
            schalter = getattr(self, f"_schalter_{index}")
            schalter.blockSignals(True)
            schalter.setChecked(feld > 0)
            schalter.blockSignals(False)

        stelle = self.auswahl_bundesland.findData(arbeitszeit.bundesland)
        if stelle >= 0:
            self.auswahl_bundesland.setCurrentIndex(stelle)

        start, ende = einstellungen.lade_uebliche_zeiten(self.kontext.conn)
        self.feld_uebliche_start.setze_minuten(start)
        self.feld_uebliche_ende.setze_minuten(ende)

        sequenz = einstellungen.lade_globalen_hotkey(self.kontext.conn)
        self.feld_hotkey.setKeySequence(QKeySequence(sequenz or "Ctrl+Alt+T"))

        self._aktualisiere_summe()

    def _verteile(self) -> None:
        """Verteilt die Wochenarbeitszeit gleichmäßig auf die gewählten Tage."""
        wochenminuten = self.feld_wochenarbeitszeit.minuten()
        gewaehlt = [
            index
            for index in range(7)
            if getattr(self, f"_schalter_{index}").isChecked()
        ]
        if not gewaehlt or wochenminuten <= 0:
            self._aktualisiere_summe()
            return

        grundbetrag, rest = divmod(wochenminuten, len(gewaehlt))
        for position, index in enumerate(gewaehlt):
            self._taegliche_felder[index].setze_minuten(
                grundbetrag + (1 if position < rest else 0)
            )
        for index in range(7):
            if index not in gewaehlt:
                self._taegliche_felder[index].setze_minuten(0)

        self._aktualisiere_summe()

    def _aktualisiere_summe(self) -> None:
        summe = sum(feld.minuten() for feld in self._taegliche_felder.values())
        woche = self.feld_wochenarbeitszeit.minuten()

        if summe == woche:
            self.anzeige_summe.setText(
                f'<span style="color:#10B981">Zusammen {_stunden(summe)} — '
                "passt zur Wochenarbeitszeit.</span>"
            )
        else:
            abweichung = _stunden(abs(summe - woche))
            richtung = "über" if summe > woche else "unter"
            self.anzeige_summe.setText(
                f'<span style="color:#F59E0B">Zusammen {_stunden(summe)} — '
                f"{abweichung} {richtung} der Wochenarbeitszeit. "
                "Das ist in Ordnung, wenn es so gewollt ist.</span>"
            )

    def _waehle_ordner(self) -> None:
        gewaehlt = QFileDialog.getExistingDirectory(
            self, "Datenordner wählen", str(self._datenordner)
        )
        if gewaehlt:
            self._datenordner = Path(gewaehlt)
            self.anzeige_ordner.setText(str(self._datenordner))

    # -- Hotkey-Rückmeldung ---------------------------------------------------

    def hotkey_status(self, grund: str, meldung: str) -> None:
        """Wird gerufen, wenn der Dienst geantwortet hat."""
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

    # -- Abschluss ------------------------------------------------------------

    def _richte_ein(self) -> None:
        """Übernimmt die getroffenen Entscheidungen."""
        self._speichere_arbeitszeit()
        self._speichere_betrieb()
        self.accept()

    def done(self, ergebnis: int) -> None:
        """Hält fest, dass die Einrichtung durchlaufen wurde — egal wie sie endet.

        Auch beim Wegklicken: Wer den Dialog gesehen und geschlossen hat, soll ihn
        nicht bei jedem Start wiedersehen.

        Die Marke ist zugleich die Antwort auf die Frage, ob die Einrichtung noch
        aussteht. Beim allerersten Start fehlt sie — und nach dem Zurücksetzen
        ebenfalls, weil dabei alle Einstellungen geleert werden. Danach ist es wieder
        wie beim ersten Öffnen.
        """
        from zeiterfassung.services import einstellungen

        try:
            einstellungen.markiere_einrichtung_fertig(self.kontext.conn)
        except Exception:  # noqa: BLE001 — das Schließen darf daran nicht scheitern
            pass
        super().done(ergebnis)

    def _speichere_arbeitszeit(self) -> None:
        from zeiterfassung.services import einstellungen

        vorher = self.kontext.arbeitszeit
        arbeitszeit = Arbeitszeit(
            wochenarbeitszeit_min=self.feld_wochenarbeitszeit.minuten(),
            wochentag_soll=tuple(
                self._taegliche_felder[index].minuten() for index in range(7)
            ),
            bundesland=self.auswahl_bundesland.currentData(),
            urlaubsanspruch_halbtage=vorher.urlaubsanspruch_halbtage,
            uebertrag_halbtage=vorher.uebertrag_halbtage,
            ueberstunden_start_min=vorher.ueberstunden_start_min,
            krankheit_setzt_soll_auf_null=vorher.krankheit_setzt_soll_auf_null,
        )
        self.kontext.arbeitszeit_geaendert(arbeitszeit)

        einstellungen.speichere_uebliche_zeiten(
            self.kontext.conn,
            self.feld_uebliche_start.minuten(),
            self.feld_uebliche_ende.minuten(),
        )

    def _speichere_betrieb(self) -> None:
        from zeiterfassung.services import einstellungen

        # -- Autostart
        if self.schalter_autostart.isEnabled():
            try:
                from zeiterfassung.system.autostart import backend, ermittle_programm

                dienst = backend()
                if self.schalter_autostart.isChecked() and not dienst.ist_aktiv():
                    programm, argumente = ermittle_programm()
                    dienst.aktiviere(programm, argumente)
                    einstellungen.speichere_autostart_aktiv(self.kontext.conn, True)
                elif not self.schalter_autostart.isChecked() and dienst.ist_aktiv():
                    dienst.deaktiviere()
                    einstellungen.speichere_autostart_aktiv(self.kontext.conn, False)
            except Exception as fehler:  # noqa: BLE001 — jede Ursache soll sichtbar werden
                self.kontext.bus.status_meldung.emit(
                    f"Der automatische Start ließ sich nicht einrichten: {fehler}", 10000
                )

        # -- Hotkey
        sequenz = self.feld_hotkey.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )
        einstellungen.speichere_globalen_hotkey(self.kontext.conn, sequenz)
        self.kontext.bus.globaler_hotkey_geaendert.emit(sequenz)

        # -- Datenordner
        if self._datenordner != Path(datenverzeichnis()):
            from zeiterfassung.config import BootstrapConfig, speichern

            speichern(BootstrapConfig(datenverzeichnis=self._datenordner))
            self.kontext.bus.status_meldung.emit(
                f"Datenordner auf {self._datenordner} umgestellt — er wird beim "
                "nächsten Start verwendet.",
                8000,
            )


def _stunden(minuten: int) -> str:
    """Formatiert Minuten als Stundenangabe mit einer Nachkommastelle."""
    return f"{minuten / 60:.1f} h".replace(".", ",")
