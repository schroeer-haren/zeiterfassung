"""Tests für den Dialog eines Zeiteintrags.

Zwei gemeldete Punkte stehen hier:

1. Wer in der Tabelle eine Spalte doppelklickt, soll im Dialog im **passenden
   Feld** landen — ein Doppelklick in die Notizspalte also im Notizfeld. Vorher
   begann jeder Dialog beim Datum, und man musste sich durchtabben.
2. Beim **Bearbeiten** gehört ein Löschen-Knopf in den Dialog, links unten. Wer
   einen Eintrag gerade vor sich hat, soll ihn dort auch wegnehmen können, statt
   den Dialog zu schließen und die Zeile zu suchen.

Die Tests fassen nichts am echten Datenordner an.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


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
def projekt(kontext):
    from zeiterfassung.db import repo_projekte
    from zeiterfassung.domain.modelle import Projekt

    return repo_projekte.anlegen(kontext.conn, Projekt(name="Webseite"))


@pytest.fixture
def eintrag(kontext, projekt):
    from zeiterfassung.db import repo_eintraege
    from zeiterfassung.domain.modelle import Zeiteintrag

    return repo_eintraege.anlegen(
        kontext.conn,
        Zeiteintrag(
            datum=date(2026, 9, 12),
            start_min=11 * 60,
            ende_min=12 * 60,
            projekt_id=projekt.id,
            notiz="Besprechung",
        ),
    )


def _dialog(kontext, *, eintrag=None, fokus=None):
    from zeiterfassung.ui.dialog_eintrag import EintragDialog

    return EintragDialog(
        kontext, datum=date(2026, 9, 12), eintrag=eintrag, fokus=fokus
    )


class TestFokus:
    """Der Doppelklick in eine Spalte bestimmt, wo der Fokus landet."""

    def test_ein_neuer_eintrag_beginnt_bei_von(self, kontext, projekt):
        """Gewünscht: Das Datum ist beim Erfassen schon gewählt — in der
        Tagesansicht steht man ja auf dem Tag. Der erste Handgriff ist die
        Startzeit, und die soll man sofort tippen können, ohne erst zu tabben.
        """
        from PySide6.QtWidgets import QApplication

        dialog = _dialog(kontext)
        dialog.show()
        QApplication.processEvents()
        try:
            assert dialog.focusWidget() is dialog.feld_von
            assert dialog.feld_von.selectedText() == dialog.feld_von.text(), (
                "die Vorbelegung ist nicht markiert — Tippen würde sie ergänzen "
                "statt ersetzen"
            )
        finally:
            dialog.close()
            dialog.deleteLater()

    def test_beim_bearbeiten_ohne_angabe_nicht_bei_von(self, kontext, projekt, eintrag):
        """Bearbeiten ohne Spaltenangabe (etwa über das Kürzel) bleibt, wie es war."""
        from PySide6.QtWidgets import QApplication

        dialog = _dialog(kontext, eintrag=eintrag)
        dialog.show()
        QApplication.processEvents()
        try:
            assert dialog.focusWidget() is not dialog.feld_von
        finally:
            dialog.close()
            dialog.deleteLater()

    @pytest.mark.parametrize(
        ("feldname", "erwartet"),
        [
            ("feld_von", "feld_von"),
            ("feld_bis", "feld_bis"),
            ("feld_projekt", "feld_projekt"),
            ("feld_notiz", "feld_notiz"),
        ],
    )
    def test_das_genannte_feld_bekommt_den_fokus(
        self, kontext, projekt, feldname, erwartet
    ):
        from PySide6.QtWidgets import QApplication

        dialog = _dialog(kontext, fokus=feldname)
        dialog.show()
        QApplication.processEvents()
        try:
            assert dialog.focusWidget() is getattr(dialog, erwartet)
        finally:
            dialog.close()
            dialog.deleteLater()

    def test_ein_unbekanntes_feld_stoert_nicht(self, kontext, projekt):
        """Lieber kein Fokus als ein Absturz."""
        dialog = _dialog(kontext, fokus="feld_gibtsnicht")
        try:
            assert dialog is not None
        finally:
            dialog.deleteLater()


class TestLoeschen:
    def test_neue_eintraege_haben_keinen_loeschen_knopf(self, kontext, projekt):
        """Zu löschen gibt es nichts."""
        dialog = _dialog(kontext)
        try:
            assert dialog.knopf_loeschen is None
        finally:
            dialog.deleteLater()

    def test_beim_bearbeiten_gibt_es_ihn(self, kontext, projekt, eintrag):
        dialog = _dialog(kontext, eintrag=eintrag)
        try:
            assert dialog.knopf_loeschen is not None
            assert dialog.knopf_loeschen.text() == "Löschen"
        finally:
            dialog.deleteLater()

    def test_er_steht_links_unten(self, kontext, projekt, eintrag):
        """Nicht zwischen Speichern und Abbrechen — dort verwechselt man ihn.

        Gemessen wird nach dem Auslegen: Vor ``show()`` steht jedes Widget bei
        (0, 0), und der Test bewiese nichts.
        """
        from PySide6.QtWidgets import QApplication

        dialog = _dialog(kontext, eintrag=eintrag)
        dialog.show()
        QApplication.processEvents()
        try:
            links = dialog.knopf_loeschen.x()
            abbrechen = dialog.knopfleiste.button(
                dialog.knopfleiste.StandardButton.Cancel
            ).x()
            assert links < abbrechen, (
                f"Löschen steht bei {links} px, Abbrechen bei {abbrechen} px"
            )
            # Und auf derselben Höhe wie die übrigen Knöpfe, nicht darüber.
            assert dialog.knopf_loeschen.y() >= dialog.knopfleiste.y() - 4
        finally:
            dialog.close()
            dialog.deleteLater()

    def test_mit_bestaetigung_wird_der_eintrag_entfernt(
        self, kontext, projekt, eintrag, monkeypatch
    ):
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.db import repo_eintraege

        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
        )
        dialog = _dialog(kontext, eintrag=eintrag)
        try:
            dialog.knopf_loeschen.click()
        finally:
            dialog.deleteLater()

        assert repo_eintraege.nach_id(kontext.conn, eintrag.id) is None

    def test_abgelehnt_bleibt_er_stehen(self, kontext, projekt, eintrag, monkeypatch):
        from PySide6.QtWidgets import QMessageBox

        from zeiterfassung.db import repo_eintraege

        monkeypatch.setattr(
            QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No
        )
        dialog = _dialog(kontext, eintrag=eintrag)
        try:
            dialog.knopf_loeschen.click()
        finally:
            dialog.deleteLater()

        assert repo_eintraege.nach_id(kontext.conn, eintrag.id) is not None


class TestEnterSpeichertGetippteZeit:
    """Gemeldet: Uhrzeit ändern und direkt Enter drücken speicherte den alten Wert.

    Das Feld übernahm die Eingabe erst beim Verlassen. Enter löst aber den
    Standardknopf aus, ohne dass das Feld den Fokus verliert — gespeichert
    wurde, was vorher dastand. Der Test tippt und drückt Enter wie ein Mensch,
    ohne dazwischen das Feld zu wechseln.
    """

    @pytest.mark.parametrize("feldname, erwartet", [("feld_von", (9 * 60 + 30, 12 * 60)),
                                                   ("feld_bis", (11 * 60, 13 * 60 + 15))])
    def test_enter_direkt_nach_dem_tippen(self, kontext, eintrag, feldname, erwartet):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication

        from zeiterfassung.db import repo_eintraege

        dialog = _dialog(kontext, eintrag=eintrag)
        try:
            dialog.show()
            feld = getattr(dialog, feldname)
            feld.setFocus()
            QApplication.processEvents()

            feld.selectAll()
            QTest.keyClicks(feld, "09:30" if feldname == "feld_von" else "13:15")
            QTest.keyClick(feld, Qt.Key.Key_Return)
            QApplication.processEvents()

            gespeichert = repo_eintraege.fuer_tag(kontext.conn, date(2026, 9, 12))
            assert [(e.start_min, e.ende_min) for e in gespeichert] == [erwartet]
        finally:
            dialog.deleteLater()


class TestAusrichtung:
    """Gemeldet: „Von" stand weiter rechts als Datum, Projekt und Notiz.

    Die Zeiten liegen in einem eigenen Behälter, und dessen Layout brachte den
    Standardrand mit. Geprüft wird die linke Kante im Dialog.
    """

    def test_von_beginnt_buendig_mit_dem_datum(self, kontext, eintrag):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication

        dialog = _dialog(kontext, eintrag=eintrag)
        try:
            dialog.show()
            QApplication.processEvents()

            def links(feld) -> int:
                return feld.mapTo(dialog, QPoint(0, 0)).x()

            assert links(dialog.feld_von) == links(dialog.feld_datum)
            assert links(dialog.feld_von) == links(dialog.feld_notiz)
        finally:
            dialog.deleteLater()
