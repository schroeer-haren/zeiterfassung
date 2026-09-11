"""Tests für den Export aus der Datenbank heraus.

Die Zeilen selbst sind in ``test_export_zeilen.py`` geprüft. Hier geht es um das
Zusammenspiel: Datenbank lesen, auswerten, Datei schreiben.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from zeiterfassung.db import repo_abwesenheiten, repo_eintraege, repo_projekte
from zeiterfassung.db.migrationen import migriere
from zeiterfassung.db.verbindung import oeffne_im_speicher
from zeiterfassung.domain.modelle import Abwesenheit, Arbeitszeit, Projekt, Zeiteintrag
from zeiterfassung.konstanten import AbwesenheitsArt
from zeiterfassung.services.excel_export import exportiere_zeitraum

MONTAG = date(2026, 9, 7)
SONNTAG = date(2026, 9, 13)


@pytest.fixture
def conn():
    verbindung = oeffne_im_speicher()
    migriere(verbindung)
    yield verbindung
    verbindung.close()


@pytest.fixture
def gefuellte_datenbank(conn):
    webseite = repo_projekte.anlegen(conn, Projekt(name="Webseite", farbe="#3B82F6"))
    meeting = repo_projekte.anlegen(conn, Projekt(name="Meeting", farbe="#F59E0B"))

    repo_eintraege.anlegen(
        conn,
        Zeiteintrag(datum=MONTAG, start_min=480, ende_min=660, projekt_id=webseite.id, notiz="Startseite"),
    )
    repo_eintraege.anlegen(
        conn, Zeiteintrag(datum=MONTAG, start_min=660, ende_min=720, projekt_id=meeting.id)
    )
    repo_eintraege.anlegen(
        conn,
        Zeiteintrag(
            datum=MONTAG + timedelta(days=1), start_min=480, ende_min=960, projekt_id=webseite.id
        ),
    )
    return conn, webseite, meeting


class TestExportAusDerDatenbank:
    def test_schreibt_eine_datei(self, gefuellte_datenbank, tmp_path):
        conn, _, _ = gefuellte_datenbank
        ziel = exportiere_zeitraum(tmp_path / "zeiten.xlsx", MONTAG, SONNTAG, conn=conn)
        assert ziel.exists()
        assert ziel.stat().st_size > 0

    def test_datei_hat_alle_blaetter(self, gefuellte_datenbank, tmp_path):
        import openpyxl

        conn, _, _ = gefuellte_datenbank
        ziel = exportiere_zeitraum(tmp_path / "zeiten.xlsx", MONTAG, SONNTAG, conn=conn)

        mappe = openpyxl.load_workbook(ziel)
        assert set(mappe.sheetnames) == {
            "Einträge",
            "Tagessummen",
            "Wochensummen",
            "Projekte",
            "Abwesenheiten",
        }

    def test_eintraege_stehen_in_der_datei(self, gefuellte_datenbank, tmp_path):
        import openpyxl

        conn, _, _ = gefuellte_datenbank
        ziel = exportiere_zeitraum(tmp_path / "zeiten.xlsx", MONTAG, SONNTAG, conn=conn)

        mappe = openpyxl.load_workbook(ziel)
        blatt = mappe["Einträge"]
        inhalt = "\n".join(
            " ".join(str(zelle.value) for zelle in zeile if zelle.value is not None)
            for zeile in blatt.iter_rows()
        )
        assert "Webseite" in inhalt
        assert "Meeting" in inhalt
        assert "Startseite" in inhalt

    def test_projektblaetter_summiert_korrekt(self, gefuellte_datenbank, tmp_path):
        import openpyxl

        conn, _, _ = gefuellte_datenbank
        ziel = exportiere_zeitraum(tmp_path / "zeiten.xlsx", MONTAG, SONNTAG, conn=conn)

        mappe = openpyxl.load_workbook(ziel)
        blatt = mappe["Projekte"]
        zeilen = list(blatt.iter_rows(values_only=True))
        # Kopfzeile, dann die Projekte absteigend nach Stunden.
        assert zeilen[0][0] == "Projekt"
        assert zeilen[1][0] == "Webseite"  # 5,0 Stunden
        assert zeilen[2][0] == "Meeting"  # 1,0 Stunde

    def test_export_beruecksichtigt_nur_den_zeitraum(self, gefuellte_datenbank, tmp_path):
        import openpyxl

        conn, _, _ = gefuellte_datenbank
        # Nur Dienstag exportieren — der Montag darf nicht auftauchen.
        dienstag = MONTAG + timedelta(days=1)
        ziel = exportiere_zeitraum(tmp_path / "zeiten.xlsx", dienstag, dienstag, conn=conn)

        mappe = openpyxl.load_workbook(ziel)
        blatt = mappe["Einträge"]
        inhalt = "\n".join(
            " ".join(str(zelle.value) for zelle in zeile if zelle.value is not None)
            for zeile in blatt.iter_rows()
        )
        assert "Meeting" not in inhalt
        assert "Webseite" in inhalt

    def test_abwesenheiten_erscheinen_im_export(self, gefuellte_datenbank, tmp_path):
        import openpyxl

        conn, _, _ = gefuellte_datenbank
        repo_abwesenheiten.anlegen(
            conn, Abwesenheit(datum=MONTAG + timedelta(days=2), art=AbwesenheitsArt.URLAUB, halbtage=2)
        )
        ziel = exportiere_zeitraum(tmp_path / "zeiten.xlsx", MONTAG, SONNTAG, conn=conn)

        mappe = openpyxl.load_workbook(ziel)
        blatt = mappe["Abwesenheiten"]
        inhalt = "\n".join(
            " ".join(str(zelle.value) for zelle in zeile if zelle.value is not None)
            for zeile in blatt.iter_rows()
        )
        assert "Urlaub" in inhalt

    def test_werktage_bekommen_ihr_soll(self, conn, tmp_path):
        import openpyxl

        from zeiterfassung.services.einstellungen import speichere_arbeitszeit

        speichere_arbeitszeit(conn, Arbeitszeit(bundesland="NW", wochentag_soll=(480,) * 5 + (0, 0)))
        ziel = exportiere_zeitraum(
            tmp_path / "zeiten.xlsx", date(2026, 9, 7), date(2026, 9, 11), conn=conn
        )

        mappe = openpyxl.load_workbook(ziel)
        zeilen = list(mappe["Tagessummen"].iter_rows(values_only=True))

        # Kopfzeile, fünf Werktage, Summenzeile.
        assert len(zeilen) == 7
        assert zeilen[1][1] == "Montag"
        assert zeilen[1][3] == 8  # Soll in Stunden
        assert zeilen[5][3] == 8  # auch der Freitag

    def test_feiertag_senkt_das_soll_im_export(self, conn, tmp_path):
        """Am 1. Mai 2026, einem Freitag, darf kein Soll stehen."""
        import openpyxl

        from zeiterfassung.services.einstellungen import speichere_arbeitszeit

        speichere_arbeitszeit(conn, Arbeitszeit(bundesland="NW", wochentag_soll=(480,) * 5 + (0, 0)))
        # Montag, 27.04.2026 bis Freitag, 01.05.2026 (Tag der Arbeit).
        ziel = exportiere_zeitraum(
            tmp_path / "zeiten.xlsx", date(2026, 4, 27), date(2026, 5, 1), conn=conn
        )

        mappe = openpyxl.load_workbook(ziel)
        zeilen = list(mappe["Tagessummen"].iter_rows(values_only=True))

        montag = zeilen[1]
        freitag = zeilen[5]
        assert montag[1] == "Montag" and montag[3] == 8
        assert freitag[1] == "Freitag" and freitag[3] == 0, (
            "Am Feiertag muss das Soll auf null stehen."
        )

    def test_leerer_zeitraum_ergibt_gueltige_datei(self, conn, tmp_path):
        ziel = exportiere_zeitraum(tmp_path / "leer.xlsx", MONTAG, SONNTAG, conn=conn)
        assert ziel.exists()

    def test_umgekehrter_zeitraum_wird_abgelehnt(self, conn, tmp_path):
        with pytest.raises(Exception):
            exportiere_zeitraum(tmp_path / "falsch.xlsx", SONNTAG, MONTAG, conn=conn)

    def test_ohne_conn_wird_die_datenbank_selbst_geoeffnet(self, tmp_path, monkeypatch):
        """Der Weg über die Kommandozeile hat keine offene Verbindung."""
        import zeiterfassung.services.excel_export as modul

        pfad = tmp_path / "zeiterfassung.db"
        verbindung, _ = __import__(
            "zeiterfassung.services.datenbank", fromlist=["oeffne_datenbank"]
        ).oeffne_datenbank(pfad)
        verbindung.close()

        monkeypatch.setattr(modul, "datenbank_pfad", lambda: pfad)
        ziel = modul.exportiere_zeitraum(tmp_path / "ohne.xlsx", MONTAG, SONNTAG)
        assert ziel.exists()
