"""Tests für die Achsenrechnung der Diagramme.

Die Mathematik steckt bewusst getrennt von der Zeichenroutine: Achsen und
Wertebereiche lassen sich so prüfen, ohne ein Fenster zu öffnen.
"""

from __future__ import annotations

import pytest

from zeiterfassung.domain.skala import (
    achsen_ticks,
    position,
    schoener_schritt,
    wertebereich,
)


class TestSchoenerSchritt:
    @pytest.mark.parametrize(
        ("roh", "erwartet"),
        [
            (1, 1),
            (1.5, 2),
            (3, 5),
            (7, 10),
            (12, 20),
            (30, 50),
            (70, 100),
            (0.03, 0.05),
            (230, 500),
        ],
    )
    def test_rundet_auf_einen_lesbaren_schritt(self, roh, erwartet):
        assert schoener_schritt(roh) == pytest.approx(erwartet)

    def test_ergebnis_ist_nie_null(self):
        # Ein Schritt von null würde beim Rechnen durch null teilen.
        assert schoener_schritt(0) > 0
        assert schoener_schritt(-5) > 0


class TestAchsenTicks:
    def test_einfacher_bereich(self):
        assert achsen_ticks(0, 100, 5) == [0, 20, 40, 60, 80, 100]

    def test_bereich_beginnt_ueber_null(self):
        # Die Achse beginnt beim ersten lesbaren Wert unterhalb des Bereichs.
        ticks = achsen_ticks(12, 47, 4)
        assert ticks[0] <= 12
        assert ticks[-1] >= 47
        assert ticks == sorted(ticks)

    def test_null_wird_eingeschlossen_wenn_sie_im_bereich_liegt(self):
        assert 0 in achsen_ticks(-50, 50, 4)

    def test_negativer_bereich(self):
        ticks = achsen_ticks(-100, -20, 4)
        assert ticks == sorted(ticks)
        assert all(wert <= -20 for wert in ticks)

    def test_alle_werte_gleich(self):
        # Ein einzelner Wert darf keine Endlosschleife und keinen Absturz ergeben.
        assert achsen_ticks(50, 50) == [50]

    def test_bereich_ohne_ausdehnung_bei_null(self):
        assert achsen_ticks(0, 0) == [0]

    def test_vertauschte_grenzen_werden_getauscht(self):
        # Ein Programmierfehler soll kein abstürzendes Diagramm ergeben.
        assert achsen_ticks(100, 0) == achsen_ticks(0, 100)

    def test_sehr_kleine_werte(self):
        ticks = achsen_ticks(0, 0.5, 5)
        assert ticks[0] == 0
        assert ticks[-1] >= 0.5


class TestWertebereich:
    def test_beginnt_bei_null(self):
        assert wertebereich([10, 20, 30]) == (0, 30)

    def test_negative_werte_werden_erfasst(self):
        min_wert, max_wert = wertebereich([-50, 10])
        assert min_wert <= -50
        assert max_wert >= 10

    def test_nur_negative_werte(self):
        min_wert, max_wert = wertebereich([-30, -10])
        assert min_wert <= -30
        assert max_wert >= 0  # Die Nulllinie bleibt sichtbar

    def test_leere_liste_ergibt_brauchbaren_bereich(self):
        min_wert, max_wert = wertebereich([])
        assert min_wert < max_wert  # sonst teilt die Zeichenroutine durch null

    def test_lauter_nullen(self):
        min_wert, max_wert = wertebereich([0, 0, 0])
        assert min_wert < max_wert

    def test_ohne_nulllinie(self):
        assert wertebereich([10, 20], mit_null=False) == (10, 20)


class TestPosition:
    def test_anfang_und_ende(self):
        assert position(0, 0, 100, 200) == pytest.approx(200)
        assert position(100, 0, 100, 200) == pytest.approx(0)

    def test_mitte(self):
        assert position(50, 0, 100, 200) == pytest.approx(100)

    def test_negativer_bereich(self):
        # -50 liegt in der Mitte zwischen -100 und 0.
        assert position(-50, -100, 0, 200) == pytest.approx(100)

    def test_bereich_ohne_ausdehnung_teilt_nicht_durch_null(self):
        assert position(5, 5, 5, 200) == pytest.approx(200)

    def test_kleinere_laenge(self):
        assert position(50, 0, 100, 100) == pytest.approx(50)
