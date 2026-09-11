"""Tests für die Verdrahtung der Dialoge in der Einstellungsseite.

Die Dialoge selbst sind anderswo geprüft. Hier geht es um die Frage, ob die Knöpfe
der Einstellungsseite auch wirklich das tun, was auf ihnen steht — und ob die
Gefahrenzone tatsächlich nur das löscht, was sie löschen darf.

Der wichtigste Test dieser Datei ist
``test_die_sicherungen_ueberleben_das_zuruecksetzen``: Er ist die Absicherung des
Versprechens, das der Zurücksetzen-Dialog gibt.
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
    if kontext_offen(conn):
        conn.close()


def kontext_offen(conn) -> bool:
    """Nach einem Einspielen ist die Verbindung absichtlich geschlossen."""
    try:
        conn.execute("SELECT 1")
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture
def gefuellt(kontext):
    """Ein Bestand, bei dem sich das Löschen deutlich bemerkbar macht."""
    from datetime import date

    from zeiterfassung.db import repo_eintraege, repo_projekte
    from zeiterfassung.domain.modelle import Projekt, Zeiteintrag

    webseite = repo_projekte.anlegen(kontext.conn, Projekt(name="Webseite"))
    repo_eintraege.anlegen(
        kontext.conn,
        Zeiteintrag(
            datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=webseite.id
        ),
    )
    return kontext


@pytest.fixture
def ansicht(gefuellt):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    from zeiterfassung.ui.einstellungen_ansicht import EinstellungenAnsicht

    seite = EinstellungenAnsicht(gefuellt)
    yield seite
    seite.deleteLater()


class TestGefahrenzone:
    def test_die_gruppe_ist_vorhanden(self, ansicht):
        from PySide6.QtWidgets import QGroupBox

        titel = [g.title() for g in ansicht.findChildren(QGroupBox)]
        assert "Alle Daten zurücksetzen" in titel

    def test_der_knopf_oeffnet_den_dialog(self, ansicht, monkeypatch):
        """Der Knopf führt in den Dialog — und nicht direkt zum Löschen."""
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        gesehen = {}

        def statt_exec(dialog):
            gesehen["geoeffnet"] = True
            # Abbrechen: Es darf nichts passiert sein.
            return QDialog.DialogCode.Rejected

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)
        ansicht.knopf_zuruecksetzen.click()

        assert gesehen.get("geoeffnet") is True

    def test_abbrechen_laesst_die_daten_unberuehrt(self, ansicht, monkeypatch):
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.db import repo_projekte
        from zeiterfassung.ui import dialog_zuruecksetzen as modul

        monkeypatch.setattr(
            modul.ZuruecksetzenDialog, "exec", lambda dialog: QDialog.DialogCode.Rejected
        )
        ansicht.knopf_zuruecksetzen.click()

        assert len(repo_projekte.alle(ansicht.kontext.conn)) == 1

    def test_das_bestaetigungswort_gibt_den_knopf_frei(self, ansicht):
        """Ohne Wort bleibt der Löschknopf gesperrt — das ist die ganze Absicherung."""
        from zeiterfassung.ui.dialog_zuruecksetzen import (
            BESTAETIGUNGSWORT,
            ZuruecksetzenDialog,
        )

        dialog = ZuruecksetzenDialog(ansicht.kontext, eltern=ansicht)
        try:
            assert dialog.knopf_loeschen.isEnabled() is False

            dialog.feld_bestaetigung.setText(BESTAETIGUNGSWORT)
            assert dialog.knopf_loeschen.isEnabled() is False, "das Häkchen fehlt noch"

            dialog.schalter_sicherung.setChecked(True)
            assert dialog.knopf_loeschen.isEnabled() is True
        finally:
            dialog.deleteLater()

    def test_loeschen_ueber_die_einstellungen_raeumt_auf(self, ansicht, monkeypatch):
        """Der vollständige Weg: Knopf → Dialog → Bestätigung → leere Datenbank."""
        from datetime import date

        from PySide6.QtWidgets import QDialog

        from zeiterfassung.db import repo_eintraege, repo_projekte
        from zeiterfassung.ui import dialog_zuruecksetzen as modul
        from zeiterfassung.ui.dialog_zuruecksetzen import BESTAETIGUNGSWORT

        freigegeben = {}

        def statt_exec(dialog):
            # Wie ein Mensch: Wort tippen, Häkchen setzen, löschen.
            dialog.feld_bestaetigung.setText(BESTAETIGUNGSWORT)
            dialog.schalter_sicherung.setChecked(True)
            freigegeben["wert"] = dialog.knopf_loeschen.isEnabled()
            dialog.knopf_loeschen.click()
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)
        ansicht.knopf_zuruecksetzen.click()

        assert freigegeben["wert"] is True
        conn = ansicht.kontext.conn
        assert repo_projekte.alle(conn) == []
        assert repo_eintraege.fuer_zeitraum(conn, date(2020, 1, 1), date(2030, 1, 1)) == []

    def test_die_sicherungen_ueberleben_das_zuruecksetzen(self, ansicht, monkeypatch, tmp_path):
        """Das Versprechen des Dialogs, nachgeprüft.

        Der Dialog sagt zu, dass die Sicherungen erhalten bleiben. Wenn dieses
        Versprechen bricht, ist das Zurücksetzen endgültig — deshalb steht es hier.
        """
        from PySide6.QtWidgets import QDialog

        from zeiterfassung.db import repo_projekte
        from zeiterfassung.services.backup import erstelle_sicherung, liste_sicherungen
        from zeiterfassung.ui import dialog_zuruecksetzen as modul
        from zeiterfassung.ui.dialog_zuruecksetzen import BESTAETIGUNGSWORT

        ordner = tmp_path / "sicherungen"
        erstelle_sicherung(conn=ansicht.kontext.conn, ziel_ordner=ordner)
        vorher = liste_sicherungen(ordner)
        assert len(vorher) == 1

        def statt_exec(dialog):
            dialog.feld_bestaetigung.setText(BESTAETIGUNGSWORT)
            dialog.schalter_sicherung.setChecked(True)
            dialog.knopf_loeschen.click()
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(modul.ZuruecksetzenDialog, "exec", statt_exec)
        ansicht.knopf_zuruecksetzen.click()

        # Erst prüfen, dass wirklich gelöscht wurde — sonst wäre der Test wertlos.
        assert repo_projekte.alle(ansicht.kontext.conn) == []

        assert liste_sicherungen(ordner) == vorher
        assert vorher[0].exists(), "die Sicherungsdatei wurde mitgelöscht"


class TestSicherungsdialog:
    def test_der_knopf_oeffnet_den_dialog(self, ansicht, monkeypatch):
        from zeiterfassung.ui import dialog_sicherung as modul

        gesehen = {}

        def statt_exec(dialog):
            gesehen["geoeffnet"] = True
            gesehen["kontext"] = dialog.kontext
            return 0

        monkeypatch.setattr(modul.SicherungDialog, "exec", statt_exec)
        ansicht.knopf_sicherungen.click()

        assert gesehen.get("geoeffnet") is True
        assert gesehen["kontext"] is ansicht.kontext

    def test_der_sicherungsdialog_bietet_alle_drei_handlungen(self, ansicht):
        """Anlegen, Einspielen und Ordner öffnen — alles im Dialog."""
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        dialog = SicherungDialog(ansicht.kontext, eltern=ansicht)
        try:
            beschriftungen = {
                knopf.text() for knopf in dialog.findChildren(modul_knopf())
            }
            assert "Jetzt sichern" in beschriftungen
            assert "Einspielen …" in beschriftungen
            assert "Ordner öffnen" in beschriftungen
        finally:
            dialog.deleteLater()

    def test_einspielen_ist_ohne_auswahl_gesperrt(self, ansicht):
        """Ohne Sicherung in der Liste gibt es nichts einzuspielen."""
        from zeiterfassung.ui.dialog_sicherung import SicherungDialog

        dialog = SicherungDialog(ansicht.kontext, eltern=ansicht)
        try:
            if dialog.tabelle.rowCount() == 0:
                assert dialog.knopf_einspielen.isEnabled() is False
        finally:
            dialog.deleteLater()


def modul_knopf():
    from PySide6.QtWidgets import QPushButton

    return QPushButton
