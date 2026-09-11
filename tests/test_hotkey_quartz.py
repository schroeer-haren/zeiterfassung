"""Tests für das macOS-Backend des globalen Tastenkürzels.

**Warum es dieses Backend überhaupt gibt:** ``pynput`` richtet auf macOS einen
Beobachter ein, der die Modifikatortasten als eigene Ereignisse erwartet. Die kommen
dort aber nicht an — gemessen mit einem Beobachter, der jede Taste protokolliert,
erscheint bei Command+Option+T lediglich das Zeichen ``†`` und zweimal ein leerer
Tastencode. Die Kombination ist damit grundsätzlich nicht erkennbar, und das Kürzel
löst still nie aus.

Ein direkter Ereignis-Beobachter über ``Quartz`` liest dagegen die Modifikatortasten
aus den Ereignismerkmalen und erkennt dieselbe Kombination zuverlässig. Diese Tests
prüfen die Umrechnung, die dafür nötig ist.
"""

from __future__ import annotations

import sys

import pytest

from zeiterfassung.system.hotkey import (
    QUARTZ_ALT,
    QUARTZ_CMD,
    QUARTZ_CTRL,
    QUARTZ_SHIFT,
    QuartzHotkey,
    backend_fuer,
    zu_quartz,
)

#: Das Backend wird nur auf macOS gewählt; die Umrechnung selbst ist überall prüfbar.
braucht_macos = pytest.mark.skipif(sys.platform != "darwin", reason="nur macOS")


class TestUmrechnung:
    def test_buchstaste_mit_zwei_modifikatoren(self):
        ergebnis = zu_quartz("Ctrl+Alt+T")
        assert ergebnis is not None
        keycode, flags = ergebnis
        # 17 ist der Tastencode der Taste T auf einem Mac.
        assert keycode == 17
        # In Qt bedeutet „Ctrl" auf macOS die Befehlstaste.
        assert flags & QUARTZ_CMD
        assert flags & QUARTZ_ALT

    def test_befehlstaste_allein(self):
        keycode, flags = zu_quartz("Ctrl+N")
        assert keycode == 45  # N
        assert flags == QUARTZ_CMD

    def test_umschalttaste(self):
        _, flags = zu_quartz("Ctrl+Shift+K")
        assert flags & QUARTZ_CMD
        assert flags & QUARTZ_SHIFT

    def test_steuerungstaste_ist_meta(self):
        # Qt nennt die echte Control-Taste „Meta"; auf macOS ist das ^.
        _, flags = zu_quartz("Meta+N")
        assert flags & QUARTZ_CTRL
        assert not flags & QUARTZ_CMD

    @pytest.mark.parametrize(
        ("sequenz", "keycode"),
        [
            ("Ctrl+A", 0),
            ("Ctrl+S", 1),
            ("Ctrl+D", 2),
            ("Ctrl+Z", 6),
            ("Ctrl+X", 7),
            ("Ctrl+C", 8),
            ("Ctrl+V", 9),
            ("Ctrl+Q", 12),
            ("Ctrl+W", 13),
            ("Ctrl+E", 14),
            ("Ctrl+R", 15),
            ("Ctrl+Y", 16),
            ("Ctrl+T", 17),
            ("Ctrl+1", 18),
            ("Ctrl+2", 19),
            ("Ctrl+3", 20),
            ("Ctrl+4", 21),
            ("Ctrl+6", 22),
            ("Ctrl+5", 23),
            ("Ctrl+9", 25),
            ("Ctrl+7", 26),
            ("Ctrl+8", 28),
            ("Ctrl+0", 29),
            ("Ctrl+O", 31),
            ("Ctrl+U", 32),
            ("Ctrl+I", 34),
            ("Ctrl+P", 35),
            ("Ctrl+Return", 36),
            ("Ctrl+L", 37),
            ("Ctrl+J", 38),
            ("Ctrl+K", 40),
            ("Ctrl+N", 45),
            ("Ctrl+M", 46),
            ("Ctrl+Tab", 48),
            ("Ctrl+Space", 49),
            ("Ctrl+Backspace", 51),
            ("Ctrl+Escape", 53),
            ("Ctrl+Left", 123),
            ("Ctrl+Right", 124),
            ("Ctrl+Down", 125),
            ("Ctrl+Up", 126),
            ("Ctrl+F1", 122),
            ("Ctrl+F5", 96),
            ("Ctrl+F12", 111),
        ],
    )
    def test_tastencodes(self, sequenz, keycode):
        ergebnis = zu_quartz(sequenz)
        assert ergebnis is not None, f"{sequenz} ließ sich nicht umrechnen"
        assert ergebnis[0] == keycode

    @pytest.mark.parametrize("sequenz", ["Ctrl", "Ctrl+Shift", "", "Ctrl+Quatsch+N"])
    def test_unbrauchbare_angaben(self, sequenz):
        assert zu_quartz(sequenz) is None


class TestBackendAuswahl:
    @braucht_macos
    def test_macos_bekommt_das_quartz_backend(self):
        # Der Kern der Sache: Auf macOS darf nicht das pynput-Backend gewählt
        # werden, weil dessen Kürzel dort still nicht auslösen.
        assert isinstance(backend_fuer("darwin"), QuartzHotkey)

    def test_andere_systeme_bekommen_pynput(self):
        from zeiterfassung.system.hotkey import PynputHotkey

        assert isinstance(backend_fuer("win32"), PynputHotkey)
        assert isinstance(backend_fuer("linux"), PynputHotkey)

    def test_unbekanntes_system_bekommt_pynput(self):
        from zeiterfassung.system.hotkey import PynputHotkey

        assert isinstance(backend_fuer("irgendein-system"), PynputHotkey)


@braucht_macos
class TestQuartzBackend:
    """Prüft den Ereignis-Beobachter — ohne ihn dauerhaft laufen zu lassen."""

    def test_tap_laesst_sich_anlegen(self):
        dienst = QuartzHotkey()
        ausgeloest = []
        ergebnis = dienst.starte("Ctrl+Alt+T", lambda: ausgeloest.append(1))
        try:
            assert ergebnis is None, "Auf macOS muss der Beobachter angelegt werden können"
            assert dienst.laeuft
        finally:
            dienst.stoppe()
        assert not dienst.laeuft

    def test_leeres_kuerzel_legt_keinen_beobachter_an(self):
        dienst = QuartzHotkey()
        assert dienst.starte("", lambda: None) is not None
        assert not dienst.laeuft

    def test_stoppen_ohne_start_ist_unschaedlich(self):
        dienst = QuartzHotkey()
        dienst.stoppe()
        assert not dienst.laeuft
