"""Repository für Urlaubskonten — ein Konto je Kalenderjahr."""

from __future__ import annotations

import sqlite3

from zeiterfassung.db.verbindung import jetzt_iso
from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.domain.modelle import Urlaubskonto

_SPALTEN = "jahr, anspruch_halbtage, uebertrag_halbtage, notiz"


def _zeile_zu_konto(zeile: sqlite3.Row) -> Urlaubskonto:
    return Urlaubskonto(
        jahr=zeile["jahr"],
        anspruch_halbtage=zeile["anspruch_halbtage"],
        uebertrag_halbtage=zeile["uebertrag_halbtage"],
        notiz=zeile["notiz"],
    )


def fuer_jahr(conn: sqlite3.Connection, jahr: int) -> Urlaubskonto:
    """Das Konto eines Jahres.

    Ein Jahr ohne Eintrag ist kein Fehler, sondern ein leeres Konto: Wer noch
    nichts gepflegt hat, hat Anspruch null. Gelesen wird, ohne zu schreiben —
    eine Abfrage darf keine Zeile anlegen.
    """
    nummer = int(jahr)
    zeile = conn.execute(
        f"SELECT {_SPALTEN} FROM urlaubskonto WHERE jahr = ?", (nummer,)
    ).fetchone()
    if zeile is None:
        return Urlaubskonto(jahr=nummer)
    return _zeile_zu_konto(zeile)


def setzen(conn: sqlite3.Connection, konto: Urlaubskonto) -> None:
    """Schreibt das Konto eines Jahres — vorhanden oder nicht."""
    if konto.anspruch_halbtage < 0:
        raise ValidierungsFehler("Der Urlaubsanspruch kann nicht negativ sein.")

    with conn:
        conn.execute(
            "INSERT INTO urlaubskonto"
            " (jahr, anspruch_halbtage, uebertrag_halbtage, notiz, geaendert_am)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(jahr) DO UPDATE SET"
            "   anspruch_halbtage = excluded.anspruch_halbtage,"
            "   uebertrag_halbtage = excluded.uebertrag_halbtage,"
            "   notiz = excluded.notiz,"
            "   geaendert_am = excluded.geaendert_am",
            (
                int(konto.jahr),
                konto.anspruch_halbtage,
                konto.uebertrag_halbtage,
                konto.notiz,
                jetzt_iso(),
            ),
        )


def alle(conn: sqlite3.Connection) -> list[Urlaubskonto]:
    """Alle gepflegten Konten, nach Jahr aufsteigend."""
    zeilen = conn.execute(f"SELECT {_SPALTEN} FROM urlaubskonto ORDER BY jahr")
    return [_zeile_zu_konto(zeile) for zeile in zeilen]
