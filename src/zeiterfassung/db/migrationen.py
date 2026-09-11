"""Migrationen: das Schema aufbauen und fortschreiben.

Jede Migration hat eine Nummer, eine Beschreibung und ihre Schritte. Angewendet
werden nur die Migrationen, die die Datenbank noch nicht kennt — jede in **einer
eigenen Transaktion**. Entweder Schema und Protokoll sind danach beide auf dem
neuen Stand, oder es ist gar nichts passiert; ein halb migriertes Schema wäre
schlimmer als ein Abbruch.

Ist die Datenbank **weiter** als das Programm, wird abgebrochen statt zu raten:
Die Datei stammt dann aus einer neueren Programmversion, und ein Weiterarbeiten
würde stillschweigend Daten zerstören (etwa Spalten, die dieses Programm nicht
kennt, beim nächsten Schreiben zu verlieren).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from zeiterfassung.db.schema import SCHEMA_BESCHREIBUNG, SCHEMA_SCHRITTE, SCHEMA_VERSION
from zeiterfassung.db.verbindung import jetzt_iso
from zeiterfassung.domain.fehler import DomaenenFehler


@dataclass(frozen=True, slots=True)
class Migration:
    """Ein unumkehrbarer Schritt auf eine neue Schemaversion."""

    nr: int
    beschreibung: str
    schritte: tuple[str, ...]


#: Alle bekannten Migrationen, aufsteigend nach Nummer.
MIGRATIONEN: list[Migration] = [
    Migration(nr=SCHEMA_VERSION, beschreibung=SCHEMA_BESCHREIBUNG, schritte=SCHEMA_SCHRITTE),
]


def hoechste_bekannte_version() -> int:
    """Die höchste Version, die dieses Programm herstellen kann."""
    return max((migration.nr for migration in MIGRATIONEN), default=0)


def _hat_protokolltabelle(conn: sqlite3.Connection) -> bool:
    """Gibt es schon eine ``schema_version``-Tabelle?"""
    zeile = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'"
    ).fetchone()
    return zeile is not None


def aktuelle_version(conn: sqlite3.Connection) -> int:
    """Die höchste bereits angewendete Version — 0, wenn noch nichts migriert wurde."""
    if not _hat_protokolltabelle(conn):
        return 0
    zeile = conn.execute(
        "SELECT COALESCE(MAX(version), 0) AS version FROM schema_version"
    ).fetchone()
    return int(zeile["version"])


def migriere(conn: sqlite3.Connection) -> int:
    """Bringt die Datenbank auf den neuesten Stand und gibt die Version zurück.

    Idempotent: Ein zweiter Aufruf findet nichts mehr zu tun und ändert nichts.
    """
    version = aktuelle_version(conn)
    hoechste = hoechste_bekannte_version()

    if version > hoechste:
        raise DomaenenFehler(
            f"Die Datenbank hat Schema-Version {version}, dieses Programm kennt nur "
            f"Version {hoechste}. Die Datei stammt aus einer neueren Programmversion — "
            "bitte die Anwendung aktualisieren. Es wurde nichts verändert."
        )

    for migration in sorted(MIGRATIONEN, key=lambda eintrag: eintrag.nr):
        if migration.nr <= version:
            continue
        _wende_an(conn, migration)

    return aktuelle_version(conn)


def _wende_an(conn: sqlite3.Connection, migration: Migration) -> None:
    """Führt eine Migration samt Protokolleintrag in einer Transaktion aus."""
    with conn:  # Commit am Ende, Rollback bei jedem Fehler
        for schritt in migration.schritte:
            conn.execute(schritt)
        conn.execute(
            "INSERT INTO schema_version (version, beschreibung, angewendet_am)"
            " VALUES (?, ?, ?)",
            (migration.nr, migration.beschreibung, jetzt_iso()),
        )
