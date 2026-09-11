"""Tests für Sicherung, Rotation und Wiederherstellung.

Die Auswahl der zu löschenden Dateien ist eine reine Funktion über Namen und
Zeitstempel — sie lässt sich deshalb ohne Dateisystem prüfen. Nur das Anlegen und
Einspielen einer Sicherung braucht echte Dateien.
"""

from __future__ import annotations

from datetime import date

import pytest

from zeiterfassung.db import repo_eintraege, repo_projekte, verbindung
from zeiterfassung.db.migrationen import aktuelle_version, migriere
from zeiterfassung.db.schema import SCHEMA_VERSION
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


class TestAeltereSchemaversion:
    """Eine Sicherung kann aus einer älteren Programmversion stammen.

    Dann hat sie eine kleinere Schemaversion als das laufende Programm. Nach dem
    Einspielen müssen die ausstehenden Migrationen laufen — sonst arbeitet die
    Anwendung auf einem Schema, das sie nicht kennt, und verliert beim ersten
    Schreiben Daten.

    Nachgestellt wird der alte Stand hier, indem das Migrationsprotokoll aus der
    Sicherung entfernt wird. Die Tabellen bleiben stehen, die Datenbank weiß aber
    nichts mehr davon, dass die Migration schon einmal lief — genau das ist der
    Zustand einer Datei aus einer Version ohne Migrationsprotokoll.
    """

    @pytest.fixture
    def alte_sicherung(self, tmp_path):
        """Eine Sicherung mit Daten und einer geleerten Versionsangabe."""
        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(
                datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id
            ),
        )
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")
        conn.close()

        # Das Protokoll entfernen: Die Datei sieht jetzt aus wie eine, die vor
        # Einführung der Migrationen geschrieben wurde.
        roh = verbindung.oeffne(sicherung)
        try:
            with roh:
                roh.execute("DELETE FROM schema_version")
            assert aktuelle_version(roh) == 0
        finally:
            roh.close()

        return pfad, sicherung

    def test_der_alte_stand_hat_wirklich_eine_kleinere_version(self, alte_sicherung):
        """Erst prüfen, dass das Szenario überhaupt stimmt."""
        _, sicherung = alte_sicherung
        roh = verbindung.oeffne(sicherung)
        try:
            assert aktuelle_version(roh) == 0
            assert aktuelle_version(roh) < SCHEMA_VERSION
        finally:
            roh.close()

    def test_migrationen_laufen_beim_oeffnen_nach(self, alte_sicherung):
        pfad, sicherung = alte_sicherung
        stelle_wieder_her(sicherung, ziel=pfad)

        wieder = verbindung.oeffne(pfad)
        try:
            assert aktuelle_version(wieder) < SCHEMA_VERSION, "Vorbedingung verletzt"
        finally:
            wieder.close()

        # Und jetzt der Weg, den die Anwendung beim Start nimmt.
        from zeiterfassung.services.datenbank import oeffne_datenbank

        conn, _ = oeffne_datenbank(pfad)
        try:
            assert aktuelle_version(conn) == SCHEMA_VERSION
        finally:
            conn.close()

    def test_die_daten_ueberleben_die_nachgeholte_migration(self, alte_sicherung):
        """Eine Migration darf beim Nachholen nichts wegwerfen."""
        pfad, sicherung = alte_sicherung
        stelle_wieder_her(sicherung, ziel=pfad)

        from zeiterfassung.services.datenbank import oeffne_datenbank

        conn, _ = oeffne_datenbank(pfad)
        try:
            assert len(repo_projekte.alle(conn)) == 1
            assert (
                len(repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30))) == 1
            )
        finally:
            conn.close()

    def test_die_datenbank_ist_danach_normal_benutzbar(self, alte_sicherung):
        pfad, sicherung = alte_sicherung
        stelle_wieder_her(sicherung, ziel=pfad)

        from zeiterfassung.services.datenbank import oeffne_datenbank

        conn, _ = oeffne_datenbank(pfad)
        try:
            neu = repo_projekte.anlegen(conn, Projekt(name="Nach der Migration"))
            assert neu.id is not None
            assert len(repo_projekte.alle(conn)) == 2
        finally:
            conn.close()


class TestEinspielenUndAktualisieren:
    """Einspielen und Migrieren gehören zusammen.

    Zwischen dem Einspielen und dem nächsten Programmstart liegt auf der Platte
    eine Datenbank mit veraltetem Schema. Wer in diesem Moment die Anwendung nicht
    neu startet — oder sie aus einer anderen Sitzung heraus öffnet —, arbeitet auf
    einem Schema, das das Programm nicht kennt. Deshalb bringt das Einspielen den
    Stand selbst auf die aktuelle Version.
    """

    @pytest.fixture
    def alte_sicherung(self, tmp_path):
        from zeiterfassung.services.backup import erstelle_sicherung

        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        repo_eintraege.anlegen(
            conn,
            Zeiteintrag(
                datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id
            ),
        )
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")
        conn.close()

        roh = verbindung.oeffne(sicherung)
        try:
            with roh:
                roh.execute("DELETE FROM schema_version")
        finally:
            roh.close()
        return pfad, sicherung

    def test_der_stand_auf_der_platte_ist_danach_aktuell(self, alte_sicherung):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        auf_der_platte = verbindung.oeffne(pfad)
        try:
            assert aktuelle_version(auf_der_platte) == SCHEMA_VERSION
        finally:
            auf_der_platte.close()

    def test_die_migration_wird_gemeldet(self, alte_sicherung):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        ergebnis = stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        assert ergebnis.migriert is True
        assert ergebnis.vorherige_version == 0
        assert ergebnis.version == SCHEMA_VERSION

    def test_die_daten_ueberstehen_das_einspielen(self, alte_sicherung):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        conn = verbindung.oeffne(pfad)
        try:
            assert len(repo_projekte.alle(conn)) == 1
            assert (
                len(repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30))) == 1
            )
        finally:
            conn.close()

    def test_vor_der_nachgeholten_migration_wird_gesichert(self, alte_sicherung):
        """Falls die Migration schiefgeht, muss der eingespielte Stand zu retten sein."""
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad, sicherung = alte_sicherung
        ergebnis = stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        assert ergebnis.sicherung is not None
        assert ergebnis.sicherung.exists()
        assert "vor-migration" in ergebnis.sicherung.name

        # Und ihr Inhalt ist der eingespielte Stand, nicht der leere.
        kopie = verbindung.oeffne(ergebnis.sicherung)
        try:
            assert len(repo_projekte.alle(kopie)) == 1
        finally:
            kopie.close()

    def test_eine_aktuelle_sicherung_bleibt_unveraendert(self, tmp_path):
        """Der Normalfall: Einspielen einer Sicherung aus derselben Version."""
        from zeiterfassung.services.backup import erstelle_sicherung
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")
        conn.close()

        ergebnis = stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)

        assert ergebnis.migriert is False
        assert ergebnis.version == SCHEMA_VERSION

        wieder = verbindung.oeffne(pfad)
        try:
            assert len(repo_projekte.alle(wieder)) == 1
        finally:
            wieder.close()

    def test_eine_fehlende_sicherung_wirft(self, tmp_path):
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        with pytest.raises(Exception):
            stelle_wieder_her_und_aktualisiere(
                tmp_path / "gibtsnicht.db", ziel=tmp_path / "ziel.db"
            )

    def test_scheitert_das_oeffnen_kommt_eine_brauchbare_meldung(self, tmp_path):
        """Der Fall, in dem es schiefgeht: Die Zieldatei ist noch anderweitig offen.

        In der Anwendung schließt der Dialog die Verbindung vorher, deshalb tritt das
        dort nicht auf. Passiert es doch — etwa weil künftig eine zweite Stelle die
        Datei hält —, endete der Versuch früher in einem ``disk I/O error`` aus den
        Tiefen von SQLite. Daraus schließt niemand, dass noch eine Verbindung offen
        ist, geschweige denn, wo der alte Stand geblieben ist.

        Die Meldung muss beides sagen: was los ist und wo der vorherige Stand liegt.
        """
        from zeiterfassung.domain.fehler import DomaenenFehler
        from zeiterfassung.services.backup import erstelle_sicherung
        from zeiterfassung.services.datenbank import stelle_wieder_her_und_aktualisiere

        pfad = tmp_path / "zeiterfassung.db"
        conn = verbindung.oeffne(pfad)
        migriere(conn)
        repo_projekte.anlegen(conn, Projekt(name="Webseite"))
        sicherung = erstelle_sicherung(conn=conn, ziel_ordner=tmp_path / "backups")

        # ``conn`` bleibt absichtlich offen — genau darum geht es.
        try:
            with pytest.raises(DomaenenFehler) as fehler:
                stelle_wieder_her_und_aktualisiere(sicherung, ziel=pfad)
            text = str(fehler.value)
            assert "öffnen" in text.lower()
            assert "vor-wiederherstellung" in text, "der alte Stand wird nicht genannt"
        finally:
            conn.close()
