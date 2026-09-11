"""Repository für Zeiteinträge.

``dauer_min`` und ``folgetag`` werden hier **aus der Domänenformel** berechnet und
mitgeschrieben. Die Formel steht in ``domain.zeit``, die Spalte ist nur eine
Kopie für schnelle Auswertungen — der ``CHECK`` im Schema hält beides zusammen.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from zeiterfassung.db.verbindung import als_datum, jetzt_iso
from zeiterfassung.domain.fehler import KonfliktFehler, ValidierungsFehler
from zeiterfassung.domain.modelle import Zeiteintrag
from zeiterfassung.domain.zeit import dauer_minuten, folgetag

_SPALTEN = "id, datum, start_min, ende_min, projekt_id, notiz"

_SORTIERUNG = "ORDER BY datum, start_min, ende_min, id"


def _zeile_zu_eintrag(zeile: sqlite3.Row) -> Zeiteintrag:
    return Zeiteintrag(
        id=zeile["id"],
        datum=date.fromisoformat(zeile["datum"]),
        start_min=zeile["start_min"],
        ende_min=zeile["ende_min"],
        projekt_id=zeile["projekt_id"],
        notiz=zeile["notiz"],
    )


def _werte(eintrag: Zeiteintrag) -> tuple[str, int, int, int, int, int, str]:
    """Die Spaltenwerte eines Eintrags — Dauer und Folgetag aus ``domain.zeit``.

    Die Berechnung validiert zugleich: Bei gleicher Start- und Endzeit wirft
    ``dauer_minuten`` einen :class:`ValidierungsFehler`.
    """
    return (
        eintrag.datum.isoformat(),
        eintrag.start_min,
        eintrag.ende_min,
        1 if folgetag(eintrag.start_min, eintrag.ende_min) else 0,
        dauer_minuten(eintrag.start_min, eintrag.ende_min),
        eintrag.projekt_id,
        eintrag.notiz,
    )


def _pruefe_projekt(conn: sqlite3.Connection, projekt_id: int) -> None:
    """Ein Zeiteintrag ohne zugehöriges Projekt ist nicht darstellbar."""
    zeile = conn.execute("SELECT 1 FROM projekt WHERE id = ?", (projekt_id,)).fetchone()
    if zeile is None:
        raise KonfliktFehler(
            f"Das Projekt mit der id {projekt_id} existiert nicht — "
            "der Zeiteintrag kann nicht gebucht werden."
        )


def _lies(
    conn: sqlite3.Connection, bedingung: str, werte: tuple[object, ...]
) -> list[Zeiteintrag]:
    zeilen = conn.execute(
        f"SELECT {_SPALTEN} FROM zeiteintrag {bedingung} {_SORTIERUNG}", werte
    )
    return [_zeile_zu_eintrag(zeile) for zeile in zeilen]


def anlegen(conn: sqlite3.Connection, eintrag: Zeiteintrag) -> Zeiteintrag:
    """Legt einen Zeiteintrag an und gibt ihn mit vergebener id zurück."""
    werte = _werte(eintrag)
    _pruefe_projekt(conn, eintrag.projekt_id)

    jetzt = jetzt_iso()
    with conn:
        zeiger = conn.execute(
            "INSERT INTO zeiteintrag"
            " (datum, start_min, ende_min, folgetag, dauer_min, projekt_id, notiz,"
            "  angelegt_am, geaendert_am)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*werte, jetzt, jetzt),
        )
        neue_id = int(zeiger.lastrowid or 0)

    gespeichert = nach_id(conn, neue_id)
    return gespeichert if gespeichert is not None else eintrag


def aktualisieren(conn: sqlite3.Connection, eintrag: Zeiteintrag) -> Zeiteintrag:
    """Schreibt einen vorhandenen Zeiteintrag fort — Dauer und Folgetag neu berechnet."""
    if eintrag.id is None:
        raise ValidierungsFehler(
            "Der Zeiteintrag hat keine id — ein neuer Eintrag wird mit anlegen() gespeichert."
        )
    werte = _werte(eintrag)
    _pruefe_projekt(conn, eintrag.projekt_id)

    with conn:
        zeiger = conn.execute(
            "UPDATE zeiteintrag"
            " SET datum = ?, start_min = ?, ende_min = ?, folgetag = ?, dauer_min = ?,"
            "     projekt_id = ?, notiz = ?, geaendert_am = ?"
            " WHERE id = ?",
            (*werte, jetzt_iso(), eintrag.id),
        )
        if zeiger.rowcount == 0:
            raise KonfliktFehler(f"Der Zeiteintrag mit der id {eintrag.id} existiert nicht.")

    aktualisiert = nach_id(conn, eintrag.id)
    return aktualisiert if aktualisiert is not None else eintrag


def loeschen(conn: sqlite3.Connection, id: int) -> None:
    """Löscht einen Zeiteintrag."""
    with conn:
        zeiger = conn.execute("DELETE FROM zeiteintrag WHERE id = ?", (id,))
        if zeiger.rowcount == 0:
            raise KonfliktFehler(f"Der Zeiteintrag mit der id {id} existiert nicht.")


def nach_id(conn: sqlite3.Connection, id: int) -> Zeiteintrag | None:
    """Der Zeiteintrag mit dieser id oder ``None``."""
    zeile = conn.execute(
        f"SELECT {_SPALTEN} FROM zeiteintrag WHERE id = ?", (id,)
    ).fetchone()
    return _zeile_zu_eintrag(zeile) if zeile is not None else None


def fuer_tag(conn: sqlite3.Connection, datum: date | datetime | str) -> list[Zeiteintrag]:
    """Alle Einträge eines Tages, nach Startzeit sortiert.

    Ein Block über Mitternacht gehört zu seinem **Starttag** und erscheint deshalb
    an diesem Tag — dort, wo er erfasst wurde.
    """
    return _lies(conn, "WHERE datum = ?", (als_datum(datum).isoformat(),))


def fuer_zeitraum(
    conn: sqlite3.Connection,
    von: date | datetime | str,
    bis: date | datetime | str,
) -> list[Zeiteintrag]:
    """Alle Einträge zwischen zwei Tagen (beide Grenzen eingeschlossen), chronologisch."""
    return _lies(
        conn,
        "WHERE datum BETWEEN ? AND ?",
        (als_datum(von).isoformat(), als_datum(bis).isoformat()),
    )


def zwischen(
    conn: sqlite3.Connection,
    von: date | datetime | str,
    bis: date | datetime | str,
) -> list[Zeiteintrag]:
    """Dasselbe wie :func:`fuer_zeitraum` — der sprechende Name für Auswertungen.

    Auswertungen summieren über einen Zeitraum; sie brauchen dieselben Zeilen in
    derselben Reihenfolge. Zwei Namen, eine Abfrage — statt zweier Abfragen, die
    auseinanderlaufen können.
    """
    return fuer_zeitraum(conn, von, bis)


def fuer_projekt(conn: sqlite3.Connection, projekt_id: int) -> list[Zeiteintrag]:
    """Alle Einträge eines Projekts, chronologisch.

    Wird für die Gesamtsumme eines Projekts gebraucht — auch über stillgelegte
    Projekte hinweg, deren Zeiten ja erhalten bleiben.
    """
    return _lies(conn, "WHERE projekt_id = ?", (projekt_id,))
