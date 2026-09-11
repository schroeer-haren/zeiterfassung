"""Tests für die Zeitrechnung.

Alle Zeiten sind Minuten seit Mitternacht. Ein Eintrag, dessen Endzeit kleiner ist
als die Startzeit, läuft über Mitternacht und endet am Folgetag.
"""

from __future__ import annotations

import pytest

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.zeit import (
    dauer_minuten,
    folgetag,
    formatiere_dauer,
    formatiere_uhrzeit,
    ist_gueltiger_eintrag,
    parse_dauer,
    parse_uhrzeit,
)


class TestDauer:
    def test_einfacher_block(self):
        # 08:00 bis 11:00 sind drei Stunden.
        assert dauer_minuten(480, 660) == 180

    def test_ganzer_tag(self):
        # 00:00 bis 24:00 ist der längste Eintrag eines Tages.
        assert dauer_minuten(0, 1440) == 1440

    def test_ueber_mitternacht(self):
        # 23:00 bis 01:00 sind zwei Stunden, nicht minus 22.
        assert dauer_minuten(1380, 60) == 120

    def test_ueber_mitternacht_bis_mitternacht(self):
        # 22:00 bis 00:00 sind zwei Stunden.
        assert dauer_minuten(1320, 0) == 120

    def test_gleiche_zeit_ist_ungueltig(self):
        # Ein Eintrag ohne Dauer ist ein Eingabefehler, keine 24-Stunden-Schicht.
        with pytest.raises(ValidierungsFehler):
            dauer_minuten(480, 480)

    def test_startzeit_ausserhalb_des_tages(self):
        with pytest.raises(ValidierungsFehler):
            dauer_minuten(-1, 660)

    def test_endzeit_hinter_dem_tagesende(self):
        with pytest.raises(ValidierungsFehler):
            dauer_minuten(480, 1441)


class TestFolgetag:
    def test_normaler_block_endet_am_selben_tag(self):
        assert folgetag(480, 660) is False

    def test_block_ueber_mitternacht(self):
        assert folgetag(1380, 60) is True

    def test_block_der_um_mitternacht_endet(self):
        # 22:00 bis 00:00 endet am Folgetag.
        assert folgetag(1320, 0) is True


class TestEintragspruefung:
    def test_gueltiger_eintrag(self):
        assert ist_gueltiger_eintrag(480, 660) is True

    def test_eintrag_ohne_dauer_ist_ungueltig(self):
        assert ist_gueltiger_eintrag(480, 480) is False


class TestFormatierung:
    @pytest.mark.parametrize(
        ("minuten", "erwartet"),
        [
            (0, "0:00"),
            (180, "3:00"),
            (495, "8:15"),
            (1440, "24:00"),
            (1500, "25:00"),
            (-90, "-1:30"),
        ],
    )
    def test_dauer(self, minuten, erwartet):
        assert formatiere_dauer(minuten) == erwartet

    @pytest.mark.parametrize(
        ("minuten", "erwartet"),
        [
            (0, "00:00"),
            (480, "08:00"),
            (495, "08:15"),
            (1439, "23:59"),
            (1440, "24:00"),
        ],
    )
    def test_uhrzeit(self, minuten, erwartet):
        assert formatiere_uhrzeit(minuten) == erwartet

    def test_uhrzeit_lehnt_negative_werte_ab(self):
        with pytest.raises(ValidierungsFehler):
            formatiere_uhrzeit(-1)


class TestEingabe:
    @pytest.mark.parametrize(
        ("text", "erwartet"),
        [
            ("8:00", 480),
            ("08:00", 480),
            ("8.00", 480),
            ("800", 480),
            ("8", 480),
            (" 8:30 ", 510),
            ("0:00", 0),
            ("24:00", 1440),
            ("23:59", 1439),
        ],
    )
    def test_uhrzeit_lesen(self, text, erwartet):
        assert parse_uhrzeit(text) == erwartet

    @pytest.mark.parametrize(
        "text",
        ["", "  ", "abc", "25:00", "8:75", "-1:00", "8:0:0", "24:30"],
    )
    def test_ungueltige_uhrzeit(self, text):
        with pytest.raises(ValidierungsFehler):
            parse_uhrzeit(text)

    @pytest.mark.parametrize(
        ("text", "erwartet"),
        [
            ("8:00", 480),
            ("8", 480),
            ("8,5", 510),
            ("8.5", 510),
            ("38:00", 2280),
            ("7:45", 465),
        ],
    )
    def test_dauer_lesen(self, text, erwartet):
        assert parse_dauer(text) == erwartet

    @pytest.mark.parametrize("text", ["", "abc", "-3:00", "8:75"])
    def test_ungueltige_dauer(self, text):
        with pytest.raises(ValidierungsFehler):
            parse_dauer(text)
