"""Dünne Hülle über openpyxl.

Der Inhalt kommt fertig aus ``zeiterfassung.domain.export_zeilen``; hier wird er nur
noch in eine Arbeitsmappe geschrieben: Kopfzeile fett, Fenster eingefroren,
Spaltenbreiten aus dem längsten Zellinhalt. Zellwerte werden unverändert übergeben,
damit echte Zahlen auch in der Datei Zahlen bleiben und nicht als Text enden.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from zeiterfassung.domain.fehler import ValidierungsFehler
from zeiterfassung.pfade import datenbank_pfad

#: Schmaler wird keine Spalte — sonst verschwindet die Kopfzeile.
MINDEST_SPALTENBREITE = 10

#: Zuschlag auf den längsten Zellinhalt, damit die Schrift Luft hat.
SPALTEN_POLSTER = 2

#: Excel erlaubt höchstens 31 Zeichen und keine dieser Zeichen im Blattnamen.
MAX_BLATTNAME = 31
VERBOTENE_ZEICHEN = "[]:*?/\\"

#: Blattname, wenn keine Blätter übergeben wurden — Excel braucht mindestens eines.
STANDARD_BLATTNAME = "Tabelle"


def _blattname(name: str) -> str:
    """Macht aus einem Titel einen von Excel erlaubten Blattnamen."""
    gesaeubert = "".join(
        "_" if zeichen in VERBOTENE_ZEICHEN else zeichen for zeichen in str(name)
    )
    return gesaeubert[:MAX_BLATTNAME].strip() or STANDARD_BLATTNAME


def _spaltenbreiten(zeilen: Sequence[Sequence]) -> list[int]:
    """Breite je Spalte aus dem längsten Zellinhalt, mindestens zehn Zeichen."""
    breiten: list[int] = []
    for zeile in zeilen:
        for spalte, wert in enumerate(zeile):
            if spalte >= len(breiten):
                breiten.append(MINDEST_SPALTENBREITE)
            breiten[spalte] = max(breiten[spalte], len(str(wert)) + SPALTEN_POLSTER)
    return [max(MINDEST_SPALTENBREITE, breite) for breite in breiten]


def _formatiere(blatt: Worksheet, zeilen: Iterable[Sequence]) -> None:
    """Setzt die Spaltenbreiten und hebt die Kopfzeile hervor."""
    zeilen = list(zeilen)
    for spalte, breite in enumerate(_spaltenbreiten(zeilen), start=1):
        blatt.column_dimensions[get_column_letter(spalte)].width = breite

    if not zeilen:
        return
    for zelle in blatt[1]:
        zelle.font = Font(bold=True)
    blatt.freeze_panes = "A2"


def schreibe_excel(pfad: str | Path, blaetter: dict[str, list[list]]) -> Path:
    """Schreibt die Blätter als Excel-Datei und gibt den Pfad zurück.

    Fehlende Elternordner werden angelegt. Eine leere Blattliste ist erlaubt und
    ergibt eine Arbeitsmappe mit einem leeren Blatt, weil openpyxl mindestens eines
    braucht.
    """
    ziel = Path(pfad)
    ziel.parent.mkdir(parents=True, exist_ok=True)

    mappe = Workbook()
    mappe.remove(mappe.active)
    if not blaetter:
        mappe.create_sheet(STANDARD_BLATTNAME)

    for name, zeilen in blaetter.items():
        blatt = mappe.create_sheet(_blattname(name))
        for zeile in zeilen:
            blatt.append(list(zeile))
        _formatiere(blatt, zeilen)

    mappe.save(ziel)
    return ziel


def exportiere_zeitraum(
    ziel: str | Path,
    von: date,
    bis: date,
    *,
    conn: sqlite3.Connection | None = None,
) -> Path:
    """Exportiert einen Zeitraum als Excel-Datei und gibt den Pfad zurück.

    Ohne ``conn`` wird die Datenbank selbst geöffnet — diesen Weg nimmt die
    Kommandozeile, die keine laufende Verbindung hat.

    Die Auswertung erfolgt über dieselben Funktionen, die auch die Statistikseite
    benutzt. Dadurch zeigt der Export genau das, was auf dem Bildschirm steht.
    """
    from zeiterfassung.db import repo_abwesenheiten, repo_eintraege, repo_projekte
    from zeiterfassung.domain.auswertung import tageswerte
    from zeiterfassung.domain.export_zeilen import blaetter
    from zeiterfassung.services import einstellungen

    if von > bis:
        raise ValidierungsFehler(
            "Das Startdatum liegt nach dem Enddatum — der Zeitraum ist leer."
        )

    eigene_verbindung = conn is None
    if conn is None:
        conn = sqlite3.connect(datenbank_pfad())
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

    try:
        arbeitszeit = einstellungen.lade_arbeitszeit(conn)
        from zeiterfassung.domain.feiertage import DeutschlandFeiertage

        feiertage = DeutschlandFeiertage(arbeitszeit.bundesland)

        eintraege = repo_eintraege.fuer_zeitraum(conn, von, bis)
        projekte = repo_projekte.alle(conn)
        abwesenheiten = repo_abwesenheiten.fuer_zeitraum(conn, von, bis)

        werte = tageswerte(
            eintraege,
            arbeitszeit,
            von,
            bis,
            feiertage=feiertage,
            abwesenheiten=abwesenheiten,
        )

        inhalt = blaetter(
            eintraege=eintraege,
            projekte=projekte,
            abwesenheiten=abwesenheiten,
            tageswerte=werte,
            von=von,
            bis=bis,
        )
    finally:
        if eigene_verbindung:
            conn.close()

    return schreibe_excel(ziel, inhalt)
