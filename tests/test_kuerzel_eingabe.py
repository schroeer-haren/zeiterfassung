"""Tests für das Eingabefeld eines Tastenkürzels.

Zwei gemeldete Punkte stehen hier:

1. Wer ein neues globales Kürzel aufnimmt und dabei dieselbe Kombination drückt,
   die schon gilt, **löst sie aus** — das Fenster springt mitten in der Aufnahme
   auf „Heute". Das Feld muss deshalb melden, wann es die Tasten braucht.
2. Zwei Aktionen mit derselben Kombination fielen bisher erst beim Speichern auf.
   Jetzt wird das Feld beim Tippen rot.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def eingabe():
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.ui.widgets.kuerzel_eingabe import KuerzelEingabe

    feld = KuerzelEingabe()
    feld.show()
    yield feld
    feld.deleteLater()


class TestAufnahme:
    def test_der_fokus_beginnt_die_aufnahme(self, eingabe):
        from PySide6.QtWidgets import QApplication

        gesehen: list[bool] = []
        eingabe.aufnahme.connect(gesehen.append)

        eingabe.setFocus()
        QApplication.processEvents()

        assert gesehen == [True]

    def test_der_fokus_ende_beendet_sie(self, eingabe):
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.ui.widgets.kuerzel_eingabe import KuerzelEingabe

        gesehen: list[bool] = []
        eingabe.aufnahme.connect(gesehen.append)
        eingabe.setFocus()
        QApplication.processEvents()

        anderes = KuerzelEingabe()
        anderes.show()
        anderes.setFocus()
        QApplication.processEvents()

        assert gesehen == [True, False]
        anderes.deleteLater()


class TestKonflikt:
    def test_ohne_konflikt_keine_markierung(self, eingabe):
        assert eingabe.styleSheet() == ""
        assert eingabe.hat_konflikt is False

    def test_ein_konflikt_wird_rot_umrandet(self, eingabe):
        from zeiterfassung.ui.styling import FARBE_FEHLER

        eingabe.markiere_konflikt(True)

        assert eingabe.hat_konflikt is True
        assert FARBE_FEHLER in eingabe.styleSheet(), (
            "der Rahmen trägt nicht die Farbe für Fehler"
        )

    def test_die_markierung_laesst_sich_wieder_aufheben(self, eingabe):
        eingabe.markiere_konflikt(True)
        eingabe.markiere_konflikt(False)

        assert eingabe.hat_konflikt is False
        assert eingabe.styleSheet() == ""

    def test_der_hinweis_kommt_beim_aufheben_zurueck(self, eingabe):
        """Sonst bliebe die Warnung stehen, obwohl der Konflikt behoben ist."""
        eingabe.setToolTip("Vorgabe: ⌘N")
        eingabe.markiere_konflikt(True)
        assert "doppelt" in eingabe.toolTip().lower()

        eingabe.markiere_konflikt(False)

        assert eingabe.toolTip() == "Vorgabe: ⌘N"
