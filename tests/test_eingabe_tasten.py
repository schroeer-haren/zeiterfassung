"""Tests für die Tastenfilter der Eingabefelder für Uhrzeit und Dauer.

Gemeldet unter Windows: Im Uhrzeitfeld taten Entf und Rücktaste nichts — man
musste erst markieren und dann überschreiben. Auf dem Mac ging es.

Der Grund liegt im Text, den das Tastenereignis mitbringt. Windows liefert für
die Bearbeitungstasten Steuerzeichen: Entf ``\\x7f``, Rücktaste ``\\x08``,
Strg+A ``\\x01``. Der Filter ließ nur Ziffern und Trennzeichen durch und warf
diese Steuerzeichen mit weg. Die Ereignisse werden hier deshalb genau so gebaut,
wie Windows sie schickt — auf dem Entwicklungsrechner ließe sich der Fehler
sonst nicht nachstellen.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _drücke(feld, taste, text: str, modifikatoren=None) -> None:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    if modifikatoren is None:
        modifikatoren = Qt.KeyboardModifier.NoModifier
    feld.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, taste, modifikatoren, text))


@pytest.fixture(params=["zeit", "dauer"])
def feld(request):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    if request.param == "zeit":
        from zeiterfassung.ui.widgets.zeit_eingabe import ZeitEingabe

        eingabe = ZeitEingabe(480)
    else:
        from zeiterfassung.ui.widgets.dauer_eingabe import DauerEingabe

        eingabe = DauerEingabe(480)
    eingabe.setText("08:00")
    yield eingabe
    eingabe.deleteLater()


class TestBearbeitungstastenUnterWindows:
    def test_entf_loescht_das_zeichen_hinter_dem_cursor(self, feld):
        from PySide6.QtCore import Qt

        feld.setCursorPosition(0)
        _drücke(feld, Qt.Key.Key_Delete, "\x7f")

        assert feld.text() == "8:00"

    def test_ruecktaste_loescht_das_zeichen_vor_dem_cursor(self, feld):
        from PySide6.QtCore import Qt

        feld.setCursorPosition(5)
        _drücke(feld, Qt.Key.Key_Backspace, "\x08")

        assert feld.text() == "08:0"

    def test_strg_a_markiert_alles(self, feld):
        from PySide6.QtCore import Qt

        feld.deselect()
        _drücke(feld, Qt.Key.Key_A, "\x01", Qt.KeyboardModifier.ControlModifier)

        assert feld.selectedText() == "08:00"


class TestFilterBleibtWirksam:
    def test_buchstaben_werden_weiter_abgewiesen(self, feld):
        from PySide6.QtCore import Qt

        feld.setCursorPosition(5)
        _drücke(feld, Qt.Key.Key_X, "x")

        assert feld.text() == "08:00"

    def test_ziffern_kommen_durch(self, feld):
        from PySide6.QtCore import Qt

        feld.setText("08:0")
        feld.setCursorPosition(4)
        _drücke(feld, Qt.Key.Key_5, "5")

        assert feld.text() == "08:05"


class TestWertOhneFokuswechsel:
    """Wer tippt und dann direkt Enter drückt, verlässt das Feld nie.

    ``minuten()`` muss deshalb den getippten Text liefern und nicht den Wert,
    der beim letzten Verlassen übernommen wurde.
    """

    def test_minuten_liefert_den_getippten_wert(self, feld):
        from PySide6.QtTest import QTest

        feld.selectAll()
        QTest.keyClicks(feld, "09:30")

        assert feld.minuten() == 9 * 60 + 30

    def test_unlesbarer_text_behaelt_den_letzten_wert(self, feld):
        feld.setText("9:")

        assert feld.minuten() == 480
