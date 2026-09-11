"""Tests für das Symbol im Infobereich.

Geprüft wird das Verhalten beim Anklicken — und das ist auf den drei Systemen
nicht dasselbe. Unter macOS gehört ein Symbol in der Menüleiste einer Anwendung,
und ein Klick darauf öffnet **immer** sein Menü; unter Windows und Linux ist der
Linksklick der übliche Weg, das Fenster zu holen, während das Menü am rechten
Knopf hängt.

Ein Test darf hier nichts an der Menüleiste des Entwicklerrechners anfassen:
Das Symbol wird nicht gezeigt, sondern nur die Klickbehandlung aufgerufen.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class ScheinFenster:
    """Ein Fenster, das nur mitschreibt, ob es geholt wurde."""

    def __init__(self) -> None:
        self.geholt = 0
        self.aktionen: dict = {}

    def zeige_und_aktiviere(self) -> None:
        self.geholt += 1

    def beenden(self) -> None:
        pass


class ScheinBus:
    """Der Signalbus — hier nur ein Mitschreiber."""

    def __init__(self) -> None:
        self.meldungen: list[tuple[str, int]] = []
        self.heute_gefordert = 0

    class _Signal:
        def __init__(self, bus: ScheinBus, was: str) -> None:
            self._bus = bus
            self._was = was

        def emit(self, *args) -> None:
            if self._was == "heute":
                self._bus.heute_gefordert += 1
            else:
                self._bus.meldungen.append(args)

        def connect(self, *_a, **_k) -> None:
            pass

    @property
    def status_meldung(self):
        return self._Signal(self, "status")

    @property
    def heute_angefordert(self):
        return self._Signal(self, "heute")


@pytest.fixture
def symbol():
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.system.tray import TraySymbol

    fenster = ScheinFenster()
    return TraySymbol(ScheinBus(), fenster), fenster


def _klick(symbol, plattform: str | None, grund: str) -> None:
    """Ruft die Klickbehandlung auf, als hätte das System geklickt."""
    from PySide6.QtWidgets import QSystemTrayIcon

    from zeiterfassung.system import tray as modul

    frueher = modul.sys.platform
    if plattform is not None:
        modul.sys.platform = plattform
    try:
        symbol._aktiviert(getattr(QSystemTrayIcon.ActivationReason, grund))
    finally:
        modul.sys.platform = frueher


class TestLinksklickMacos:
    """Unter macOS öffnet der Klick das Menü — sonst passiert nichts.

    Genau das war der gemeldete Fehler: Ein Klick auf das Symbol zeigte das Menü
    **und** holte zugleich das Fenster nach vorn. Wer nur das Menü wollte, hatte
    ungefragt die Anwendung offen.
    """

    def test_ein_klick_holt_das_fenster_nicht(self, symbol):
        eintrag, fenster = symbol
        _klick(eintrag, "darwin", "Trigger")
        assert fenster.geholt == 0, (
            "der Klick holte das Fenster — dabei zeigt macOS bereits das Menü"
        )

    def test_doppelklick_tut_ebenfalls_nichts(self, symbol):
        eintrag, fenster = symbol
        _klick(eintrag, "darwin", "DoubleClick")
        assert fenster.geholt == 0

    def test_das_menue_ist_der_weg(self, symbol):
        """„Fenster anzeigen" holt es weiterhin — der Weg fällt nicht weg."""
        eintrag, fenster = symbol
        eintrag._fenster_zeigen()
        assert fenster.geholt == 1


class TestLinksklickAndereSysteme:
    """Unter Windows und Linux bleibt der Linksklick der Weg zum Fenster.

    Dort hängt das Menü am rechten Knopf; würde der linke nichts tun, wäre das
    Symbol schwerer zu bedienen als nötig.
    """

    @pytest.mark.parametrize("plattform", ["win32", "linux"])
    def test_ein_klick_holt_das_fenster(self, symbol, plattform):
        eintrag, fenster = symbol
        _klick(eintrag, plattform, "Trigger")
        assert fenster.geholt == 1

    @pytest.mark.parametrize("plattform", ["win32", "linux"])
    def test_das_menue_loest_nichts_aus(self, symbol, plattform):
        """``Context`` steht für den rechten Knopf — dort kommt das Menü."""
        eintrag, fenster = symbol
        _klick(eintrag, plattform, "Context")
        assert fenster.geholt == 0

    def test_mittlerer_klick_tut_nichts(self, symbol):
        eintrag, fenster = symbol
        _klick(eintrag, "linux", "MiddleClick")
        assert fenster.geholt == 0
