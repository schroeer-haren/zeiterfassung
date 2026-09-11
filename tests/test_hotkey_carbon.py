"""Tests für den Tastenkürzel-Dienst über Carbon.

Der bisherige Weg hört **alle** Tastendrücke mit und sucht die eine Kombination
heraus. Dafür verlangt macOS die Freigabe für die Bedienungshilfen — und die
geht bei jedem Neubau der Anwendung verloren, weil sie an der Signatur hängt.

``RegisterEventHotKey`` meldet dagegen nur die gewünschte Kombination an. Dafür
braucht macOS **keine** Freigabe.

Geprüft wird hier die Umrechnung: Qt-Taste und -Modifikatoren in das, was
Carbon erwartet. Sie ist reine Rechnung und braucht kein macOS.
"""

from __future__ import annotations

import pytest

from zeiterfassung.system import hotkey_carbon


class TestTastencodes:
    @pytest.mark.parametrize(
        ("taste", "code"),
        [
            ("A", 0),
            ("S", 1),
            ("X", 7),
            ("T", 17),
            ("E", 14),
            ("1", 18),
            ("Leertaste", 49),
            ("Escape", 53),
            ("F1", 122),
            ("F12", 111),
        ],
    )
    def test_bekannte_tasten(self, taste, code):
        assert hotkey_carbon.tastencode(taste) == code

    def test_unbekannte_taste_ergibt_nichts(self):
        """Lieber ehrlich nichts als irgendeine Taste belegen."""
        assert hotkey_carbon.tastencode("Gibtsnicht") is None

    def test_kleinschreibung_ist_egal(self):
        assert hotkey_carbon.tastencode("a") == hotkey_carbon.tastencode("A")

    def test_pfeiltasten(self):
        assert hotkey_carbon.tastencode("Links") == 123
        assert hotkey_carbon.tastencode("Rechts") == 124
        assert hotkey_carbon.tastencode("Unten") == 125
        assert hotkey_carbon.tastencode("Oben") == 126


class TestModifikatoren:
    """Die Namensfalle zwischen Qt und macOS.

    Beide Seiten benutzen dieselben Wörter für **verschiedene** Tasten: Was Qt
    ``Ctrl`` nennt, ist auf einem Mac die Befehlstaste ⌘. Was Qt ``Meta`` nennt,
    ist dort die Steuerungstaste ⌃. Wer die Wörter wörtlich übersetzt, belegt
    eine andere Kombination als die eingestellte — und die löst dann nicht aus.
    """

    def test_in_qt_heisst_die_befehlstaste_ctrl(self):
        assert hotkey_carbon.modifikatoren(["Ctrl"]) == hotkey_carbon.TASTE_BEFEHL

    def test_in_qt_heisst_die_steuerungstaste_meta(self):
        assert hotkey_carbon.modifikatoren(["Meta"]) == hotkey_carbon.TASTE_STEUERUNG

    def test_umschalttaste(self):
        assert hotkey_carbon.modifikatoren(["Shift"]) == hotkey_carbon.TASTE_UMSCHALT

    def test_wahltaste(self):
        assert hotkey_carbon.modifikatoren(["Alt"]) == hotkey_carbon.TASTE_WAHL

    def test_die_werte_sind_die_von_carbon(self):
        """Nicht die Zahlen aus Qt — Carbon hat eigene."""
        assert (hotkey_carbon.TASTE_BEFEHL, hotkey_carbon.TASTE_UMSCHALT) == (0x0100, 0x0200)
        assert (hotkey_carbon.TASTE_WAHL, hotkey_carbon.TASTE_STEUERUNG) == (0x0800, 0x1000)

    def test_mehrere_werden_verodert(self):
        erwartet = hotkey_carbon.TASTE_BEFEHL | hotkey_carbon.TASTE_WAHL
        assert hotkey_carbon.modifikatoren(["Ctrl", "Alt"]) == erwartet

    def test_ohne_modifikatoren_null(self):
        assert hotkey_carbon.modifikatoren([]) == 0

    def test_unbekannter_modifikator_zaehlt_nicht(self):
        assert hotkey_carbon.modifikatoren(["Irgendwas"]) == 0


class TestSequenz:
    def test_eine_vollstaendige_kombination(self):
        erwartet = (17, hotkey_carbon.TASTE_BEFEHL | hotkey_carbon.TASTE_WAHL)
        assert hotkey_carbon.zu_carbon("Ctrl+Alt+T") == erwartet

    def test_modifikatoren_in_beliebiger_reihenfolge(self):
        assert hotkey_carbon.zu_carbon("Alt+Ctrl+T") == hotkey_carbon.zu_carbon("Ctrl+Alt+T")

    def test_nur_eine_taste_ohne_modifikator(self):
        """Geht auch — dann löst die Taste überall aus."""
        assert hotkey_carbon.zu_carbon("F5") == (96, 0)

    def test_eine_unbekannte_taste_ergibt_nichts(self):
        assert hotkey_carbon.zu_carbon("Meta+Gibtsnicht") is None

    def test_leere_sequenz_ergibt_nichts(self):
        assert hotkey_carbon.zu_carbon("") is None

    def test_nur_modifikatoren_ergeben_nichts(self):
        """Ohne Taste gäbe es nichts zu registrieren."""
        assert hotkey_carbon.zu_carbon("Meta") is None

    def test_geschweifte_klammern_werden_abgestreift(self):
        """Qt liefert die Sequenz je nach Quelle in zwei Schreibweisen."""
        assert hotkey_carbon.zu_carbon("<Control><Alt>T") == hotkey_carbon.zu_carbon(
            "Ctrl+Alt+T"
        )

    def test_control_und_strg_sind_dasselbe(self):
        assert hotkey_carbon.zu_carbon("Ctrl+T") == hotkey_carbon.zu_carbon("Strg+T")


class TestLadepfad:
    def test_die_bibliothek_wird_gefunden(self):
        """Die Carbon-Anbindung steckt in HIToolbox — nicht in pyobjc."""
        pfad = hotkey_carbon.BIBLIOTHEK
        assert "HIToolbox" in pfad

    def test_ohne_bibliothek_gibt_es_eine_meldung(self, monkeypatch):
        """Fehlt sie, muss die Anwendung weiterlaufen — mit klarer Meldung."""
        monkeypatch.setattr(hotkey_carbon, "lade_bibliothek", lambda: None)
        dienst = hotkey_carbon.CarbonHotkey()

        meldung = dienst.starte("Meta+Alt+T", lambda: None)

        assert meldung is not None
        assert "nicht verfügbar" in meldung or "nicht einrichten" in meldung

    def test_eine_unbekannte_kombination_gibt_eine_meldung(self):
        dienst = hotkey_carbon.CarbonHotkey()
        meldung = dienst.starte("Meta+Gibtsnicht", lambda: None)

        assert meldung is not None
        assert "nicht einrichten" in meldung


class TestBackendAuswahl:
    """Auf macOS darf nicht mehr pynput gewählt werden."""

    def test_macos_bekommt_das_carbon_backend(self):
        from zeiterfassung.system.hotkey import backend_fuer

        assert isinstance(backend_fuer("darwin"), hotkey_carbon.CarbonHotkey)

    def test_andere_systeme_bekommen_pynput(self):
        from zeiterfassung.system.hotkey import PynputHotkey, backend_fuer

        assert isinstance(backend_fuer("win32"), PynputHotkey)
        assert isinstance(backend_fuer("linux"), PynputHotkey)

    def test_unbekanntes_system_bekommt_pynput(self):
        from zeiterfassung.system.hotkey import PynputHotkey, backend_fuer

        assert isinstance(backend_fuer("irgendein-system"), PynputHotkey)


class TestDeckungDerTastentabelle:
    """Was angenommen wird, muss sich auch anmelden lassen.

    Ob ein Kürzel überhaupt zugelassen ist, entscheidet ``pruefe_sequenz`` — und
    das prüft gegen die Tastentabelle des pynput-Wegs. Kennt Carbon eine dieser
    Tasten nicht, käme ein angenommenes Kürzel bis zum Anmelden durch und würde
    dort abgelehnt. Die Meldung spräche dann von einem anderen Programm, das die
    Kombination belegt halte — eine falsche Auskunft, die in die Irre führt.

    Deshalb wird nicht die Tabelle verglichen, sondern das Verhalten: Für jede
    Taste, die durchgelassen wird, muss auch die Umrechnung gelingen.
    """

    #: Qt lässt jedes einzelne Zeichen zu; das Aufnahmefeld erzeugt sie.
    SATZZEICHEN = (".", ",", "-", "/", "=", "[", "]", ";", "'", "\\", "`")

    def _durchgelassene_tasten(self):
        from zeiterfassung.system import hotkey

        return sorted({*hotkey._TASTEN, *(z.lower() for z in self.SATZZEICHEN)})

    def test_jede_durchgelassene_taste_laesst_sich_umrechnen(self):
        from zeiterfassung.system.hotkey import pruefe_sequenz

        luecken = []
        for taste in self._durchgelassene_tasten():
            kuerzel = f"Ctrl+{taste}"
            if pruefe_sequenz(kuerzel) is not None:
                continue  # wird ohnehin abgelehnt — hier nicht interessant
            if hotkey_carbon.zu_carbon(kuerzel) is None:
                luecken.append(taste)

        assert not luecken, (
            "Diese Tasten nimmt die Oberfläche an, Carbon kennt sie aber nicht: "
            + ", ".join(luecken)
        )

    def test_die_gegenprobe_greift(self):
        """Der Test oben wäre wertlos, wenn ``pruefe_sequenz`` alles durchließe."""
        from zeiterfassung.system.hotkey import pruefe_sequenz

        assert pruefe_sequenz("Ctrl+Gibtsnicht") is not None


class TestEreignisziel:
    """An welchem Ziel das Kürzel angemeldet wird.

    **Das ist die Stelle, an der es lag.** Mit ``GetApplicationEventTarget()``
    ließ sich das Kürzel anmelden — Status 0, gültiges Handle —, und es löste
    trotzdem nie aus. Die verbreitete macOS-Bibliothek für denselben Zweck
    benutzt ``GetEventDispatcherTarget()``.

    Nachweisen lässt sich der Unterschied hier nicht: Eingespiegelte
    Tastendrücke — auch die von ``osascript`` — durchlaufen die
    Hotkey-Erkennung des Systems nicht. Nur ein echter Fingertipp zeigt es.
    Deshalb hält dieser Test die Entscheidung fest, statt sie zu belegen.
    """

    class _Funktion:
        """Ein Aufruf, an dem sich ``restype`` setzen lässt."""

        def __init__(self, wert):
            self._wert = wert
            self.gerufen = 0

        def __call__(self):
            self.gerufen += 1
            return self._wert

    def test_das_ziel_ist_der_ereignisverteiler(self):
        verteiler = self._Funktion(4711)
        anwendung = self._Funktion(4712)

        class ScheinBibliothek:
            GetEventDispatcherTarget = verteiler
            GetApplicationEventTarget = anwendung

        ziel = hotkey_carbon.ziel_ermitteln(ScheinBibliothek())

        assert ziel == 4711
        assert verteiler.gerufen == 1
        assert anwendung.gerufen == 0, (
            "GetApplicationEventTarget wird benutzt — damit löst das Kürzel nicht aus"
        )

    def test_ohne_ziel_gibt_es_keine_anmeldung(self):
        class ScheinBibliothek:
            GetEventDispatcherTarget = self._Funktion(None)

        assert hotkey_carbon.ziel_ermitteln(ScheinBibliothek()) is None
