"""Tests für das Öffnen der Datenbank beim Programmstart.

Beim Start muss die Datenbank auf den neuesten Schemastand gebracht werden — auch
wenn der Nutzer gerade eine neue Programmversion installiert hat. Weil eine
Migration schiefgehen kann, wird vorher eine Sicherung angelegt.
"""

from __future__ import annotations

from datetime import date

import pytest

from zeiterfassung.db import repo_eintraege, repo_projekte, verbindung
from zeiterfassung.db.schema import SCHEMA_VERSION
from zeiterfassung.domain.modelle import Projekt, Zeiteintrag
from zeiterfassung.services.datenbank import oeffne_datenbank


def _frische_datenbank(pfad):
    """Legt eine Datenbank mit einem Projekt und einem Eintrag an."""
    conn, _ = oeffne_datenbank(pfad)
    projekt = repo_projekte.anlegen(conn, Projekt(name="Webseite"))
    repo_eintraege.anlegen(
        conn,
        Zeiteintrag(datum=date(2026, 9, 7), start_min=480, ende_min=660, projekt_id=projekt.id),
    )
    conn.close()
    return projekt


class TestFrischeDatenbank:
    def test_wird_beim_start_angelegt(self, tmp_path):
        pfad = tmp_path / "zeiterfassung.db"
        conn, ergebnis = oeffne_datenbank(pfad)
        try:
            assert pfad.exists()
            assert ergebnis.version == SCHEMA_VERSION
        finally:
            conn.close()

    def test_frische_datenbank_gilt_als_migriert(self, tmp_path):
        conn, ergebnis = oeffne_datenbank(tmp_path / "zeiterfassung.db")
        conn.close()
        assert ergebnis.migriert is True
        assert ergebnis.vorherige_version == 0

    def test_frische_datenbank_braucht_keine_sicherung(self, tmp_path):
        # Es gibt nichts zu verlieren, also wird auch nichts gesichert.
        conn, ergebnis = oeffne_datenbank(tmp_path / "zeiterfassung.db")
        conn.close()
        assert ergebnis.sicherung is None

    def test_legt_fehlende_ordner_an(self, tmp_path):
        pfad = tmp_path / "tief" / "verschachtelt" / "zeiterfassung.db"
        conn, _ = oeffne_datenbank(pfad)
        conn.close()
        assert pfad.exists()


class TestWiederholterStart:
    def test_zweiter_start_migriert_nicht_erneut(self, tmp_path):
        pfad = tmp_path / "zeiterfassung.db"
        conn, _ = oeffne_datenbank(pfad)
        conn.close()

        conn, ergebnis = oeffne_datenbank(pfad)
        conn.close()
        assert ergebnis.migriert is False
        assert ergebnis.version == SCHEMA_VERSION

    def test_daten_bleiben_beim_zweiten_start_erhalten(self, tmp_path):
        pfad = tmp_path / "zeiterfassung.db"
        _frische_datenbank(pfad)

        conn, _ = oeffne_datenbank(pfad)
        try:
            assert len(repo_projekte.alle(conn)) == 1
            assert len(repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30))) == 1
        finally:
            conn.close()


class TestNachtraeglicheMigration:
    """Eine Datenbank aus einer älteren Programmversion wird beim Start nachgezogen."""

    @pytest.fixture
    def veraltete_datenbank(self, tmp_path):
        """Eine Datenbank mit Daten, deren Schemaprotokoll künstlich zurückgesetzt ist."""
        pfad = tmp_path / "zeiterfassung.db"
        _frische_datenbank(pfad)

        conn = verbindung.oeffne(pfad)
        with conn:
            conn.execute("DELETE FROM schema_version")
        conn.close()
        return pfad

    def test_migration_laeuft_beim_start(self, veraltete_datenbank):
        conn, ergebnis = oeffne_datenbank(veraltete_datenbank)
        conn.close()
        assert ergebnis.migriert is True
        assert ergebnis.vorherige_version == 0
        assert ergebnis.version == SCHEMA_VERSION

    def test_vor_der_migration_wird_gesichert(self, veraltete_datenbank):
        conn, ergebnis = oeffne_datenbank(veraltete_datenbank)
        conn.close()
        assert ergebnis.sicherung is not None
        assert ergebnis.sicherung.exists()
        assert ergebnis.sicherung.stat().st_size > 0

    def test_die_sicherung_enthaelt_die_daten_vor_der_migration(self, veraltete_datenbank):
        _, ergebnis = oeffne_datenbank(veraltete_datenbank)
        assert ergebnis.sicherung is not None

        sicherung = verbindung.oeffne(ergebnis.sicherung)
        try:
            assert len(repo_projekte.alle(sicherung)) == 1
        finally:
            sicherung.close()

    def test_daten_ueberstehen_die_migration(self, veraltete_datenbank):
        conn, _ = oeffne_datenbank(veraltete_datenbank)
        try:
            assert len(repo_projekte.alle(conn)) == 1
            assert len(repo_eintraege.fuer_zeitraum(conn, date(2026, 9, 1), date(2026, 9, 30))) == 1
        finally:
            conn.close()


class TestZukunftssicherheit:
    def test_datenbank_aus_neuerer_version_wird_abgelehnt(self, tmp_path):
        pfad = tmp_path / "zeiterfassung.db"
        _frische_datenbank(pfad)

        conn = verbindung.oeffne(pfad)
        with conn:
            conn.execute("DELETE FROM schema_version")
            conn.execute(
                "INSERT INTO schema_version (version, beschreibung, angewendet_am)"
                " VALUES (?, ?, ?)",
                (SCHEMA_VERSION + 5, "Zukunft", "2026-09-11T00:00:00+00:00"),
            )
        conn.close()

        with pytest.raises(Exception) as fehler:
            oeffne_datenbank(pfad)
        assert "neuere" in str(fehler.value).lower()
