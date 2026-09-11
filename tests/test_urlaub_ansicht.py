"""Tests für den Reiter „Urlaub".

Der Reiter zeigt den Stand des Jahres und die Tage, aus denen er sich errechnet
— an einer Stelle, damit man einen fehlenden Tag ergänzen kann, ohne den Reiter
zu wechseln.

Die Tests fassen nichts am echten Datenordner an.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

JAHR = date.today().year


@pytest.fixture
def kontext(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.services.datenbank import oeffne_datenbank
    from zeiterfassung.services.kontext import Kontext

    conn, start = oeffne_datenbank(tmp_path / "zeiterfassung.db")
    yield Kontext(conn, start)
    conn.close()


@pytest.fixture
def ansicht(kontext):
    from zeiterfassung.ui.urlaub_ansicht import UrlaubAnsicht

    a = UrlaubAnsicht(kontext)
    yield a
    a.deleteLater()


def _urlaub(kontext, tag: date, halbtage: int = 2):
    from zeiterfassung.db import repo_abwesenheiten
    from zeiterfassung.domain.modelle import Abwesenheit
    from zeiterfassung.konstanten import AbwesenheitsArt

    return repo_abwesenheiten.anlegen(
        kontext.conn,
        Abwesenheit(datum=tag, art=AbwesenheitsArt.URLAUB, halbtage=halbtage),
    )


class TestAnzeige:
    def test_das_laufende_jahr_steht_vorne(self, ansicht):
        assert ansicht.anzeige_jahr.text() == str(JAHR)

    def test_ohne_anspruch_steht_ueberall_null(self, ansicht):
        assert ansicht._kacheln["anspruch"].text() == "0,0"
        assert ansicht._kacheln["rest"].text() == "0,0"

    def test_der_anspruch_wird_angezeigt(self, kontext, ansicht):
        from zeiterfassung.db import repo_urlaubskonto
        from zeiterfassung.domain.modelle import Urlaubskonto

        repo_urlaubskonto.setzen(
            kontext.conn, Urlaubskonto(jahr=JAHR, anspruch_halbtage=60)
        )
        ansicht.aktualisieren()

        assert ansicht._kacheln["anspruch"].text() == "30,0"

    def test_genommen_und_rest_stimmen(self, kontext, ansicht):
        """Der Kern der Anzeige: Was ist weg, was bleibt?"""
        from zeiterfassung.db import repo_urlaubskonto
        from zeiterfassung.domain.modelle import Urlaubskonto

        repo_urlaubskonto.setzen(
            kontext.conn, Urlaubskonto(jahr=JAHR, anspruch_halbtage=60)
        )
        _urlaub(kontext, date(JAHR, 3, 10), halbtage=2)  # ein ganzer Tag
        _urlaub(kontext, date(JAHR, 4, 2), halbtage=1)  # ein halber Tag
        ansicht.aktualisieren()

        assert ansicht._kacheln["genommen"].text() == "1,5"
        assert ansicht._kacheln["rest"].text() == "28,5"

    def test_ein_ueberzogener_rest_wird_hervorgehoben(self, kontext, ansicht):
        """Ein Minus ist keine Nebensache — es gehört gesehen."""
        _urlaub(kontext, date(JAHR, 3, 10), halbtage=2)
        ansicht.aktualisieren()

        assert ansicht._kacheln["rest"].text().startswith("-")
        assert "EF4444" in ansicht._kacheln["rest"].styleSheet()

    def test_ein_gedeckter_rest_bleibt_schlicht(self, kontext, ansicht):
        from zeiterfassung.db import repo_urlaubskonto
        from zeiterfassung.domain.modelle import Urlaubskonto

        repo_urlaubskonto.setzen(
            kontext.conn, Urlaubskonto(jahr=JAHR, anspruch_halbtage=60)
        )
        ansicht.aktualisieren()

        assert "EF4444" not in ansicht._kacheln["rest"].styleSheet()


class TestTage:
    def test_die_tage_stehen_in_der_tabelle(self, kontext, ansicht):
        _urlaub(kontext, date(JAHR, 3, 10), halbtage=2)
        _urlaub(kontext, date(JAHR, 4, 2), halbtage=1)
        ansicht.aktualisieren()

        assert ansicht.tabelle.rowCount() == 2
        assert ansicht.tabelle.item(0, 1).text() == "Ganzer Tag"
        assert ansicht.tabelle.item(1, 1).text() == "Halber Tag"

    def test_die_tage_stehen_in_zeitlicher_reihenfolge(self, kontext, ansicht):
        _urlaub(kontext, date(JAHR, 6, 1))
        _urlaub(kontext, date(JAHR, 2, 1))
        ansicht.aktualisieren()

        assert ansicht.tabelle.item(0, 0).text() == f"01.02.{JAHR}"
        assert ansicht.tabelle.item(1, 0).text() == f"01.06.{JAHR}"

    def test_urlaub_aus_einem_anderen_jahr_taucht_nicht_auf(self, kontext, ansicht):
        _urlaub(kontext, date(JAHR - 1, 6, 1))
        ansicht.aktualisieren()

        assert ansicht.tabelle.rowCount() == 0

    def test_ohne_auswahl_sind_bearbeiten_und_loeschen_gesperrt(self, ansicht):
        assert ansicht.knopf_bearbeiten.isEnabled() is False
        assert ansicht.knopf_loeschen.isEnabled() is False

    def test_mit_auswahl_sind_sie_frei(self, kontext, ansicht):
        _urlaub(kontext, date(JAHR, 3, 10))
        ansicht.aktualisieren()
        ansicht.tabelle.selectRow(0)

        assert ansicht.knopf_bearbeiten.isEnabled() is True
        assert ansicht.knopf_loeschen.isEnabled() is True


class TestJahreswechsel:
    def test_zurueck_und_wieder_vor(self, ansicht):
        ansicht.verschiebe_jahr(-1)
        assert ansicht.anzeige_jahr.text() == str(JAHR - 1)

        ansicht.verschiebe_jahr(1)
        assert ansicht.anzeige_jahr.text() == str(JAHR)

    def test_ein_anderes_jahr_zeigt_dessen_tage(self, kontext, ansicht):
        _urlaub(kontext, date(JAHR - 1, 6, 1))
        ansicht.verschiebe_jahr(-1)

        assert ansicht.tabelle.rowCount() == 1

    def test_ein_anderes_jahr_zeigt_dessen_anspruch(self, kontext, ansicht):
        from zeiterfassung.db import repo_urlaubskonto
        from zeiterfassung.domain.modelle import Urlaubskonto

        repo_urlaubskonto.setzen(
            kontext.conn, Urlaubskonto(jahr=JAHR - 1, anspruch_halbtage=40)
        )
        ansicht.verschiebe_jahr(-1)

        assert ansicht._kacheln["anspruch"].text() == "20,0"


class TestLoeschen:
    def test_loeschen_entfernt_den_tag(self, kontext, ansicht, monkeypatch):
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.db import repo_abwesenheiten

        tag = date(JAHR, 3, 10)
        _urlaub(kontext, tag)
        ansicht.aktualisieren()
        ansicht.tabelle.selectRow(0)

        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
        )
        ansicht.loesche_tag()

        assert repo_abwesenheiten.fuer_tag(kontext.conn, tag) == []
        assert ansicht.tabelle.rowCount() == 0

    def test_abbrechen_loescht_nicht(self, kontext, ansicht, monkeypatch):
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.db import repo_abwesenheiten

        tag = date(JAHR, 3, 10)
        _urlaub(kontext, tag)
        ansicht.aktualisieren()
        ansicht.tabelle.selectRow(0)

        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No
        )
        ansicht.loesche_tag()

        assert len(repo_abwesenheiten.fuer_tag(kontext.conn, tag)) == 1


class TestAnspruchsdialog:
    @pytest.fixture
    def dialog(self, kontext):
        from zeiterfassung.db import repo_urlaubskonto
        from zeiterfassung.ui.dialog_urlaubsanspruch import UrlaubsanspruchDialog

        konto = repo_urlaubskonto.fuer_jahr(kontext.conn, JAHR)
        d = UrlaubsanspruchDialog(kontext, konto=konto)
        yield d
        d.close()

    def test_die_tage_werden_in_halbtage_umgerechnet(self, dialog):
        """0,5 ist binär nicht exakt — geführt wird in Halbtagen."""
        dialog.feld_anspruch.setValue(30.0)
        assert dialog.anspruch_halbtage() == 60

    def test_halbe_tage_sind_moeglich(self, dialog):
        dialog.feld_anspruch.setValue(27.5)
        assert dialog.anspruch_halbtage() == 55

    def test_krumme_eingaben_werden_gerundet(self, dialog):
        """Das Feld lässt 7,3 zu — gespeichert wird trotzdem auf halbe Tage."""
        dialog.feld_anspruch.setValue(7.3)
        assert dialog.anspruch_halbtage() % 1 == 0

    def test_der_uebertrag_geht_negativ(self, dialog):
        """Wer im Vorjahr zu viel genommen hat, startet mit Minus."""
        dialog.feld_uebertrag.setValue(-3.0)
        assert dialog.uebertrag_halbtage() == -6

    def test_der_vorhandene_stand_steht_im_dialog(self, kontext):
        from zeiterfassung.db import repo_urlaubskonto
        from zeiterfassung.domain.modelle import Urlaubskonto
        from zeiterfassung.ui.dialog_urlaubsanspruch import UrlaubsanspruchDialog

        repo_urlaubskonto.setzen(
            kontext.conn,
            Urlaubskonto(jahr=JAHR, anspruch_halbtage=60, uebertrag_halbtage=10),
        )
        konto = repo_urlaubskonto.fuer_jahr(kontext.conn, JAHR)

        d = UrlaubsanspruchDialog(kontext, konto=konto)
        try:
            assert d.feld_anspruch.value() == 30.0
            assert d.feld_uebertrag.value() == 5.0
        finally:
            d.close()
