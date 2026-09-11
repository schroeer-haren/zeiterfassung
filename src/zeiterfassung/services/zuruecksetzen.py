"""Alle erfassten Daten löschen — die Sicherungen ausgenommen.

Diese Stelle ist die gefährlichste der Anwendung. Sie leerte die Datenbank, aus der
jemand seine Arbeitszeit über Monate hinweg gepflegt hat. Drei Dinge sichern sie ab:

1. **Die Sicherungen bleiben.** Sie liegen als Dateien neben der Datenbank und
   werden hier nicht angefasst. Wer versehentlich zurücksetzt, kann einen Stand von
   gestern einspielen — dieser Weg darf unter keinen Umständen mit verschwinden.
2. **Das Schema bleibt.** Geleert werden die Tabellen, nicht die Datenbank: Ein
   erneutes Anlegen würde die Migrationen noch einmal laufen lassen, und die
   ``schema_version`` wäre kurzzeitig widersprüchlich.
3. **Der Aufrufer fragt vorher nach.** Diese Datei prüft nicht, ob es gewollt ist —
   das tut die Oberfläche mit einer Bestätigung, die nicht aus Versehen zu treffen
   ist.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

#: Die Tabellen mit erfassten Daten, in der Reihenfolge, in der sie geleert werden
#: müssen: erst die Einträge, dann das, worauf sie verweisen.
DATENTABELLEN = (
    "zeiteintrag",
    "abwesenheit",
)


@dataclass(frozen=True, slots=True)
class Datenbestand:
    """Was gerade in der Datenbank steht — für die Anzeige vor dem Löschen."""

    projekte: int = 0
    zeiteintraege: int = 0
    abwesenheiten: int = 0
    urlaubskonten: int = 0
    einstellungen: int = 0

    @property
    def ist_leer(self) -> bool:
        return not any(
            (
                self.projekte,
                self.zeiteintraege,
                self.abwesenheiten,
                self.urlaubskonten,
            )
        )


def _zaehle(conn: sqlite3.Connection, tabelle: str) -> int:
    zeile = conn.execute(f"SELECT COUNT(*) AS anzahl FROM {tabelle}").fetchone()
    return int(zeile["anzahl"] if isinstance(zeile, sqlite3.Row) else zeile[0])


def datenbestand(conn: sqlite3.Connection) -> Datenbestand:
    """Zählt, was in der Datenbank steht.

    Damit lässt sich vor dem Zurücksetzen anzeigen, was verloren ginge — eine
    Bestätigung, die nur „Wirklich?" fragt, sagt zu wenig.
    """
    return Datenbestand(
        projekte=_zaehle(conn, "projekt"),
        zeiteintraege=_zaehle(conn, "zeiteintrag"),
        abwesenheiten=_zaehle(conn, "abwesenheit"),
        urlaubskonten=_zaehle(conn, "urlaubskonto"),
        einstellungen=_zaehle(conn, "einstellung"),
    )


def loesche_alle_daten(conn: sqlite3.Connection) -> Datenbestand:
    """Leert alle Tabellen mit erfassten Daten und meldet, was entfernt wurde.

    Die Sicherungen im Dateisystem bleiben erhalten — sie sind die Rückversicherung,
    wenn jemand diesen Aufruf bereut.
    """
    vorher = datenbestand(conn)

    # In einer Transaktion: Entweder ist alles weg oder nichts. Ein halb geleerter
    # Bestand wäre der ungünstigste Zustand überhaupt.
    with conn:
        for tabelle in DATENTABELLEN:
            conn.execute(f"DELETE FROM {tabelle}")
        conn.execute("DELETE FROM urlaubskonto")
        conn.execute("DELETE FROM einstellung")
        # Projekt zuletzt: Auf sie verweisen die Einträge, und sie sind dann schon weg.
        conn.execute("DELETE FROM projekt")

    return vorher
