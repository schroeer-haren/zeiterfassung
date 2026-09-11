"""Tests für den Einrichtungsdialog beim ersten Start.

Der Dialog ist der erste Eindruck der Anwendung. Wer ihn durchklickt, soll danach
eine funktionierende Einrichtung haben — deshalb wird hier geprüft, dass die
Vorgaben stimmig sind und die Verteilung der Arbeitszeit aufgeht.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def kontext(tmp_path):
    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    conn.close()


@pytest.fixture
def dialog(kontext):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.ui.einrichtung import EinrichtungsDialog

    einrichtung = EinrichtungsDialog(kontext)
    yield einrichtung
    einrichtung.close()


class TestVorgaben:
    def test_wochenarbeitszeit_ist_vierzig_stunden(self, dialog):
        assert dialog.feld_wochenarbeitszeit.minuten() == 2400

    def test_montag_bis_freitag_sind_arbeitstage(self, dialog):
        for index in range(5):
            assert getattr(dialog, f"_schalter_{index}").isChecked(), (
                f"Wochentag {index} sollte voreingestellt sein"
            )

    def test_wochenende_ist_frei(self, dialog):
        for index in (5, 6):
            assert not getattr(dialog, f"_schalter_{index}").isChecked()

    def test_die_summe_passt_zur_wochenarbeitszeit(self, dialog):
        summe = sum(
            dialog._taegliche_felder[index].minuten() for index in range(7)
        )
        assert summe == dialog.feld_wochenarbeitszeit.minuten()

    def test_bundesland_ist_voreingestellt(self, dialog):
        assert dialog.auswahl_bundesland.currentData()

    def test_uebliche_zeiten_sind_sieben_bis_achtzehn_uhr(self, dialog):
        assert dialog.feld_uebliche_start.minuten() == 7 * 60
        assert dialog.feld_uebliche_ende.minuten() == 18 * 60


class TestVerteilung:
    def test_wochenarbeitszeit_verteilt_sich_auf_die_arbeitstage(self, dialog):
        dialog.feld_wochenarbeitszeit.setze_minuten(2000)
        dialog._verteile()

        summe = sum(dialog._taegliche_felder[index].minuten() for index in range(7))
        assert summe == 2000
        # Fünf Arbeitstage, also je 400 Minuten.
        for index in range(5):
            assert dialog._taegliche_felder[index].minuten() == 400

    def test_freigewordene_tage_bekommen_keine_zeit(self, dialog):
        # Freitag abwählen, dann verteilt sich die Zeit auf vier Tage.
        getattr(dialog, "_schalter_4").setChecked(False)
        dialog.feld_wochenarbeitszeit.setze_minuten(3200)
        dialog._verteile()

        assert dialog._taegliche_felder[4].minuten() == 0
        assert summe_von(dialog) == 3200

    def test_ungerade_verteilung_geht_ohne_rest_auf(self, dialog):
        dialog.feld_wochenarbeitszeit.setze_minuten(2001)
        dialog._verteile()
        assert summe_von(dialog) == 2001

    def test_mindestens_ein_arbeitstag_wird_gebraucht(self, dialog):
        # Alle Tage abwählen — die Verteilung darf nicht durch null teilen.
        for index in range(7):
            getattr(dialog, f"_schalter_{index}").setChecked(False)
        dialog._verteile()
        # Kein Absturz; die Anzeige erklärt die Abweichung.
        assert dialog.anzeige_summe.text()


class TestAbschluss:
    def test_einrichten_uebernimmt_die_arbeitszeit(self, dialog, kontext):
        dialog.feld_wochenarbeitszeit.setze_minuten(3000)
        dialog._verteile()
        dialog._richte_ein()

        assert kontext.arbeitszeit.wochenarbeitszeit_min == 3000
        assert sum(kontext.arbeitszeit.wochentag_soll) == 3000

    def test_bundesland_wird_uebernommen(self, dialog, kontext):
        stelle = dialog.auswahl_bundesland.findData("BY")
        dialog.auswahl_bundesland.setCurrentIndex(stelle)
        dialog._richte_ein()

        assert kontext.arbeitszeit.bundesland == "BY"

    def test_uebliche_zeiten_werden_gemerkt(self, dialog, kontext):
        from zeiterfassung.services import einstellungen

        dialog.feld_uebliche_start.setze_minuten(8 * 60)
        dialog.feld_uebliche_ende.setze_minuten(17 * 60)
        dialog._richte_ein()

        assert einstellungen.lade_uebliche_zeiten(kontext.conn) == (480, 1020)

    def test_hotkey_wird_gemerkt(self, dialog, kontext):
        from PySide6.QtGui import QKeySequence

        from zeiterfassung.services import einstellungen

        dialog.feld_hotkey.setKeySequence(QKeySequence("Ctrl+Shift+Z"))
        dialog._richte_ein()

        assert einstellungen.lade_globalen_hotkey(kontext.conn) == "Ctrl+Shift+Z"

    def test_spaeter_aendert_nichts(self, dialog, kontext):
        vorher = kontext.arbeitszeit
        dialog.feld_wochenarbeitszeit.setze_minuten(999)
        dialog.reject()

        assert kontext.arbeitszeit.wochenarbeitszeit_min == vorher.wochenarbeitszeit_min


class TestZweiterAufruf:
    def test_zeigt_die_gespeicherten_werte(self, kontext):
        """Beim erneuten Öffnen steht dort, was eingestellt wurde."""
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])

        from zeiterfassung.domain.modelle import Arbeitszeit
        from zeiterfassung.ui.einrichtung import EinrichtungsDialog

        kontext.arbeitszeit_geaendert(
            Arbeitszeit(
                wochenarbeitszeit_min=1200,
                wochentag_soll=(600, 600, 0, 0, 0, 0, 0),
                bundesland="BY",
            )
        )

        dialog = EinrichtungsDialog(kontext)
        try:
            assert dialog.feld_wochenarbeitszeit.minuten() == 1200
            assert getattr(dialog, "_schalter_0").isChecked()
            assert not getattr(dialog, "_schalter_2").isChecked()
            assert dialog.auswahl_bundesland.currentData() == "BY"
        finally:
            dialog.close()


def summe_von(dialog) -> int:
    """Die Summe aller Tagessoll-Werte im Dialog."""
    return sum(dialog._taegliche_felder[index].minuten() for index in range(7))
