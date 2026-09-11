"""Tests für Verbindungsaufbau, Schema und Migrationen.

Die Datenbank wird hier bewusst klein gehalten: Jeder Test öffnet eine eigene
Verbindung (meist im Speicher), damit sich die Fälle nicht gegenseitig sehen.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

import pytest

from zeiterfassung.db.migrationen import MIGRATIONEN, aktuelle_version, migriere
from zeiterfassung.db.verbindung import oeffne, oeffne_im_speicher
from zeiterfassung.domain.fehler import DomaenenFehler

#: Alle Tabellen, die das Grundschema anlegen muss.
TABELLEN = (
    "schema_version",
    "projekt",
    "zeiteintrag",
    "abwesenheit",
    "urlaubskonto",
    "einstellung",
)


@pytest.fixture
def conn():
    """Eine leere Datenbank im Speicher — ohne Migration."""
    verbindung = oeffne_im_speicher()
    yield verbindung
    verbindung.close()


class TestVersion:
    def test_leere_datenbank_hat_version_null(self, conn):
        assert aktuelle_version(conn) == 0

    def test_migration_auf_leerer_datenbank_ergibt_eins(self, conn):
        assert migriere(conn) == 1
        assert aktuelle_version(conn) == 1

    def test_zweiter_aufruf_ist_idempotent(self, conn):
        assert migriere(conn) == 1
        assert migriere(conn) == 1

        anzahl = conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0]
        assert anzahl == 1

    def test_migrationen_sind_lueckenlos_nummeriert(self):
        nummern = [migration.nr for migration in MIGRATIONEN]
        assert nummern == list(range(1, len(nummern) + 1))

    def test_jede_migration_hat_beschreibung_und_schritte(self):
        for migration in MIGRATIONEN:
            assert migration.beschreibung.strip()
            assert migration.schritte


class TestSchema:
    @pytest.fixture
    def migrierte_verbindung(self, conn):
        migriere(conn)
        return conn

    def test_alle_tabellen_werden_angelegt(self, migrierte_verbindung):
        gefunden = {
            zeile["name"]
            for zeile in migrierte_verbindung.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert set(TABELLEN) <= gefunden

    def test_indizes_werden_angelegt(self, migrierte_verbindung):
        gefunden = {
            zeile["name"]
            for zeile in migrierte_verbindung.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            )
        }
        assert {"ux_projekt_name", "ix_eintrag_datum", "ix_eintrag_projekt", "ix_abwesenheit_datum"} <= gefunden

    def test_migration_wird_protokolliert(self, migrierte_verbindung):
        zeile = migrierte_verbindung.execute(
            "SELECT version, beschreibung, angewendet_am FROM schema_version"
        ).fetchone()
        assert zeile["version"] == 1
        assert zeile["beschreibung"].strip()
        # Der Zeitstempel muss ein lesbarer ISO-Zeitpunkt sein.
        assert datetime.fromisoformat(zeile["angewendet_am"]) is not None

    def test_dauer_spalte_passt_zur_formel(self, migrierte_verbindung):
        """Der CHECK auf ``dauer_min`` darf nicht zur Domänenformel auseinanderlaufen."""
        migrierte_verbindung.execute(
            "INSERT INTO projekt (name, angelegt_am, geaendert_am) VALUES ('Test', '2026-01-01', '2026-01-01')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            # 480–660 sind 180 Minuten, nicht 999.
            migrierte_verbindung.execute(
                "INSERT INTO zeiteintrag (datum, start_min, ende_min, folgetag, dauer_min,"
                " projekt_id, angelegt_am, geaendert_am)"
                " VALUES ('2026-09-07', 480, 660, 0, 999, 1, 'x', 'x')"
            )

    def test_folgetag_spalte_passt_zu_den_grenzen(self, migrierte_verbindung):
        migrierte_verbindung.execute(
            "INSERT INTO projekt (name, angelegt_am, geaendert_am) VALUES ('Test', '2026-01-01', '2026-01-01')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            # ende_min > start_min, aber folgetag = 1 — das widerspricht sich.
            migrierte_verbindung.execute(
                "INSERT INTO zeiteintrag (datum, start_min, ende_min, folgetag, dauer_min,"
                " projekt_id, angelegt_am, geaendert_am)"
                " VALUES ('2026-09-07', 480, 660, 1, 180, 1, 'x', 'x')"
            )

    def test_abwesenheitsart_ist_beschraenkt(self, migrierte_verbindung):
        with pytest.raises(sqlite3.IntegrityError):
            migrierte_verbindung.execute(
                "INSERT INTO abwesenheit (datum, art, halbtage, angelegt_am, geaendert_am)"
                " VALUES ('2026-09-07', 'weltraum', 2, 'x', 'x')"
            )


class TestNeuereDatenbank:
    """Eine Datei aus einer neueren Programmversion darf nicht stillschweigend
    weiterverarbeitet werden — sonst gehen Daten verloren."""

    @pytest.fixture
    def zukunfts_datenbank(self, conn):
        conn.execute(
            "CREATE TABLE schema_version ("
            " version INTEGER NOT NULL PRIMARY KEY,"
            " beschreibung TEXT NOT NULL,"
            " angewendet_am TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO schema_version VALUES (99, 'Aus der Zukunft', '2030-01-01T00:00:00+00:00')"
        )
        conn.commit()
        return conn

    def test_hoehere_version_bricht_ab(self, zukunfts_datenbank):
        with pytest.raises(DomaenenFehler) as fehler:
            migriere(zukunfts_datenbank)

        meldung = str(fehler.value)
        assert "99" in meldung
        assert "neuer" in meldung.lower()

    def test_abbruch_laesst_datenbank_unveraendert(self, zukunfts_datenbank):
        with pytest.raises(DomaenenFehler):
            migriere(zukunfts_datenbank)

        assert aktuelle_version(zukunfts_datenbank) == 99
        angelegt = {
            zeile["name"]
            for zeile in zukunfts_datenbank.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert "projekt" not in angelegt


class TestVerbindung:
    def test_fremdschluessel_sind_im_speicher_aktiv(self, conn):
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    def test_fremdschluessel_sind_bei_datei_aktiv(self, tmp_path):
        verbindung = oeffne(tmp_path / "zeiterfassung.db")
        try:
            assert verbindung.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        finally:
            verbindung.close()

    def test_pragmas_gelten_pro_verbindung(self, tmp_path):
        """Ein zweiter Aufruf muss die PRAGMAs erneut setzen — sonst sind
        Fremdschlüssel in der neuen Verbindung still wirkungslos."""
        pfad = tmp_path / "zeiterfassung.db"
        erste = oeffne(pfad)
        erste.close()
        zweite = oeffne(pfad)
        try:
            assert zweite.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            assert zweite.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        finally:
            zweite.close()

    def test_fremdschluessel_werden_durchgesetzt(self, conn):
        migriere(conn)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO zeiteintrag (datum, start_min, ende_min, folgetag, dauer_min,"
                " projekt_id, angelegt_am, geaendert_am)"
                " VALUES ('2026-09-07', 480, 660, 0, 180, 4711, 'x', 'x')"
            )

    def test_journal_modus_ist_wal(self, tmp_path):
        verbindung = oeffne(tmp_path / "zeiterfassung.db")
        try:
            assert verbindung.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
            assert verbindung.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL
        finally:
            verbindung.close()

    def test_fehlende_ordner_werden_angelegt(self, tmp_path):
        pfad = tmp_path / "tief" / "verschachtelt" / "zeiterfassung.db"
        verbindung = oeffne(pfad)
        try:
            assert pfad.parent.is_dir()
        finally:
            verbindung.close()

    def test_zeilen_lassen_sich_ueber_spaltennamen_lesen(self, conn):
        migriere(conn)
        conn.execute(
            "INSERT INTO einstellung (schluessel, wert, geaendert_am)"
            " VALUES ('thema', '\"dunkel\"', '2026-01-01')"
        )
        zeile = conn.execute("SELECT schluessel, wert FROM einstellung").fetchone()
        assert zeile["schluessel"] == "thema"
        assert zeile["wert"] == '"dunkel"'

    def test_oeffne_nimmt_str_und_path(self, tmp_path):
        als_text = oeffne(str(tmp_path / "a.db"))
        als_pfad = oeffne(tmp_path / "b.db")
        try:
            assert als_text.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            assert als_pfad.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        finally:
            als_text.close()
            als_pfad.close()
