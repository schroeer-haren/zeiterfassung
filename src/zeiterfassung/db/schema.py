"""Das SQL-Schema der Datenbank — an einer Stelle, in einer Fassung.

Die Anweisungen sind bewusst als Tupel einzelner Statements abgelegt und nicht als
ein großer Skriptblock: ``sqlite3`` führt pro ``execute`` genau eine Anweisung aus,
und einzelne Schritte lassen sich so gezielt in einer Migration ausführen.

Zum Zeitmodell: ``datum`` (``'YYYY-MM-DD'``) plus ``start_min``/``ende_min`` als
Minuten seit Mitternacht. ``folgetag = 1`` heißt: der Block endet am Folgetag
(``ende_min < start_min``). ``dauer_min`` ist denormalisiert, damit jede Auswertung
ein simples ``SUM(dauer_min) GROUP BY ...`` bleibt; die Formel selbst steht in
``domain.zeit`` und wird beim Schreiben angewandt. Der ``CHECK`` auf ``dauer_min``
garantiert, dass Spalte und Formel nie auseinanderlaufen.
"""

from __future__ import annotations

#: Version, die das Schema in :data:`SCHEMA_SCHRITTE` herstellt.
SCHEMA_VERSION = 1

#: Beschreibung für das Migrationsprotokoll.
SCHEMA_BESCHREIBUNG = "Grundschema: Projekte, Zeiteinträge, Abwesenheiten, Urlaubskonten, Einstellungen"

#: Die Tabellen, die das Grundschema anlegt.
TABELLEN = (
    "schema_version",
    "projekt",
    "zeiteintrag",
    "abwesenheit",
    "urlaubskonto",
    "einstellung",
)

SCHEMA_SCHRITTE: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS schema_version (
        version       INTEGER NOT NULL PRIMARY KEY,
        beschreibung  TEXT    NOT NULL,
        angewendet_am TEXT    NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS projekt (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        name          TEXT    NOT NULL,
        beschreibung  TEXT    NOT NULL DEFAULT '',
        farbe         TEXT    NOT NULL DEFAULT '#3B82F6',
        aktiv         INTEGER NOT NULL DEFAULT 1 CHECK (aktiv IN (0,1)),
        sortierung    INTEGER NOT NULL DEFAULT 0,
        angelegt_am   TEXT    NOT NULL,
        geaendert_am  TEXT    NOT NULL
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_projekt_name ON projekt (lower(name))",
    """
    CREATE TABLE IF NOT EXISTS zeiteintrag (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        datum        TEXT    NOT NULL,
        start_min    INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
        ende_min     INTEGER NOT NULL CHECK (ende_min   BETWEEN 0 AND 1440),
        folgetag     INTEGER NOT NULL DEFAULT 0 CHECK (folgetag IN (0,1)),
        dauer_min    INTEGER NOT NULL CHECK (dauer_min > 0),
        projekt_id   INTEGER NOT NULL REFERENCES projekt(id) ON DELETE RESTRICT,
        notiz        TEXT    NOT NULL DEFAULT '',
        angelegt_am  TEXT    NOT NULL,
        geaendert_am TEXT    NOT NULL,
        CHECK (datum GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
        CHECK ((folgetag = 0) = (ende_min > start_min)),
        CHECK (dauer_min = CASE WHEN folgetag = 1 THEN 1440 - start_min + ende_min
                                ELSE ende_min - start_min END)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_eintrag_datum   ON zeiteintrag (datum)",
    "CREATE INDEX IF NOT EXISTS ix_eintrag_projekt ON zeiteintrag (projekt_id, datum)",
    """
    CREATE TABLE IF NOT EXISTS abwesenheit (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        datum        TEXT    NOT NULL,
        art          TEXT    NOT NULL CHECK (art IN ('urlaub','krank','freizeitausgleich')),
        halbtage     INTEGER NOT NULL DEFAULT 2 CHECK (halbtage IN (1,2)),
        notiz        TEXT    NOT NULL DEFAULT '',
        angelegt_am  TEXT    NOT NULL,
        geaendert_am TEXT    NOT NULL,
        UNIQUE (datum, art)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_abwesenheit_datum ON abwesenheit (datum)",
    """
    CREATE TABLE IF NOT EXISTS urlaubskonto (
        jahr               INTEGER PRIMARY KEY,
        anspruch_halbtage  INTEGER NOT NULL DEFAULT 0 CHECK (anspruch_halbtage >= 0),
        uebertrag_halbtage INTEGER NOT NULL DEFAULT 0,
        notiz              TEXT    NOT NULL DEFAULT '',
        geaendert_am       TEXT    NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS einstellung (
        schluessel   TEXT NOT NULL PRIMARY KEY,
        wert         TEXT NOT NULL,
        geaendert_am TEXT NOT NULL
    )
    """,
)
