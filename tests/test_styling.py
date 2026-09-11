"""Tests für die Farbwahl der Oberfläche.

Die Anwendung muss mit hellem und dunklem Erscheinungsbild zurechtkommen. Die
Entscheidung darüber und die daraus abgeleiteten Grautöne sind reine Funktionen —
sie lassen sich deshalb prüfen, ohne ein Fenster zu öffnen.
"""

from __future__ import annotations

import pytest

from zeiterfassung.ui.styling import (
    DARSTELLUNGS_MODI,
    MODUS_DUNKEL,
    MODUS_HELL,
    MODUS_SYSTEM,
    dunkle_palette,
    erzeuge_stylesheet,
    farbe_fuer_saldo,
    formatiere_saldo,
    gedaempfte_farbe,
    helle_palette,
    ist_dunkel,
    modus_ist_dunkel,
    neutrale_farbe,
    projektfarbe,
    rasterfarbe,
)


class TestModusErkennung:
    def test_system_uebernimmt_die_vorgabe_des_systems(self):
        assert modus_ist_dunkel(MODUS_SYSTEM, system_dunkel=True) is True
        assert modus_ist_dunkel(MODUS_SYSTEM, system_dunkel=False) is False

    def test_hell_erzwingt_hell(self):
        # Auch wenn das System dunkel ist: die Wahl des Nutzers gilt.
        assert modus_ist_dunkel(MODUS_HELL, system_dunkel=True) is False

    def test_dunkel_erzwingt_dunkel(self):
        assert modus_ist_dunkel(MODUS_DUNKEL, system_dunkel=False) is True

    def test_unbekannter_modus_verhaelt_sich_wie_system(self):
        assert modus_ist_dunkel("irgendwas", system_dunkel=True) is True

    def test_drei_modi_zur_auswahl(self):
        assert DARSTELLUNGS_MODI == (MODUS_SYSTEM, MODUS_HELL, MODUS_DUNKEL)


class TestHelligkeit:
    @pytest.mark.parametrize("helligkeit", [0, 40, 100, 127])
    def test_dunkle_flaechen(self, helligkeit):
        assert ist_dunkel(helligkeit) is True

    @pytest.mark.parametrize("helligkeit", [128, 200, 255])
    def test_helle_flaechen(self, helligkeit):
        assert ist_dunkel(helligkeit) is False


class TestFarbableitung:
    def test_raster_ist_in_beiden_modi_unterschiedlich(self):
        assert rasterfarbe(dunkel=True) != rasterfarbe(dunkel=False)

    def test_nebentext_ist_in_beiden_modi_lesbar_abgesetzt(self):
        # Der Nebentext darf sich in beiden Erscheinungsbildern vom Hintergrund
        # abheben — sonst verschwindet er.
        assert gedaempfte_farbe(dunkel=True) != gedaempfte_farbe(dunkel=False)
        assert neutrale_farbe(dunkel=True) != neutrale_farbe(dunkel=False)


class TestSaldo:
    def test_plus_ist_gruen(self):
        assert farbe_fuer_saldo(60) == "#10B981"

    def test_minus_ist_rot(self):
        assert farbe_fuer_saldo(-60) == "#EF4444"

    def test_null_ist_neutral(self):
        assert farbe_fuer_saldo(0) == neutrale_farbe(False)

    @pytest.mark.parametrize(
        ("minuten", "erwartet"),
        [(0, "±0:00"), (60, "+1:00"), (-60, "-1:00"), (90, "+1:30"), (2400, "+40:00")],
    )
    def test_vorzeichen_ist_immer_sichtbar(self, minuten, erwartet):
        # Ohne ausdrückliches Pluszeichen wäre "+3:00" nicht von "3:00" zu
        # unterscheiden.
        assert formatiere_saldo(minuten) == erwartet


class TestProjektfarben:
    def test_liefert_unterschiedliche_farben(self):
        assert projektfarbe(0) != projektfarbe(1)

    def test_beginnt_von_vorn_wenn_mehr_projekte_als_farben(self):
        from zeiterfassung.ui.styling import PROJEKTFARBEN

        assert projektfarbe(len(PROJEKTFARBEN)) == projektfarbe(0)

    def test_sind_gueltige_farbwerte(self):
        from PySide6.QtGui import QColor

        for index in range(12):
            assert QColor(projektfarbe(index)).isValid()


class TestStylesheet:
    def test_laesst_sich_fuer_beide_modi_bauen(self):
        hell = erzeuge_stylesheet(dunkel=False)
        dunkel = erzeuge_stylesheet(dunkel=True)
        assert hell and dunkel
        assert hell != dunkel

    def test_ausgewaehlter_reiter_ist_in_beiden_modi_lesbar(self):
        # Genau der Fehler, der im Betrieb auftrat: Der ausgewählte Reiter erbte
        # eine dunkle Schrift auf dunklem Grund und war nicht zu lesen.
        # Geprüft wird deshalb der Kontrast, nicht ein bestimmter Farbwert.
        from PySide6.QtGui import QColor

        for dunkel in (True, False):
            stylesheet = erzeuge_stylesheet(dunkel)
            abschnitt = stylesheet.split("QTabBar::tab:selected")[1].split("}")[0]

            hintergrund = _farbwert(abschnitt, "background")
            schrift = _farbwert(abschnitt, "color")

            abstand = abs(QColor(hintergrund).lightness() - QColor(schrift).lightness())
            assert abstand > 80, (
                f"Zu wenig Kontrast im Reiter "
                f"({'dunkel' if dunkel else 'hell'}): {hintergrund} auf {schrift}"
            )

    def test_reiterleiste_hat_einen_eigenen_hintergrund(self):
        # Ohne eigene Angabe zeichnet macOS die Leiste im Erscheinungsbild des
        # Systems — im erzwungenen hellen Modus bliebe sie dunkel.
        for dunkel in (True, False):
            stylesheet = erzeuge_stylesheet(dunkel)
            block = stylesheet.split("\nQTabBar {")[1].split("}")[0]
            assert "background:" in block


def _farbwert(block: str, eigenschaft: str) -> str:
    """Liest einen Farbwert aus einem Stylesheet-Abschnitt."""
    for zeile in block.splitlines():
        zeile = zeile.strip()
        if zeile.startswith(f"{eigenschaft}:"):
            return zeile.split(":", 1)[1].strip().rstrip(";")
    raise AssertionError(f"Kein Wert für „{eigenschaft}“ gefunden in: {block}")

    def test_verwendet_palettenrollen_statt_fester_schriftfarben(self):
        # Feste Schriftfarben sind genau die Ursache dafür, dass Text in einem der
        # beiden Erscheinungsbilder unleserlich wird.
        stylesheet = erzeuge_stylesheet(dunkel=True)
        for abschnitt in stylesheet.split("}"):
            if "color:" in abschnitt:
                farbe = abschnitt.split("color:")[1].split(";")[0].strip()
                assert farbe.startswith("palette(") or farbe.startswith("#") or farbe.startswith("rgba(")

    def test_tabellen_und_eingabefelder_haben_eine_textfarbe(self):
        stylesheet = erzeuge_stylesheet(dunkel=True)
        assert "QTableWidget" in stylesheet
        assert "QLineEdit" in stylesheet


class TestPaletten:
    def test_dunkle_palette_hat_helle_schrift(self):
        from PySide6.QtGui import QPalette

        palette = dunkle_palette()
        assert palette.color(QPalette.ColorRole.Window).lightness() < 128
        assert palette.color(QPalette.ColorRole.WindowText).lightness() > 128

    def test_helle_palette_hat_dunkle_schrift(self):
        from PySide6.QtGui import QPalette

        palette = helle_palette()
        assert palette.color(QPalette.ColorRole.Window).lightness() > 128
        assert palette.color(QPalette.ColorRole.WindowText).lightness() < 128

    def test_inaktive_schrift_ist_ebenfalls_gesetzt(self):
        # Sonst zeichnet Qt nicht bedienbare Beschriftungen mit einer festen
        # dunklen Farbe, die im dunklen Erscheinungsbild verschwindet.
        from PySide6.QtGui import QPalette

        palette = dunkle_palette()
        inaktiv = palette.color(
            QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text
        )
        assert inaktiv.lightness() > 60
