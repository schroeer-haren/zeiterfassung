"""Repository für Abwesenheiten (Urlaub, Krankheit, Freizeitausgleich)."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from zeiterfassung.db.verbindung import als_datum, jetzt_iso
from zeiterfassung.domain.fehler import KonfliktFehler, ValidierungsFehler
from zeiterfassung.domain.modelle import HALBTAGE_PRO_TAG, Abwesenheit
from zeiterfassung.konstanten import AbwesenheitsArt

_SPALTEN = "id, datum, art, halbtage, notiz"

_SORTIERUNG = "ORDER BY datum, art, id"


def _zeile_zu_abwesenheit(zeile: sqlite3.Row) -> Abwesenheit:
    return Abwesenheit(
        id=zeile["id"],
        datum=date.fromisoformat(zeile["datum"]),
        art=AbwesenheitsArt(zeile["art"]),
        halbtage=zeile["halbtage"],
        notiz=zeile["notiz"],
    )


def _art(wert: AbwesenheitsArt | str) -> AbwesenheitsArt:
    """Nimmt auch die Zeichenkette an, wie sie in der Datenbank steht."""
    if isinstance(wert, AbwesenheitsArt):
        return wert
    try:
        return AbwesenheitsArt(wert)
    except ValueError as fehler:
        raise ValidierungsFehler(f"„{wert}“ ist keine bekannte Abwesenheitsart.") from fehler


def _pruefe_halbtage(halbtage: int) -> None:
    if halbtage not in (1, HALBTAGE_PRO_TAG):
        raise ValidierungsFehler(
            f"Eine Abwesenheit ist einen halben oder einen ganzen Tag lang, nicht {halbtage} Halbtage."
        )


def _pruefe_frei(
    conn: sqlite3.Connection,
    tag: date,
    art: AbwesenheitsArt,
    ausser_id: int | None = None,
) -> None:
    """Pro Tag und Art gibt es genau einen Eintrag.

    Zwei Arten am selben Tag sind dagegen erlaubt: Wer vormittags krank und
    nachmittags im Urlaub war, hat beides erfasst.
    """
    zeile = conn.execute(
        "SELECT id FROM abwesenheit WHERE datum = ? AND art = ?",
        (tag.isoformat(), art.value),
    ).fetchone()
    if zeile is not None and (ausser_id is None or zeile["id"] != ausser_id):
        raise KonfliktFehler(
            f"Für den {tag.strftime('%d.%m.%Y')} ist bereits eine Abwesenheit der Art "
            f"„{art.bezeichnung}“ erfasst."
        )


def _lies(
    conn: sqlite3.Connection, bedingung: str, werte: tuple[object, ...]
) -> list[Abwesenheit]:
    zeilen = conn.execute(
        f"SELECT {_SPALTEN} FROM abwesenheit {bedingung} {_SORTIERUNG}", werte
    )
    return [_zeile_zu_abwesenheit(zeile) for zeile in zeilen]


def anlegen(conn: sqlite3.Connection, abwesenheit: Abwesenheit) -> Abwesenheit:
    """Legt eine Abwesenheit an und gibt sie mit vergebener id zurück."""
    art = _art(abwesenheit.art)
    _pruefe_halbtage(abwesenheit.halbtage)
    tag = als_datum(abwesenheit.datum)
    _pruefe_frei(conn, tag, art)

    jetzt = jetzt_iso()
    with conn:
        zeiger = conn.execute(
            "INSERT INTO abwesenheit"
            " (datum, art, halbtage, notiz, angelegt_am, geaendert_am)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (tag.isoformat(), art.value, abwesenheit.halbtage, abwesenheit.notiz, jetzt, jetzt),
        )
        neue_id = int(zeiger.lastrowid or 0)

    gespeichert = nach_id(conn, neue_id)
    return gespeichert if gespeichert is not None else abwesenheit


def aktualisieren(conn: sqlite3.Connection, abwesenheit: Abwesenheit) -> Abwesenheit:
    """Schreibt eine vorhandene Abwesenheit fort."""
    if abwesenheit.id is None:
        raise ValidierungsFehler(
            "Die Abwesenheit hat keine id — ein neuer Eintrag wird mit anlegen() gespeichert."
        )
    art = _art(abwesenheit.art)
    _pruefe_halbtage(abwesenheit.halbtage)
    tag = als_datum(abwesenheit.datum)
    _pruefe_frei(conn, tag, art, ausser_id=abwesenheit.id)

    with conn:
        zeiger = conn.execute(
            "UPDATE abwesenheit"
            " SET datum = ?, art = ?, halbtage = ?, notiz = ?, geaendert_am = ?"
            " WHERE id = ?",
            (
                tag.isoformat(),
                art.value,
                abwesenheit.halbtage,
                abwesenheit.notiz,
                jetzt_iso(),
                abwesenheit.id,
            ),
        )
        if zeiger.rowcount == 0:
            raise KonfliktFehler(f"Die Abwesenheit mit der id {abwesenheit.id} existiert nicht.")

    aktualisiert = nach_id(conn, abwesenheit.id)
    return aktualisiert if aktualisiert is not None else abwesenheit


def loeschen(conn: sqlite3.Connection, id: int) -> None:
    """Löscht eine Abwesenheit."""
    with conn:
        zeiger = conn.execute("DELETE FROM abwesenheit WHERE id = ?", (id,))
        if zeiger.rowcount == 0:
            raise KonfliktFehler(f"Die Abwesenheit mit der id {id} existiert nicht.")


def nach_id(conn: sqlite3.Connection, id: int) -> Abwesenheit | None:
    """Die Abwesenheit mit dieser id oder ``None``."""
    zeile = conn.execute(
        f"SELECT {_SPALTEN} FROM abwesenheit WHERE id = ?", (id,)
    ).fetchone()
    return _zeile_zu_abwesenheit(zeile) if zeile is not None else None


def fuer_tag(
    conn: sqlite3.Connection, datum: date | datetime | str
) -> list[Abwesenheit]:
    """Alle Abwesenheiten eines Tages."""
    return _lies(conn, "WHERE datum = ?", (als_datum(datum).isoformat(),))


def fuer_zeitraum(
    conn: sqlite3.Connection,
    von: date | datetime | str,
    bis: date | datetime | str,
) -> list[Abwesenheit]:
    """Alle Abwesenheiten zwischen zwei Tagen (beide Grenzen eingeschlossen)."""
    return _lies(
        conn,
        "WHERE datum BETWEEN ? AND ?",
        (als_datum(von).isoformat(), als_datum(bis).isoformat()),
    )


def fuer_jahr(conn: sqlite3.Connection, jahr: int) -> list[Abwesenheit]:
    """Alle Abwesenheiten eines Kalenderjahres."""
    nummer = int(jahr)
    return _lies(
        conn,
        "WHERE datum BETWEEN ? AND ?",
        (f"{nummer:04d}-01-01", f"{nummer:04d}-12-31"),
    )
