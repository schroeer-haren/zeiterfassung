"""Tests für die Tastenkürzel im Hauptfenster.

Der Reiter „Tastenkürzel" nennt neunzehn Kombinationen. Eine Liste, die nichts
auslöst, ist eine Behauptung ohne Deckung — genau das war der Fall: Die Aktionen
wurden angelegt, aber ihre Kürzel erst im Empfänger des Signals
``tastenkuerzel_geaendert`` gesetzt. Das Signal entsteht nur beim Speichern im
Reiter, beim Start lief es nie. Bis jemand dort auf Speichern drückte, trug
deshalb keine einzige Aktion ein Kürzel.

Geprüft wird darum nicht, dass eine Liste gefüllt ist, sondern dass ein
Tastendruck ankommt: Die Taste wird gedrückt und die Wirkung festgestellt.

Die Aktionen, die einen Dialog öffnen, bekommen eine Attrappe vorangestellt —
sonst bliebe der Test im modalen Dialog stehen. Die Attrappe wird **vor** dem
Aufbau des Fensters gesetzt: Die Aktionen merken sich die gebundene Methode beim
Anlegen, ein Austausch danach käme zu spät.

Der echte Datenordner bleibt unberührt: Datenbank, Sicherungen und der
Excel-Export landen im Wegwerfordner von ``tmp_path``.
"""

from __future__ import annotations

import os
import warnings
from datetime import date, timedelta

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def QApplication_():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def aufzeichnung(monkeypatch):
    """Ersetzt die dialogöffnenden Aktionen durch Mitschreiber.

    Sie merken sich nur, dass sie gerufen wurden — geprüft wird damit, dass das
    Kürzel bis zur Aktion durchkommt, ohne dass ein Fenster aufgehen muss.
    """
    gerufen: list[str] = []

    def merker(name: str):
        def methode(self) -> None:  # noqa: ARG001 — Qt übergibt das Widget
            gerufen.append(name)

        return methode

    from zeiterfassung.ui.projekt_ansicht import ProjektAnsicht
    from zeiterfassung.ui.tag_ansicht import TagAnsicht

    monkeypatch.setattr(TagAnsicht, "neuer_eintrag", merker("eintrag.neu"))
    monkeypatch.setattr(ProjektAnsicht, "neues_projekt", merker("projekt.neu"))
    return gerufen


@pytest.fixture
def kontext(tmp_path, QApplication_):  # noqa: ARG001 — erzwingt die Anwendung
    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    conn.close()


@pytest.fixture
def fenster(kontext, tmp_path, monkeypatch, QApplication_, aufzeichnung):  # noqa: ARG001
    """Ein Hauptfenster, wie ``app.main`` es baut — ohne weiteres Zutun.

    Die Sicherung wird in den Wegwerfordner umgeleitet: Ohne das schriebe
    ``Ctrl+S`` in den echten Datenordner.
    """
    from zeiterfassung.services import backup
    from zeiterfassung.ui.hauptfenster import Hauptfenster

    monkeypatch.setattr(backup, "backup_verzeichnis", lambda: tmp_path / "sicherungen")

    gebaut = Hauptfenster(kontext)
    gebaut.show()
    _fordere_aktivierung(gebaut)
    yield gebaut
    gebaut.close()


def _fordere_aktivierung(fenster) -> None:
    """Macht das Fenster zum aktiven — ohne die Ereignisschlange zu bemühen.

    Ein Kürzel mit Fensterbezug greift nur, wenn sein Fenster das aktive ist.
    Im Offscreen-Betrieb genügt ``show()`` dafür nicht: Die Aktivierung fällt
    erst beim Abarbeiten der Ereignisschlange an, und dorthin darf dieser Test
    nicht gehen (siehe ``druecke``). Auch ``requestActivate`` und
    ``activateWindow`` bleiben dort wirkungslos — die Offscreen-Plattform kennt
    keine Fensteraktivierung, sie wird allein aus der Ereignisschlange gesetzt.

    ``setActiveWindow`` ist von Qt als veraltet gekennzeichnet und bleibt doch
    der einzige Weg dorthin. Die Warnung wird nur an dieser Stelle unterdrückt,
    damit sie nicht jeden Testlauf füllt.
    """
    from PySide6.QtWidgets import QApplication

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        QApplication.instance().setActiveWindow(fenster)


def druecke(fenster, sequenz: str) -> None:
    """Drückt ein Kürzel so, wie es die Tastatur liefert.

    **Ohne ``processEvents`` — und das ist Absicht.** Der Tastendruck wird
    unmittelbar zugestellt und löst das Kürzel im selben Aufruf aus. Die
    Ereignisschlange abzuarbeiten wäre hier gefährlich: ``test_start`` führt das
    echte ``main()`` aus und lässt dessen Fenster mit ihren Zeitgebern stehen.
    Ein ``processEvents`` holt die abgelaufenen nach — darunter den, der beim
    ersten Start die Einrichtung öffnet. Der Dialog läuft in einer eigenen
    Ereignisschleife, und der Testlauf stünde für immer. (Genau das ist beim
    ersten Entwurf dieser Datei passiert.)

    Das Kürzel greift dabei, weil das Fenster aktiv ist — dafür sorgt
    ``_fordere_aktivierung``.
    """
    from PySide6.QtGui import QKeySequence
    from PySide6.QtTest import QTest

    QTest.keySequence(fenster, QKeySequence(sequenz))


def lege_eintrag_an(kontext, fenster):
    """Legt einen Eintrag am angezeigten Tag an und wählt ihn in der Tabelle aus.

    Ohne Auswahl enden „Bearbeiten" und „Löschen" sofort wieder — der Test käme
    dann gar nicht bis zum Empfänger des Kürzels und bewiese nichts.
    """
    from zeiterfassung.db import repo_eintraege, repo_projekte
    from zeiterfassung.domain.modelle import Projekt, Zeiteintrag

    projekt = repo_projekte.anlegen(kontext.conn, Projekt(name="Prüfprojekt"))
    eintrag = repo_eintraege.anlegen(
        kontext.conn,
        Zeiteintrag(
            datum=fenster.tag_ansicht.aktueller_tag(),
            start_min=8 * 60,
            ende_min=10 * 60,
            projekt_id=projekt.id,
        ),
    )
    fenster.tag_ansicht.aktualisieren()
    fenster.tag_ansicht.tabelle.setCurrentCell(0, 0)
    return eintrag


class TestDerReiterUndDieWirklichkeit:
    """Jede Zeile des Reiters muss durch eine bedienbare Aktion gedeckt sein."""

    def test_jede_genannte_aktion_ist_angeschlossen(self, fenster):
        # Eine abgeschaltete Aktion ist der Hinweis auf einen fehlenden Empfänger:
        # Sie würde beim Drücken des Kürzels stumm nichts tun.
        from zeiterfassung.services.tastenkuerzel import STANDARD_KUERZEL

        ohne_empfaenger = [
            definition.kennung
            for definition in STANDARD_KUERZEL
            if not fenster.aktionen[definition.kennung].isEnabled()
        ]
        assert ohne_empfaenger == []

    def test_jede_aktion_traegt_ihr_gespeichertes_kuerzel(self, fenster, kontext):
        from zeiterfassung.services.tastenkuerzel import (
            STANDARD_KUERZEL,
            lade_kuerzel,
        )

        gespeichert = lade_kuerzel(kontext.conn)
        abweichend = {
            definition.kennung: (
                fenster.aktionen[definition.kennung].shortcut().toString(),
                gespeichert[definition.kennung],
            )
            for definition in STANDARD_KUERZEL
            if fenster.aktionen[definition.kennung].shortcut().toString()
            != gespeichert[definition.kennung]
        }
        assert abweichend == {}

    def test_die_aktionen_haengen_am_fenster(self, fenster):
        # Nur am Fenster greift ein Kürzel auch dann, wenn der Fokus in einer
        # Tabelle liegt — an einem Feld registriert löste es nur dort aus.
        from zeiterfassung.services.tastenkuerzel import STANDARD_KUERZEL

        am_fenster = set(fenster.actions())
        fehlend = [
            definition.kennung
            for definition in STANDARD_KUERZEL
            if fenster.aktionen[definition.kennung] not in am_fenster
        ]
        assert fehlend == []


class TestTastendruckKommtAn:
    """Der Kern: Drücken und die Wirkung feststellen."""

    @pytest.mark.parametrize(
        ("sequenz", "reiter", "vorher"),
        [
            ("Ctrl+1", 0, 6),
            ("Ctrl+2", 1, 6),
            ("Ctrl+3", 2, 6),
            ("Ctrl+4", 3, 6),
            ("Ctrl+5", 4, 6),
            ("Ctrl+6", 5, 6),
            ("Ctrl+Shift+K", 6, 0),
        ],
    )
    def test_ansichtskuerzel_wechselt_den_reiter(self, fenster, sequenz, reiter, vorher):
        # „Vorher" ist bewusst ein anderer Reiter als das Ziel: Sonst bestünde der
        # Test auch dann, wenn überhaupt kein Kürzel auslöst.
        fenster.reiter.setCurrentIndex(vorher)

        druecke(fenster, sequenz)

        assert fenster.reiter.currentIndex() == reiter

    def test_tag_zurueck_und_vor(self, fenster):
        heute = fenster.tag_ansicht.aktueller_tag()

        druecke(fenster, "Ctrl+Right")
        assert fenster.tag_ansicht.aktueller_tag() == heute + timedelta(days=1)

        druecke(fenster, "Ctrl+Left")
        assert fenster.tag_ansicht.aktueller_tag() == heute

    def test_woche_zurueck_und_vor(self, fenster):
        # Der Zeitraum steht als Überschrift über der Wochenliste — er ist das,
        # was der Nutzer beim Blättern sieht.
        fenster.woche_ansicht.zeige_heute()
        anzeige = fenster.woche_ansicht.anzeige_zeitraum.text()

        druecke(fenster, "Ctrl+Down")
        eine_woche_spaeter = fenster.woche_ansicht.anzeige_zeitraum.text()
        assert eine_woche_spaeter != anzeige
        assert fenster.reiter.currentIndex() == 1

        druecke(fenster, "Ctrl+Up")
        assert fenster.woche_ansicht.anzeige_zeitraum.text() == anzeige

    def test_navigation_wechselt_die_ansicht(self, fenster):
        # Ein Kürzel soll vorhersehbar wirken: „Tag zurück" zeigt den Tag.
        fenster.reiter.setCurrentIndex(3)

        druecke(fenster, "Ctrl+Right")

        assert fenster.reiter.currentIndex() == 0

    def test_tag_heute_springt_zurueck(self, fenster):
        fenster.tag_ansicht.verschiebe_tag(-5)

        druecke(fenster, "Ctrl+T")

        assert fenster.tag_ansicht.aktueller_tag() == date.today()
        assert fenster.reiter.currentIndex() == 0

    def test_neuer_eintrag(self, fenster, aufzeichnung):
        druecke(fenster, "Ctrl+N")
        assert aufzeichnung == ["eintrag.neu"]

    def test_neues_projekt(self, fenster, aufzeichnung):
        druecke(fenster, "Ctrl+Shift+N")
        assert aufzeichnung == ["projekt.neu"]

    def test_bearbeiten_und_loeschen_ohne_auswahl_tun_nichts(self, fenster):
        # Ohne Auswahl in der Tabelle enden beide sofort — ein Kürzel, das hier
        # einen Dialog öffnete, wäre falsch.
        druecke(fenster, "Ctrl+E")
        druecke(fenster, "Ctrl+Backspace")

    def test_bearbeiten_oeffnet_den_dialog(self, fenster, kontext, monkeypatch):
        from zeiterfassung.ui import tag_ansicht

        aufgerufen = []

        class Dialogattrappe:
            def __init__(self, *args, **kwargs):  # noqa: ARG002
                aufgerufen.append(True)

            def exec(self):
                return 0

        monkeypatch.setattr(tag_ansicht, "EintragDialog", Dialogattrappe)
        lege_eintrag_an(kontext, fenster)

        druecke(fenster, "Ctrl+E")

        assert aufgerufen == [True], "Das Kürzel kam nicht beim Bearbeiten an"

    def test_loeschen_entfernt_den_eintrag(self, fenster, kontext, monkeypatch):
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.db import repo_eintraege
        from zeiterfassung.ui import tag_ansicht

        class Antwort:
            """Nimmt die Rückfrage an, ohne einen Dialog zu zeigen."""

            StandardButton = QMessageBox.StandardButton

            @staticmethod
            def question(*_args, **_kwargs):
                return QMessageBox.StandardButton.Yes

        monkeypatch.setattr(tag_ansicht, "QMessageBox", Antwort)
        eintrag = lege_eintrag_an(kontext, fenster)

        druecke(fenster, "Ctrl+Backspace")

        assert repo_eintraege.nach_id(kontext.conn, eintrag.id) is None

    def test_sicherung_anlegen(self, fenster, tmp_path):
        druecke(fenster, "Ctrl+S")

        angelegt = list((tmp_path / "sicherungen").glob("*.db"))
        assert len(angelegt) == 1

    def test_excel_export(self, fenster, tmp_path, monkeypatch):
        from zeiterfassung.ui import statistik_ansicht

        ziel = tmp_path / "zeiten.xlsx"

        class Dateidialog:
            @staticmethod
            def getSaveFileName(*_args, **_kwargs):
                return str(ziel), "Excel-Arbeitsmappe (*.xlsx)"

        monkeypatch.setattr(statistik_ansicht, "QFileDialog", Dateidialog)

        druecke(fenster, "Ctrl+Shift+E")

        assert ziel.exists()
        assert fenster.reiter.currentIndex() == 3

    def test_beenden(self, fenster):
        from PySide6.QtWidgets import QApplication

        druecke(fenster, "Ctrl+Q")

        # Kein Ereigniszyklus, der enden könnte — beendet wird trotzdem: Die Marke
        # erlaubt das Schließen des Fensters, statt es nur in die Ablage zu legen.
        assert fenster._beenden_erlaubt is True
        assert QApplication.instance() is not None


class TestEigeneUndLeereKuerzel:
    """Die Kürzel kommen aus der Datenbank — und zwar schon beim Aufbau."""

    def _fenster_mit(self, kontext, tmp_path, monkeypatch, kennung, sequenz):
        from zeiterfassung.services import backup
        from zeiterfassung.services.tastenkuerzel import speichere_kuerzel
        from zeiterfassung.ui.hauptfenster import Hauptfenster

        speichere_kuerzel(kontext.conn, kennung, sequenz)
        monkeypatch.setattr(backup, "backup_verzeichnis", lambda: tmp_path / "sicherungen")
        gebaut = Hauptfenster(kontext)
        gebaut.show()
        _fordere_aktivierung(gebaut)
        return gebaut

    def test_eigenes_kuerzel_gilt_schon_beim_start(
        self, kontext, tmp_path, monkeypatch, QApplication_, aufzeichnung
    ):
        # Der eigentliche Fehler: Die Vorgabe griff beim Start, ein eigenes Kürzel
        # aber erst nach dem Speichern im Reiter.
        fenster = self._fenster_mit(
            kontext, tmp_path, monkeypatch, "ansicht.urlaub", "Ctrl+Shift+U"
        )

        assert fenster.aktionen["ansicht.urlaub"].shortcut().toString() == "Ctrl+Shift+U"
        assert fenster.aktionen["ansicht.statistik"].shortcut().toString() == "Ctrl+4"

        druecke(fenster, "Ctrl+Shift+U")
        assert fenster.reiter.currentIndex() == 4
        fenster.close()

    def test_ein_leeres_kuerzel_loest_nichts_aus(
        self, kontext, tmp_path, monkeypatch, QApplication_, aufzeichnung
    ):
        fenster = self._fenster_mit(
            kontext, tmp_path, monkeypatch, "ansicht.urlaub", ""
        )

        assert fenster.aktionen["ansicht.urlaub"].shortcut().isEmpty()
        # Die Aktion bleibt bedienbar — nur ohne Kürzel.
        assert fenster.aktionen["ansicht.urlaub"].isEnabled()
        fenster.close()


class TestSchliessen:
    """Das Kürzel zum Schließen legt das Fenster in den Hintergrund.

    Gewünscht war ⌘W unter macOS und Strg+W unter Windows und Linux — in Qts
    Schreibweise ist das eine Angabe: ``Ctrl+W``. Es ist bewusst **kein**
    Beenden: Die Zeiterfassung läuft den ganzen Tag mit, und wer das Fenster
    schließt, will es in der Regel nur aus dem Weg haben. Beendet wird weiterhin
    über ``Ctrl+Q`` oder das Symbol in der Ablage.
    """

    def test_das_kuerzel_ist_vorbelegt(self):
        from zeiterfassung.services.tastenkuerzel import finde_kuerzel

        definition = finde_kuerzel("datei.schliessen")
        assert definition is not None, "die Aktion fehlt in der Übersicht"
        assert definition.standard == "Ctrl+W"

    def test_es_legt_das_fenster_in_den_hintergrund(self, fenster, kontext, monkeypatch):
        monkeypatch.setattr(type(fenster), "_tray_verfuegbar", lambda self: True)
        fenster.show()
        assert fenster.isVisible()

        druecke(fenster, "Ctrl+W")

        assert not fenster.isVisible(), (
            "das Fenster ist nicht in den Hintergrund gegangen"
        )

    def test_es_beendet_die_anwendung_nicht(self, fenster, monkeypatch):
        """Im Hintergrund heißt weiterhin erreichbar — nicht weg."""
        monkeypatch.setattr(type(fenster), "_tray_verfuegbar", lambda self: True)
        fenster.show()

        druecke(fenster, "Ctrl+W")

        assert fenster._beenden_erlaubt is False
