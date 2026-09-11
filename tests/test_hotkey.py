"""Tests für die Umrechnung und Prüfung globaler Tastenkürzel.

Diese Datei startet **keine** echte Tastaturbehandlung und braucht keinen Bildschirm.
Geprüft werden die reinen Funktionen ``zu_pynput`` und ``pruefe_sequenz`` sowie
diejenigen Zustände des ``HotkeyDienstes``, die er zurückgibt, **bevor** er einen
Listener anlegt: leere Belegung, unbrauchbare Angabe und Wayland. Die beiden
Prüfungen, für die Qt gebraucht wird, laufen in einem eigenen Prozess — damit die
Qt-Anwendung der übrigen Testdateien nicht gestört wird.
"""

from __future__ import annotations

import inspect
import subprocess
import sys
from dataclasses import FrozenInstanceError

import pytest

from zeiterfassung.domain.fehler import DomaenenFehler
from zeiterfassung.services.bus import AppSignale
from zeiterfassung.system.hotkey import (
    HotkeyDienst,
    HotkeyStatus,
    _Bruecke,
    pruefe_sequenz,
    zu_pynput,
)


class TestZuPynput:
    """Qt-Schreibweise (``Ctrl+Alt+T``) in die von pynput (``<ctrl>+<alt>+t``)."""

    @pytest.mark.parametrize(
        ("sequenz", "erwartet"),
        [
            ("Ctrl+Alt+T", "<ctrl>+<alt>+t"),
            ("Ctrl+Shift+F5", "<ctrl>+<shift>+<f5>"),
            ("Ctrl+N", "<ctrl>+n"),
            ("Ctrl+1", "<ctrl>+1"),
            ("Ctrl+Alt+Shift+7", "<ctrl>+<alt>+<shift>+7"),
            ("Ctrl+F12", "<ctrl>+<f12>"),
            ("Ctrl+Alt+Delete", "<ctrl>+<alt>+<delete>"),
            ("Ctrl+Space", "<ctrl>+<space>"),
            ("Ctrl+Left", "<ctrl>+<left>"),
            ("Ctrl+Up", "<ctrl>+<up>"),
            ("Ctrl+Home", "<ctrl>+<home>"),
            ("Ctrl+Backspace", "<ctrl>+<backspace>"),
            ("Ctrl+PageDown", "<ctrl>+<page_down>"),
            ("Alt+Tab", "<alt>+<tab>"),
            ("Ctrl+Return", "<ctrl>+<enter>"),
            ("Meta+K", "<cmd>+k"),
            ("Ctrl+Q", "<ctrl>+q"),
            ("", ""),
        ],
    )
    def test_umrechnung(self, sequenz: str, erwartet: str):
        assert zu_pynput(sequenz) == erwartet

    def test_schreibweise_ist_egal(self):
        assert zu_pynput("ctrl+alt+t") == "<ctrl>+<alt>+t"
        assert zu_pynput("CTRL+T") == "<ctrl>+t"

    def test_leerzeichen_werden_verziehen(self):
        """Qt liefert keine Leerzeichen, aber von Hand eingetippt kommen sie vor."""
        assert zu_pynput("Ctrl + Alt + T") == "<ctrl>+<alt>+t"

    def test_einzelne_buchstabe_ohne_modifikator(self):
        assert zu_pynput("T") == "t"

    def test_nur_modifikatoren(self):
        assert zu_pynput("Ctrl+Alt") == "<ctrl>+<alt>"

    def test_unbekannte_taste_wirft(self):
        """Eine Ausnahme statt einer stillen Leerzeichenkette.

        ``""`` bedeutet „keine Belegung". Müsste eine unbekannte Taste ebenfalls
        ``""`` ergeben, wären beide Fälle nicht mehr zu unterscheiden — der
        Aufrufer würde ein unbrauchbares Kürzel als „nicht belegt" deuten.
        """
        with pytest.raises(DomaenenFehler) as fehler:
            zu_pynput("Ctrl+Blafasel")
        assert "Blafasel" in str(fehler.value)

    def test_unbekannte_taste_ohne_modifikator_wirft(self):
        with pytest.raises(DomaenenFehler):
            zu_pynput("Blafasel")

    def test_leeres_element_wirft(self):
        with pytest.raises(DomaenenFehler):
            zu_pynput("Ctrl++")
        with pytest.raises(DomaenenFehler):
            zu_pynput("Ctrl+")

    def test_mehrere_buchstaben_als_ein_token_wirft(self):
        with pytest.raises(DomaenenFehler):
            zu_pynput("Ctrl+AltGr")

    def test_ergebnis_ist_kleingeschrieben(self):
        assert zu_pynput("Ctrl+F5") == zu_pynput("Ctrl+f5")


class TestPruefeSequenz:
    """``None`` heißt „in Ordnung", sonst kommt ein deutscher Hinweistext zurück."""

    @pytest.mark.parametrize(
        "sequenz",
        ["Ctrl+Alt+T", "Ctrl+Shift+F5", "Ctrl+N", "Ctrl+1", "Alt+Space", "Meta+K"],
    )
    def test_brauchbare_angaben_werden_angenommen(self, sequenz: str):
        assert pruefe_sequenz(sequenz) is None

    @pytest.mark.parametrize("sequenz", ["", "   ", "\t"])
    def test_leere_angabe_wird_abgelehnt(self, sequenz: str):
        """Der Aufrufer behandelt ``""`` vorher als „Belegung löschen"."""
        assert pruefe_sequenz(sequenz) is not None

    def test_unbekannte_taste_wird_abgelehnt(self):
        meldung = pruefe_sequenz("Ctrl+Blafasel")
        assert meldung is not None
        assert "Blafasel" in meldung

    def test_kombination_ohne_zusatztaste_wird_abgelehnt(self):
        """Ein globales ``T`` würde jedes Tippen in jedem Programm abfangen."""
        assert pruefe_sequenz("T") is not None
        assert pruefe_sequenz("5") is not None

    def test_nur_zusatztasten_werden_abgelehnt(self):
        assert pruefe_sequenz("Ctrl") is not None
        assert pruefe_sequenz("Ctrl+Alt+Shift") is not None

    def test_zwei_normale_tasten_werden_abgelehnt(self):
        assert pruefe_sequenz("Ctrl+A+B") is not None

    def test_plus_als_taste_wird_abgelehnt(self):
        assert pruefe_sequenz("Ctrl++") is not None

    def test_meldungen_sind_deutsch(self):
        meldung = pruefe_sequenz("Ctrl")
        assert meldung is not None
        assert any(wort in meldung.lower() for wort in ("taste", "kombination"))


class TestStatus:
    def test_status_ist_unveraenderlich(self):
        status = HotkeyStatus(aktiv=False, meldung="Text", grund="ok")

        assert status.meldung == "Text"
        with pytest.raises(FrozenInstanceError):
            status.aktiv = True  # type: ignore[misc]

    def test_grund_ist_einer_der_vereinbarten_werte(self):
        dienst = HotkeyDienst(AppSignale())
        assert dienst.status.grund in {
            "ok",
            "kein_kuerzel",
            "wayland",
            "ungueltig",
            "fehler",
        }

    def test_kein_kuerzel_ist_ein_eigener_grund(self):
        """„Nicht belegt" ist kein Erfolg — und darf nicht als solcher erscheinen.

        Die Einstellungsseite färbt „ok" grün. Stünde dort „Kein globales
        Tastenkürzel belegt" in Grün, sähe alles in Ordnung aus, während in
        Wahrheit nichts auslöst.
        """
        dienst = HotkeyDienst(AppSignale())
        assert dienst.setze("").grund != "ok"


class TestHotkeyDienstOhneListener:
    """Nur die Wege, die **vor** dem Start des Listeners zurückkommen.

    Die übrigen Fälle starten einen echten Tastatur-Listener und werden von Hand
    geprüft — in einem Testlauf hätte das nichts zu suchen.
    """

    @pytest.fixture
    def dienst(self) -> HotkeyDienst:
        return HotkeyDienst(AppSignale())

    def test_beginnt_inaktiv(self, dienst):
        assert dienst.status.aktiv is False
        assert dienst.status.grund == "kein_kuerzel"

    def test_leere_belegung_schaltet_ab(self, dienst):
        status = dienst.setze("")

        assert status.aktiv is False
        assert status.grund == "kein_kuerzel"
        assert status.meldung
        assert dienst.status == status

    def test_unbrauchbare_angabe_wird_gemeldet(self, dienst):
        status = dienst.setze("Blafasel")

        assert status.aktiv is False
        assert status.grund == "ungueltig"
        assert status.meldung

    def test_wayland_wird_erkannt(self, dienst, monkeypatch):
        """Lieber ehrlich „geht nicht" als ein Kürzel, das nie auslöst."""
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")

        status = dienst.setze("Ctrl+Alt+T")

        assert status.aktiv is False
        assert status.grund == "wayland"
        assert "wayland" in status.meldung.lower()

    def test_leere_belegung_nach_wayland_raeumt_den_grund_weg(self, dienst, monkeypatch):
        monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
        dienst.setze("Ctrl+Alt+T")

        status = dienst.setze("")

        assert status.grund == "kein_kuerzel", (
            "der Wayland-Grund bleibt stehen, obwohl kein Kürzel mehr belegt ist"
        )

    def test_beenden_ist_ohne_listener_harmlos(self, dienst):
        dienst.beenden()
        dienst.beenden()
        assert dienst.status.aktiv is False


class TestThreadGrenze:
    """Die Brücke zwischen Listener-Thread und GUI-Thread.

    Aus dem Listener-Thread darf niemals direkt eine Qt-Methode aufgerufen werden.
    Der Aufruf muss über die Warteschlange laufen und im GUI-Thread ankommen. Der
    Nachweis läuft in einem eigenen Prozess, weil dort eine Qt-Anwendung entsteht —
    die würde die Anwendung der übrigen Testdateien stören.
    """

    def test_slot_ist_parameterlos(self):
        """Mit Argumenten müssten Typen für die Warteschlange angemeldet werden."""
        parameter = inspect.signature(_Bruecke.ausgeloest).parameters
        assert list(parameter) == ["self"]

    def test_slot_ist_bei_qt_angemeldet(self):
        """Ohne ``@Slot()`` findet ``invokeMethod`` den Namen nicht."""
        assert _Bruecke.staticMetaObject.indexOfSlot("ausgeloest()") >= 0

    def test_aufruf_aus_einem_fremden_thread_landet_im_gui_thread(self):
        skript = "\n".join(
            [
                "import threading",
                "from PySide6.QtCore import QCoreApplication, QMetaObject, Qt",
                "from zeiterfassung.services.bus import AppSignale",
                "from zeiterfassung.system.hotkey import _Bruecke",
                "app = QCoreApplication([])",
                "bus = AppSignale()",
                "bruecke = _Bruecke(bus)",
                "gesehen = []",
                "bus.heute_angefordert.connect(lambda: gesehen.append(threading.get_ident()))",
                "haupt = threading.get_ident()",
                "def im_listener_thread():",
                "    QMetaObject.invokeMethod(",
                "        bruecke, 'ausgeloest', Qt.ConnectionType.QueuedConnection)",
                "thread = threading.Thread(target=im_listener_thread)",
                "thread.start()",
                "thread.join()",
                "app.processEvents()",
                "print('GUI-THREAD' if gesehen == [haupt] else f'FALSCH {gesehen} {haupt}')",
            ]
        )
        ergebnis = subprocess.run(
            [sys.executable, "-c", skript],
            capture_output=True,
            text=True,
            check=False,
        )

        assert ergebnis.returncode == 0, ergebnis.stderr
        assert ergebnis.stdout.strip() == "GUI-THREAD"

    def test_import_startet_keine_tastaturbehandlung(self):
        """``pynput`` wird erst beim Setzen eines Kürzels geladen, nicht beim Import."""
        ergebnis = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys, zeiterfassung.system.hotkey;"
                " print('pynput' in sys.modules)",
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        assert ergebnis.returncode == 0, ergebnis.stderr
        assert ergebnis.stdout.strip() == "False"


class TestProtokoll:
    """Der Erfolg wird protokolliert, nicht nur der Fehler.

    Beim gemeldeten Fehler „das Kürzel löst nicht aus" war aus dem Protokoll
    nicht zu ersehen, ob die Anmeldung überhaupt versucht wurde. Eine Zeile beim
    Erfolg macht den Unterschied zwischen „scheiterte" und „fand nie statt".
    """

    def test_ein_gesetztes_kuerzel_wird_protokolliert(self, caplog, monkeypatch):
        from zeiterfassung.system import hotkey as modul

        class ScheinBackend:
            def starte(self, sequenz, ausgeloest):
                return None

            def stoppe(self):
                pass

        monkeypatch.setattr(modul, "backend_fuer", lambda *a, **k: ScheinBackend())
        dienst = HotkeyDienst(AppSignale())
        with caplog.at_level("INFO"):
            status = dienst.setze("Ctrl+Alt+T")

        assert status.aktiv is True
        assert any("Ctrl+Alt+T" in satz.message for satz in caplog.records), (
            "das gesetzte Kürzel steht nicht im Protokoll"
        )


class TestAusloesung:
    """Jedes Auslösen wird protokolliert — nicht nur das Setzen.

    Beim gemeldeten Fehler „das Kürzel löst nicht aus" gibt es zwei sehr
    verschiedene Ursachen: Es ist gar keines gesetzt, oder es ist eines gesetzt
    und kommt nicht an. Aus dem Protokoll war das nicht zu unterscheiden, und
    damit war jede weitere Suche ein Raten.
    """

    def test_ausloesen_wird_protokolliert(self, caplog):
        dienst = HotkeyDienst(AppSignale())
        dienst._backend = object()  # nur die Herkunft der Meldung

        with caplog.at_level("INFO"):
            dienst._aus_dem_listener()

        assert any("ausgelöst" in satz.message.lower() for satz in caplog.records), (
            "das Auslösen steht nicht im Protokoll"
        )


class TestAnzeigeDerKombination:
    """Die Statuszeile zeigt die Taste, die der Nutzer gedrückt hat.

    Gemeldet war: „warum wird hier aus cmd + x dann ctrl + x?" Im Feld stand ⌘X,
    darunter „Globales Tastenkürzel: Ctrl+X".

    Beides ist dieselbe Kombination — ``PortableText`` schreibt die Befehlstaste
    auf macOS als ``Ctrl``. Gespeichert wird bewusst in dieser Form: Sie ist
    plattformunabhängig und bleibt lesbar, wenn die Daten woandershin wandern.
    **Angezeigt** gehört aber die Schreibweise des Systems, sonst liest man eine
    andere Taste als die eingestellte — und sucht den Fehler beim Dienst.
    """

    def test_die_meldung_nennt_die_taste_des_systems(self):
        from PySide6.QtGui import QKeySequence

        from zeiterfassung.system import hotkey as modul

        class ScheinBackend:
            def starte(self, sequenz, ausgeloest):
                return None

            def stoppe(self):
                pass

        dienst = HotkeyDienst(AppSignale())
        alt = modul.backend_fuer
        modul.backend_fuer = lambda *a, **k: ScheinBackend()
        try:
            status = dienst.setze("Ctrl+X")
        finally:
            modul.backend_fuer = alt

        erwartet = QKeySequence("Ctrl+X").toString(
            QKeySequence.SequenceFormat.NativeText
        )
        assert erwartet in status.meldung, (
            f"die Meldung zeigt {status.meldung!r} statt der Taste des Systems "
            f"({erwartet!r})"
        )


class TestAussetzen:
    """Das Kürzel vorübergehend außer Betrieb nehmen.

    Gemeldet war: Wer in den Einstellungen ein neues Kürzel aufnehmen will und
    dabei dieselbe Kombination drückt, die gerade gilt, **löst sie aus** — das
    Fenster kommt nach vorn und springt auf „Heute", mitten in der Aufnahme.

    Ausgesetzt heißt: nicht abgemeldet für immer, sondern nur so lange, wie
    jemand eine Kombination aufnimmt. Danach gilt sie wieder.
    """

    @pytest.fixture
    def backend(self, monkeypatch):
        from zeiterfassung.system import hotkey as modul

        class ScheinBackend:
            def __init__(self):
                self.gestartet = []
                self.gestoppt = 0

            def starte(self, sequenz, ausgeloest):
                self.gestartet.append(sequenz)
                return None

            def stoppe(self):
                self.gestoppt += 1

        schein = ScheinBackend()
        monkeypatch.setattr(modul, "backend_fuer", lambda *a, **k: schein)
        return schein

    def test_aussetzen_nimmt_das_kuerzel_ausser_betrieb(self, backend):
        dienst = HotkeyDienst(AppSignale())
        dienst.setze("Ctrl+Alt+T")
        assert len(backend.gestartet) == 1

        dienst.aussetzen(True)

        assert backend.gestoppt == 1, "das Kürzel ist nicht außer Betrieb gegangen"
        assert dienst.status.aktiv is True, (
            "der Status darf sich nicht ändern — die Einstellung gilt weiter"
        )

    def test_nach_dem_aussetzen_gilt_es_wieder(self, backend):
        dienst = HotkeyDienst(AppSignale())
        dienst.setze("Ctrl+Alt+T")

        dienst.aussetzen(True)
        dienst.aussetzen(False)

        assert backend.gestartet == ["Ctrl+Alt+T", "Ctrl+Alt+T"], (
            "dieselbe Kombination muss danach wieder angemeldet sein"
        )

    def test_ohne_kuerzel_ist_das_aussetzen_harmlos(self, backend):
        dienst = HotkeyDienst(AppSignale())

        dienst.aussetzen(True)
        dienst.aussetzen(False)

        assert backend.gestartet == []
        assert dienst.status.grund == "kein_kuerzel"
