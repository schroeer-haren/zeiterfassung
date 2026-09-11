"""Tests für Sicherung, Rotation und Wiederherstellung.

Die Auswahl der zu löschenden Dateien ist eine reine Funktion über Namen und
Zeitstempel — sie lässt sich deshalb ohne Dateisystem prüfen. Nur das Anlegen und
Einspielen einer Sicherung braucht echte Dateien.
"""

from __future__ import annotations

from datetime import date

import pytest

from zeiterfassung.db import repo_eintraege, repo_projekte, verbindung
from zeiterfassung.domain.modelle import Projekt, Zeiteintrag
from zeiterfassung.services.backup import (
    erstelle_sicherung,
    liste_sicherungen,
    stelle_wieder_her,
)
from zeiterfassung.services.backup_rotation import zu_loeschende


class TestRotation:
    def test_behaelt_die_neuesten(self):
        dateien = [("alt.db", 100.0), ("mittel.db", 200.0), ("neu.db", 300.0)]
        assert zu_loeschende(dateien, behalten=2) == ["alt.db"]

    def test_loescht_nichts_wenn_weniger_vorhanden(self):
        assert zu_loeschende([("a.db", 1.0)], behalten=5) == []

    def test_genau_so_viele_wie_behalten(self):
        dateien = [("a.db", 1.0), ("b.db", 2.0)]
        assert zu_loeschende(dateien, behalten=2) == []

    def test_behalten_null_loescht_alles(self):
        dateien = [("a.db", 1.0), ("b.db", 2.0)]
        assert sorted(zu_loeschende(dateien, behalten=0)) == ["a.db", "b.db"]

    def test_leere_liste(self):
        assert zu_loeschende([], behalten=3) == []

    def test_negative_anzahl_wird_als_null_behandelt(self):
        dateien = [("a.db", 1.0)]
        assert zu_loeschende(dateien, behalten=-1) == ["a.db"]

    def test_sortiert_nach_zeitstempel_nicht_nach_namen(self):
        # Der Name täuscht: "z_alt" ist trotzdem die neueste Datei.
        dateien = [("a_neu.db", 100.0), ("z_alt.db", 50.0)]
        assert zu_loeschende(dateien, behalten=1) == ["z_alt.db"]


class TestSicherungAnlegen:
    @pytest.fixture
    def datenbank(self, tmp_path):
        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        from zeiterfassung.db.migrationen import migriere

        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        yield conn, pfad, tmp_path / "backups"
        conn.close()

    def test_legt_eine_datei_an(self, datenbank):
        conn, _, ordner = datenbank
        ziel = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        assert ziel.exists()
        assert ziel.stat().st_size > 0

    def test_die_sicherung_enthaelt_die_daten(self, datenbank):
        conn, _, ordner = datenbank
        ziel = erstelle_sicherung(conn=conn, ziel_ordner=ordner)

        kopie = verbindung.oeffne(ziel)
        try:
            assert len(repo_projekte.alle(kopie)) == 1
        finally:
            kopie.close()

    def test_zweite_sicherung_bekommt_einen_eigenen_namen(self, datenbank):
        conn, _, ordner = datenbank
        erste = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        zweite = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        # Gleicher Zeitstempel wäre ein Problem: die erste dürfte nicht überschrieben werden.
        assert erste.exists()
        assert zweite.exists()

    def test_alte_sicherungen_werden_nach_der_rotation_geloescht(self, datenbank):
        conn, _, ordner = datenbank
        for _ in range(4):
            erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=2)
        assert len(liste_sicherungen(ordner)) <= 2

    def test_leerer_ordner_hat_keine_sicherungen(self, tmp_path):
        assert liste_sicherungen(tmp_path / "gibtsnicht") == []

    def test_sicherungen_sind_neueste_zuerst(self, datenbank):
        conn, _, ordner = datenbank
        erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=10)
        erstelle_sicherung(conn=conn, ziel_ordner=ordner, behalten=10)
        eintraege = liste_sicherungen(ordner)
        assert len(eintraege) == 2
        assert eintraege[0].stat().st_mtime >= eintraege[1].stat().st_mtime


class TestWiederherstellen:
    @pytest.fixture
    def umgebung(self, tmp_path):
        """Eine Datenbank mit einem Eintrag plus eine Sicherung davon."""
        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        from zeiterfassung.db.migrationen import migriere

        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        eintrag = repo_eintraege.anlegen(
            conn,
            Zeiteintrag(datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id),
        )
        ordner = tmp_path / "backups"
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=ordner)
        return conn, pfad, sicherung, eintrag

    def test_stellt_den_alten_stand_wieder_her(self, umgebung):
        conn, pfad, sicherung, eintrag = umgebung

        # Etwas löschen, das die Sicherung noch enthält.
        repo_eintraege.loeschen(conn, eintrag.id)
        assert repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30)) == []

        # Die Verbindung muss geschlossen sein, sonst überschreibt man ihr die
        # Datei unter den Füßen weg.
        conn.close()
        stelle_wieder_her(sicherung, ziel=pfad)

        wieder = verbindung.oeffne(pfad)
        try:
            assert len(repo_eintraege.fuer_zeitraum(wieder, date(2026, 9, 1), date(2026, 9, 30))) == 1
        finally:
            wieder.close()

    def test_sichert_den_ist_stand_vor_dem_ueberschreiben(self, umgebung):
        conn, pfad, sicherung, _ = umgebung
        conn.close()
        sicherung_vorher = stelle_wieder_her(sicherung, ziel=pfad)
        assert sicherung_vorher is not None
        assert sicherung_vorher.exists()

    def test_wiederhergestellte_datenbank_ist_wieder_beschreibbar(self, umgebung):
        """Nach dem Einspielen muss die Anwendung normal weiterarbeiten können."""
        conn, pfad, sicherung, _ = umgebung
        conn.close()
        stelle_wieder_her(sicherung, ziel=pfad)

        wieder = verbindung.oeffne(pfad)
        try:
            repo_projekte.anlegen(wieder, Projekt(name="Neues Projekt"))
            assert len(repo_projekte.alle(wieder)) == 2
        finally:
            wieder.close()

    def test_fehlende_sicherung_wirft(self, tmp_path):
        with pytest.raises(Exception):
            stelle_wieder_her(tmp_path / "gibtsnicht.db", ziel=tmp_path / "ziel.db")
