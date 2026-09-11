"""Repository für Projekte."""

from __future__ import annotations

import sqlite3

from zeiterfassung.db.verbindung import jetzt_iso
from zeiterfassung.domain.fehler import KonfliktFehler, ValidierungsFehler
from zeiterfassung.domain.modelle import Projekt

_SPALTEN = "id, name, beschreibung, farbe, aktiv, sortierung"

#: Sortierung zuerst, dann alphabetisch — so steht es auch in der Oberfläche.
_REIHENFOLGE = "ORDER BY sortierung, lower(name), id"


def _zeile_zu_projekt(zeile: sqlite3.Row) -> Projekt:
    return Projekt(
        id=zeile["id"],
        name=zeile["name"],
        beschreibung=zeile["beschreibung"],
        farbe=zeile["farbe"],
        aktiv=bool(zeile["aktiv"]),
        sortierung=zeile["sortierung"],
    )


def _pruefe_name_frei(
    conn: sqlite3.Connection, name: str, ausser_id: int | None = None
) -> None:
    """Ein Projektname darf nur einmal vergeben sein — Groß-/Kleinschreibung egal."""
    zeile = conn.execute(
        "SELECT id FROM projekt WHERE lower(name) = lower(?)", (name,)
    ).fetchone()
    if zeile is not None and (ausser_id is None or zeile["id"] != ausser_id):
        raise KonfliktFehler(
            f"Der Projektname „{name}“ ist bereits vergeben "
            "(Groß- und Kleinschreibung spielt dabei keine Rolle)."
        )


def alle(conn: sqlite3.Connection, *, nur_aktive: bool = False) -> list[Projekt]:
    """Alle Projekte, nach Sortierung und Name.

    Mit ``nur_aktive=True`` bleiben stillgelegte Projekte außen vor — ihre
    Zeiteinträge existieren weiter, sie werden nur nicht mehr zur Auswahl gestellt.
    """
    sql = f"SELECT {_SPALTEN} FROM projekt"
    if nur_aktive:
        sql += " WHERE aktiv = 1"
    sql += f" {_REIHENFOLGE}"
    return [_zeile_zu_projekt(zeile) for zeile in conn.execute(sql)]


def nach_id(conn: sqlite3.Connection, id: int) -> Projekt | None:
    """Das Projekt mit dieser id oder ``None``."""
    zeile = conn.execute(
        f"SELECT {_SPALTEN} FROM projekt WHERE id = ?", (id,)
    ).fetchone()
    return _zeile_zu_projekt(zeile) if zeile is not None else None


def anlegen(conn: sqlite3.Connection, projekt: Projekt) -> Projekt:
    """Legt ein Projekt an und gibt es mit vergebener id zurück.

    Eine im Objekt mitgegebene id wird bewusst ignoriert: Die Vergabe liegt bei
    der Datenbank, nicht beim Aufrufer.
    """
    _pruefe_name_frei(conn, projekt.name)
    jetzt = jetzt_iso()
    with conn:
        zeiger = conn.execute(
            "INSERT INTO projekt"
            " (name, beschreibung, farbe, aktiv, sortierung, angelegt_am, geaendert_am)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                projekt.name,
                projekt.beschreibung,
                projekt.farbe,
                1 if projekt.aktiv else 0,
                projekt.sortierung,
                jetzt,
                jetzt,
            ),
        )
        neue_id = int(zeiger.lastrowid or 0)

    angelegt = nach_id(conn, neue_id)
    # Kann nur scheitern, wenn jemand die Zeile dazwischen löscht.
    return angelegt if angelegt is not None else projekt


def aktualisieren(conn: sqlite3.Connection, projekt: Projekt) -> None:
    """Schreibt ein vorhandenes Projekt fort."""
    if projekt.id is None:
        raise ValidierungsFehler(
            "Das Projekt hat keine id — ein neues Projekt wird mit anlegen() gespeichert."
        )
    _pruefe_name_frei(conn, projekt.name, ausser_id=projekt.id)

    with conn:
        zeiger = conn.execute(
            "UPDATE projekt"
            " SET name = ?, beschreibung = ?, farbe = ?, aktiv = ?, sortierung = ?,"
            "     geaendert_am = ?"
            " WHERE id = ?",
            (
                projekt.name,
                projekt.beschreibung,
                projekt.farbe,
                1 if projekt.aktiv else 0,
                projekt.sortierung,
                jetzt_iso(),
                projekt.id,
            ),
        )
        if zeiger.rowcount == 0:
            raise KonfliktFehler(f"Das Projekt mit der id {projekt.id} existiert nicht.")


def loeschen(conn: sqlite3.Connection, id: int) -> None:
    """Löscht ein Projekt — aber nur, wenn keine Zeiteinträge darauf gebucht sind."""
    anzahl = int(
        conn.execute(
            "SELECT COUNT(*) FROM zeiteintrag WHERE projekt_id = ?", (id,)
        ).fetchone()[0]
    )
    if anzahl:
        raise KonfliktFehler(
            f"Das Projekt kann nicht gelöscht werden: es sind noch {anzahl} Zeiteinträge "
            "darauf gebucht. Bitte die Einträge zuerst löschen oder auf ein anderes "
            "Projekt umbuchen."
        )

    try:
        with conn:
            zeiger = conn.execute("DELETE FROM projekt WHERE id = ?", (id,))
            if zeiger.rowcount == 0:
                raise KonfliktFehler(f"Das Projekt mit der id {id} existiert nicht.")
    except sqlite3.IntegrityError as fehler:
        # Sicherheitsnetz: Falls zwischen Prüfung und Löschen doch ein Eintrag
        # entstanden ist, greift der Fremdschlüssel RESTRICT.
        raise KonfliktFehler(
            "Das Projekt kann nicht gelöscht werden: es sind noch Zeiteinträge darauf gebucht."
        ) from fehler


def setze_aktiv(conn: sqlite3.Connection, id: int, aktiv: bool) -> None:
    """Legt ein Projekt still oder holt es zurück."""
    with conn:
        zeiger = conn.execute(
            "UPDATE projekt SET aktiv = ?, geaendert_am = ? WHERE id = ?",
            (1 if aktiv else 0, jetzt_iso(), id),
        )
        if zeiger.rowcount == 0:
            raise KonfliktFehler(f"Das Projekt mit der id {id} existiert nicht.")


def naechste_sortierung(conn: sqlite3.Connection) -> int:
    """Die nächste freie Sortierungsnummer — für neue Projekte am Listenende."""
    zeile = conn.execute(
        "SELECT COALESCE(MAX(sortierung), 0) + 1 AS naechste FROM projekt"
    ).fetchone()
    return int(zeile["naechste"])
